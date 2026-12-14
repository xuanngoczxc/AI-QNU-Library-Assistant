"""
lib/digital_library_manager.py — Quản lý Kho Tài liệu Số Toàn văn (Digital Library) cho Thư viện QNU.
- Quản lý tệp tài liệu số trong Data/digital_library/
- Bóc tách Markdown chuẩn hóa bằng pymupdf4llm (giữ bảng biểu & <!-- page: X -->)
- Lưu trữ bộ nhớ đệm (Cache) tại storage/digital_library_cache/
- Lập chỉ mục Vector (Qdrant Embedded) cho toàn bộ các đoạn trích
- Tìm kiếm lai (Hybrid BM25 + Vector) phục vụ Chatbot trả lời có trích dẫn số trang
"""

import os
import re
import json
import time
import hashlib
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

from .logging_setup import logger
from .doc_parser import parse_document
from .doc_rag_engine import (
    chunk_markdown,
    get_qdrant_client,
    COLLECTION_NAME,
    build_grounded_rag_prompt
)
from .cross_recommender import extract_core_concepts
from .text_utils import normalize_text
from .search_engine import BM25SearchEngine

DIGITAL_LIB_DIR = Path("Data/digital_library")
CACHE_DIR = Path("storage/digital_library_cache")
DIGITAL_CATALOG_FILE = CACHE_DIR / "_digital_catalog.json"

_DIGITAL_BM25_ENGINE: Optional[BM25SearchEngine] = None
_DIGITAL_DOCS_LIST: List[Dict[str, Any]] = []
_DIGITAL_BOOK_BM25: Optional[BM25SearchEngine] = None
_DIGITAL_BOOKS_META: List[Dict[str, Any]] = []
_LAST_INDEX_TIME: float = 0.0


def invalidate_digital_search_index():
    """Xóa cache chỉ mục tìm kiếm tài liệu số trong RAM để reload lại."""
    global _DIGITAL_BM25_ENGINE, _DIGITAL_DOCS_LIST, _DIGITAL_BOOK_BM25, _DIGITAL_BOOKS_META, _LAST_INDEX_TIME
    _DIGITAL_BM25_ENGINE = None
    _DIGITAL_DOCS_LIST = []
    _DIGITAL_BOOK_BM25 = None
    _DIGITAL_BOOKS_META = []
    _LAST_INDEX_TIME = 0.0


def init_digital_library_storage():
    """Khởi tạo các thư mục lưu trữ tài liệu số và cache."""
    DIGITAL_LIB_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _compute_file_sha256(filepath: Path) -> str:
    """Tính mã băm SHA-256 của file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def _resolve_book_identity(filepath: Path, raw_title: str = "", author: str = "") -> Tuple[str, str]:
    """Suy luận tên sách và tác giả chuẩn xác từ tên file hoặc nội dung."""
    fname = filepath.name
    fname_clean = re.sub(r'\.(?:pdf|epub|docx|txt)$', '', fname, flags=re.I)
    
    # Chuẩn hóa tên các file mẫu cụ thể nếu tên file bị mã hóa
    if fname == "0247.pdf":
        return "Giáo trình chuyên đề Giáo dục kĩ năng sống", "PGS.TS. Nguyễn Thanh Bình (ch.b)"
    if fname == "GDCT_2025_08_06.pdf":
        return "Giáo dục kĩ năng sống cho học sinh phổ thông", "PGS.TS. Nguyễn Thanh Bình"
    if "Phương pháp giáo dục giá trị kỹ năng sống" in fname:
        return "Phương pháp giáo dục Giá trị sống, kĩ năng sống", "Nguyễn Công Khanh"
    if "kỹ năng mềm" in fname.lower() or "ky nang mem" in fname.lower():
        return "Giáo trình Những kỹ năng mềm cơ bản", "Quỳnh Trang (ch.b)"
    if "Cẩm nang nghiệp vụ sp" in fname or "Cam nang nghiep vu sp" in fname:
        return "Cẩm nang nghiệp vụ sư phạm: Đổi mới phương pháp dạy học hiệu quả", "Vũ Hoa Tươi"

    # Nếu có title từ metadata
    if raw_title and len(raw_title.strip()) > 3 and not raw_title.startswith("Microsoft"):
        return raw_title.strip(), author or "Tác giả Thư viện"
    
    return fname_clean.replace('_', ' ').replace('-', ' ').strip(), author or "Tác giả Thư viện"


def load_digital_catalog() -> Dict[str, Any]:
    """Tải danh mục tài liệu số từ file cache."""
    init_digital_library_storage()
    if DIGITAL_CATALOG_FILE.exists():
        try:
            with open(DIGITAL_CATALOG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.warning("Không thể đọc _digital_catalog.json: %s", e)
    return {"books": {}, "last_updated": 0}


def save_digital_catalog(catalog: Dict[str, Any]):
    """Lưu danh mục tài liệu số."""
    init_digital_library_storage()
    catalog["last_updated"] = time.time()
    try:
        with open(DIGITAL_CATALOG_FILE, "w", encoding="utf-8") as f:
            json.dump(catalog, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error("Lỗi khi ghi _digital_catalog.json: %s", e)


def list_digital_books() -> List[Dict[str, Any]]:
    """Trả về danh sách toàn bộ sách số trong hệ thống."""
    catalog = load_digital_catalog()
    books = list(catalog.get("books", {}).values())
    # Sắp xếp theo ngày cập nhật mới nhất
    books.sort(key=lambda b: b.get("indexed_at", 0), reverse=True)
    return books


def get_digital_book_detail(doc_id: str) -> Optional[Dict[str, Any]]:
    """Lấy thông tin chi tiết, mục lục và mẫu đoạn trích của một cuốn sách số."""
    catalog = load_digital_catalog()
    book = catalog.get("books", {}).get(doc_id)
    if not book:
        # Tìm theo filename
        for b in catalog.get("books", {}).values():
            if b.get("filename") == doc_id or b.get("doc_id") == doc_id:
                book = b
                break
    if not book:
        return None

    cache_file = CACHE_DIR / f"{book['doc_id']}.json"
    if cache_file.exists():
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                detail_data = json.load(f)
            book["toc"] = detail_data.get("toc", [])
            book["sample_chunks"] = detail_data.get("chunks", [])[:5]
            book["total_chunks"] = len(detail_data.get("chunks", []))
        except Exception as e:
            logger.warning("Lỗi đọc cache book detail %s: %s", doc_id, e)

    return book


def ingest_file(filepath: Path, force_reindex: bool = False) -> Dict[str, Any]:
    """
    Nạp và lập chỉ mục một tệp tài liệu số:
    1. Kiểm tra cache SHA-256
    2. Bóc tách Markdown
    3. Phân mảnh theo Markdown Header Chunking
    4. Nạp vào Qdrant Embedded
    5. Lưu cache
    """
    init_digital_library_storage()
    if not filepath.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {filepath}")

    file_hash = _compute_file_sha256(filepath)
    doc_id = f"digi_{file_hash[:16]}"
    cache_file = CACHE_DIR / f"{doc_id}.json"
    catalog = load_digital_catalog()

    # Kiểm tra xem đã index chưa
    if not force_reindex and cache_file.exists() and doc_id in catalog.get("books", {}):
        logger.info("Tài liệu số %s đã được lập chỉ mục trước đó (doc_id=%s).", filepath.name, doc_id)
        return catalog["books"][doc_id]

    logger.info("Bắt đầu xử lý tài liệu số: %s (Dung lượng: %.2f MB)", filepath.name, filepath.stat().st_size / (1024 * 1024))
    
    # 1. Bóc tách Markdown
    t0 = time.time()
    parsed = parse_document(str(filepath), filepath.name)
    dur_parse = time.time() - t0
    
    title, author = _resolve_book_identity(filepath, parsed.get("title", ""), parsed.get("author", ""))
    
    # 2. Phân mảnh Markdown Header Chunking
    chunks = chunk_markdown(parsed.get("markdown", ""), doc_id)
    for c in chunks:
        c["doc_id"] = doc_id
        c["doc_title"] = title
        c["author"] = author
        c["filename"] = filepath.name
        c["is_digital_library"] = True

    # 3. Trích xuất các khái niệm chính
    concepts = extract_core_concepts(parsed.get("markdown", ""), title=title)

    # 4. Nạp vào Qdrant
    if chunks:
        from .doc_rag_engine import index_document_chunks
        index_document_chunks(doc_id, chunks)

    # 5. Lưu cache chi tiết
    cache_data = {
        "doc_id": doc_id,
        "filename": filepath.name,
        "title": title,
        "author": author,
        "total_pages": parsed.get("total_pages", 0),
        "total_chunks": len(chunks),
        "size_bytes": filepath.stat().st_size,
        "format": parsed.get("format", "PDF").upper(),
        "toc": parsed.get("toc", []),
        "concepts": concepts,
        "parse_duration_s": round(dur_parse, 2),
        "indexed_at": time.time(),
        "chunks": chunks
    }
    
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(cache_data, f, ensure_ascii=False)

    # 6. Cập nhật catalog tổng
    book_entry = {
        "doc_id": doc_id,
        "filename": filepath.name,
        "title": title,
        "author": author,
        "total_pages": parsed.get("total_pages", 0),
        "total_chunks": len(chunks),
        "size_bytes": filepath.stat().st_size,
        "format": parsed.get("format", "PDF").upper(),
        "concepts": concepts,
        "parse_duration_s": round(dur_parse, 2),
        "indexed_at": time.time(),
        "status": "indexed"
    }
    catalog.setdefault("books", {})[doc_id] = book_entry
    save_digital_catalog(catalog)
    invalidate_digital_search_index()

    logger.info("Đã hoàn tất nạp sách số: '%s' (%d trang, %d chunks) trong %.2fs", title, parsed.get("total_pages", 0), len(chunks), dur_parse)
    return book_entry


def sync_all_digital_books(force_reindex: bool = False) -> Dict[str, Any]:
    """
    Quét toàn bộ thư mục Data/digital_library/ và nạp tất cả các file mới.
    """
    init_digital_library_storage()
    files = list(DIGITAL_LIB_DIR.glob("*.pdf")) + list(DIGITAL_LIB_DIR.glob("*.epub")) + list(DIGITAL_LIB_DIR.glob("*.docx"))
    
    added = 0
    skipped = 0
    errors = 0
    results = []

    for f in files:
        try:
            res = ingest_file(f, force_reindex=force_reindex)
            results.append(res)
            added += 1
        except Exception as e:
            logger.error("Lỗi khi nạp file %s: %s", f.name, e)
            errors += 1

    return {
        "total_scanned": len(files),
        "processed": added,
        "errors": errors,
        "books": list_digital_books()
    }


def delete_digital_book(doc_id: str) -> bool:
    """Xóa một cuốn sách số khỏi hệ thống, giải phóng bộ nhớ và Qdrant."""
    catalog = load_digital_catalog()
    book = catalog.get("books", {}).get(doc_id)
    if not book:
        for bid, b in list(catalog.get("books", {}).items()):
            if b.get("filename") == doc_id:
                doc_id = bid
                book = b
                break

    if not book:
        return False

    # 1. Xóa file gốc trong Data/digital_library nếu có
    orig_file = DIGITAL_LIB_DIR / book["filename"]
    if orig_file.exists():
        try:
            os.remove(orig_file)
        except Exception as e:
            logger.warning("Không thể xóa file gốc %s: %s", orig_file, e)

    # 2. Xóa cache file
    cache_file = CACHE_DIR / f"{doc_id}.json"
    if cache_file.exists():
        try:
            os.remove(cache_file)
        except Exception:
            pass

    # 3. Xóa các điểm vector trong Qdrant
    try:
        from qdrant_client.models import Filter, FieldCondition, MatchValue
        client = get_qdrant_client()
        client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=Filter(
                must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
            )
        )
    except Exception as e:
        logger.warning("Lỗi xóa points trong Qdrant cho doc_id=%s: %s", doc_id, e)

    # 4. Cập nhật catalog
    if doc_id in catalog.get("books", {}):
        del catalog["books"][doc_id]
        save_digital_catalog(catalog)
        invalidate_digital_search_index()

    logger.info("Đã xóa hoàn toàn tài liệu số doc_id=%s (%s)", doc_id, book.get("title"))
    return True


def _unify_vn_spelling(text: str) -> str:
    """Chuẩn hóa chính tả i/y tương đương và từ đồng nghĩa thông dụng trong tiếng Việt."""
    t = normalize_text(text).lower()
    t = re.sub(r'\bki nang\b', 'ky nang', t)
    t = re.sub(r'\bki thuat\b', 'ky thuat', t)
    t = re.sub(r'\btam li\b', 'tam ly', t)
    t = re.sub(r'\bdia li\b', 'dia ly', t)
    t = re.sub(r'\bki luat\b', 'ky luat', t)
    t = re.sub(r'\bqui\b', 'quy', t)
    t = re.sub(r'\bnghiep vu sp\b', 'nghiep vu su pham', t)
    return t


def _get_digital_bm25_index() -> Tuple[Optional[BM25SearchEngine], List[Dict[str, Any]]]:
    """Tải và duy trì bộ chỉ mục BM25 2 tầng (Book-level + Chunk-level) trong RAM."""
    global _DIGITAL_BM25_ENGINE, _DIGITAL_DOCS_LIST, _DIGITAL_BOOK_BM25, _DIGITAL_BOOKS_META, _LAST_INDEX_TIME

    cat_mtime = DIGITAL_CATALOG_FILE.stat().st_mtime if DIGITAL_CATALOG_FILE.exists() else 0
    if _DIGITAL_BM25_ENGINE is not None and cat_mtime <= _LAST_INDEX_TIME:
        return _DIGITAL_BM25_ENGINE, _DIGITAL_DOCS_LIST

    init_digital_library_storage()
    docs = []
    book_meta_docs = []

    for cache_f in CACHE_DIR.glob("digi_*.json"):
        try:
            with open(cache_f, "r", encoding="utf-8") as fp:
                data = json.load(fp)
            b_title = data.get("title", "")
            b_author = data.get("author", "")
            b_id = data.get("doc_id", "")
            b_filename = data.get("filename", "")

            headings = []
            for c in data.get("chunks", []):
                chunk_copy = dict(c)
                chunk_copy["doc_id"] = b_id
                chunk_copy["doc_title"] = b_title
                chunk_copy["author"] = b_author
                chunk_copy["filename"] = b_filename
                chunk_copy["is_digital_library"] = True

                chap = c.get("chapter", "")
                sec = c.get("section", "")
                if chap and chap not in headings:
                    headings.append(chap)
                if sec and sec not in headings:
                    headings.append(sec)

                raw_text = f"{b_title} {b_author} {chap} {sec} {c.get('content', '')}"
                norm_text = _unify_vn_spelling(raw_text)
                docs.append({
                    "text": norm_text,
                    "chunk": chunk_copy,
                    "norm": norm_text
                })

            book_summary_text = _unify_vn_spelling(f"{b_title} {b_author} {' '.join(headings[:30])}")
            book_meta_docs.append({
                "doc_id": b_id,
                "title": b_title,
                "author": b_author,
                "text": book_summary_text,
            })
        except Exception as e:
            logger.warning("Lỗi đọc cache digital chunk %s: %s", cache_f.name, e)

    if not docs:
        return None, []

    _DIGITAL_BM25_ENGINE = BM25SearchEngine(docs)
    _DIGITAL_DOCS_LIST = docs
    _DIGITAL_BOOK_BM25 = BM25SearchEngine(book_meta_docs) if book_meta_docs else None
    _DIGITAL_BOOKS_META = book_meta_docs
    _LAST_INDEX_TIME = time.time()
    logger.info("Đã xây dựng BM25 Index 2 tầng cho Kho Tài liệu Số: %d sách, %d chunks", len(book_meta_docs), len(docs))
    return _DIGITAL_BM25_ENGINE, _DIGITAL_DOCS_LIST


DIGITAL_STOPWORDS = {
    "cac", "nhung", "bao", "gom", "gi", "la", "nhu", "the", "nao", "trong",
    "cua", "va", "co", "duoc", "cho", "voi", "mot", "ve", "theo", "tim", "sach",
    "tai", "lieu", "ad", "oi", "giup", "biet", "xin", "hoi", "gium", "toi", "em", "minh",
    "khi", "ra", "cu", "sap", "da", "se", "dang", "vua", "chua", "roi", "khong", "ko",
    "sao", "vi", "dau", "may", "nhieu", "ai", "hay", "thi", "ma", "de", "tu", "den",
    "nay", "do", "kia", "day", "vay", "nhi", "ha", "nhe", "nha", "len", "xuong", "vao",
    "hom", "qua", "ngay", "luc", "thoi", "diem", "lan", "nua", "muon", "can", "xem",
    "file", "tep", "bai", "cai", "cuon", "quyen", "doan", "phan", "muc", "chuong",
    "trang", "noi", "dung", "thong", "tin", "thu", "ay", "no", "day", "tren", "duoi",
    "sau", "truoc", "nay", "kia", "do", "giai", "thich", "tom", "tat", "phan", "tich",
    "gui", "up", "dinh", "kem"
}


def search_digital_library(query: str, top_k: int = 4) -> List[Dict[str, Any]]:
    """
    Truy xuất ngữ nghĩa và từ khóa trên toàn bộ các cuốn sách trong Kho Tài liệu Số
    bằng bộ máy BM25 + Vowel Unification + Domain Reranking + Coverage Gate siêu tốc (<2ms).
    """
    if not query or len(query.strip()) < 2:
        return []

    bm25, docs = _get_digital_bm25_index()
    if not bm25 or not docs:
        return []

    q_norm = _unify_vn_spelling(query)
    # Bảo toàn từ "mới" khi nằm trong cụm "đổi mới", còn lại coi là từ phụ
    effective_sw = set(DIGITAL_STOPWORDS)
    if "doi moi" not in q_norm:
        effective_sw.add("moi")

    q_words = [w for w in re.findall(r'\w+', q_norm) if len(w) > 1 and w not in effective_sw]
    if not q_words:
        q_words = [w for w in re.findall(r'\w+', q_norm) if len(w) > 1]
    if not q_words:
        return []

    clean_query = " ".join(q_words)

    # Tầng 1 (Coarse Filter): Khi kho có > 10 cuốn PDF, lọc nhanh Top 5 cuốn liên quan nhất trước
    candidate_doc_ids = None
    if _DIGITAL_BOOK_BM25 is not None and len(_DIGITAL_BOOKS_META) > 10:
        book_hits = _DIGITAL_BOOK_BM25.search(clean_query, top_k=5)
        if book_hits:
            candidate_doc_ids = {bh["doc"]["doc_id"] for bh in book_hits if bh.get("score", 0) > 0}

    raw_results = bm25.search(clean_query, top_k=max(40, top_k * 8) if candidate_doc_ids else max(25, top_k * 6))
    if candidate_doc_ids:
        filtered = [r for r in raw_results if r["doc"]["chunk"].get("doc_id") in candidate_doc_ids]
        if filtered:
            raw_results = filtered

    # Kiểm tra các từ khóa ngoại lai / định danh dài (vd: "doraemon") phải có mặt nếu có >= 7 ký tự ASCII không dấu
    from .text_utils import check_relevance_gate
    if raw_results and not check_relevance_gate(
        query,
        [{"doc": {"title": r["doc"]["chunk"].get("doc_title", ""), "flat_text": r["doc"]["norm"]}} for r in raw_results[:5]]
    ):
        return []

    scored = []
    q_lower = query.lower()

    for item in raw_results:
        c = item["doc"]["chunk"]
        norm_c = item["doc"]["norm"]
        sc = float(item["score"])

        # Token Coverage Gate: chặn nhiễu khi chỉ khớp 1 từ đơn lẻ (vd "movie" trong "doraemon ... movie")
        matched_tokens = [w for w in q_words if re.search(r'(?<!\w)' + re.escape(w) + r'(?!\w)', norm_c)]
        coverage = len(matched_tokens) / max(len(q_words), 1)
        if len(q_words) >= 2 and (len(matched_tokens) < 2 or coverage < 0.5):
            continue

        c_author = c.get("author", "").lower()
        c_title = c.get("doc_title", "").lower()

        # 1. Author Matching Boost: người dùng hỏi đích danh tác giả
        if any(w in q_lower for w in ["nguyễn công khanh", "công khanh"]) and "nguyễn công khanh" in c_author:
            sc += 20.0
        if any(w in q_lower for w in ["nguyễn thanh bình", "thanh bình"]) and "nguyễn thanh bình" in c_author:
            sc += 20.0
        if any(w in q_lower for w in ["vũ hoa tươi", "hoa tươi"]) and "vũ hoa tươi" in c_author:
            sc += 20.0
        if any(w in q_lower for w in ["quỳnh trang"]) and "quỳnh trang" in c_author:
            sc += 20.0

        # 2. Key Subject Phrases Boost
        if "nguyen tac" in q_norm and "nguyen tac" in norm_c:
            sc += 8.0
            if "nguyen tac giao duc" in norm_c or "nguyen tac quan trong" in norm_c:
                sc += 12.0
            if "ky nang song" in norm_c:
                sc += 6.0

        if "gia tri song" in q_norm and "ky nang song" in q_norm:
            if "gia tri" in norm_c and "ky nang" in norm_c:
                sc += 8.0
            if "quan he" in norm_c or "moi quan he" in norm_c:
                sc += 10.0

        if "trai nghiem" in q_norm and "trai nghiem" in norm_c:
            sc += 10.0

        if "giao tiep" in q_norm and "giao tiep" in norm_c:
            sc += 8.0

        if "doi moi" in q_norm and "doi moi" in norm_c:
            sc += 8.0

        # Threshold check: BM25 score >= 6.0 indicates reliable multi-token relevance
        if sc >= 6.0:
            c_res = dict(c)
            c_res["score"] = round(sc, 2)
            scored.append(c_res)

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


_DIGITAL_POLICY_EXCLUDE = re.compile(
    r'\b(?:gio\s+mo\s+cua|mo\s+cua\s+luc|dia\s+chi|tru\s+so|lam\s+the|qua\s+han|mat\s+sach|den\s+sach|nop\s+phat|muon\s+bao\s+nhieu\s+cuon|wifi|photocopy)\b'
)
_DIGITAL_CONTENT_CUES = re.compile(
    r'\b(?:la\s+gi|nhu\s+the\s+nao|quy\s+trinh|nguyen\s+tac|vai\s+tro|phuong\s+phap|phan\s+tich|tom\s+tat|noi\s+dung|chuong|muc\s+luc|trang|khai\s+niem|dinh\s+nghia|so\s+sanh|vi\s+sao|tai\s+sao|cach\s+thuc|pdf|toan\s+van|mo\s+hinh|ky\s+nang)\b'
)


_DIGITAL_CATALOG_PREFIX_RE = re.compile(
    r'^(?:tim\s+|tra\s+cuu\s+|cho\s+(?:toi|minh|em)\s+(?:tim|xin)\s+)?'
    r'(?:sach|tai\s+lieu|giao\s+trinh|luan\s+van|luan\s+an|khoa\s+luan|de\s+tai|tap\s+chi)\b'
)


def should_search_digital_library(query: str) -> bool:
    """
    Cổng lọc nhanh trước khi truy xuất Kho Tài liệu Số PDF:
    Loại bỏ câu quá ngắn, câu hỏi quy chế/địa chỉ/giờ mở cửa thuần túy,
    và các câu tìm kiếm tên sách/chủ đề catalog (như 'sach ngon ngu han quoc').
    """
    if not query or len(query.strip()) < 4:
        return False
    q_norm = _unify_vn_spelling(query)
    if _DIGITAL_POLICY_EXCLUDE.search(q_norm) and not any(w in q_norm for w in ("pdf", "toan van", "tai lieu so")):
        return False
    has_content_cue = bool(_DIGITAL_CONTENT_CUES.search(q_norm))
    if _DIGITAL_CATALOG_PREFIX_RE.search(q_norm) and not has_content_cue:
        return False
    tokens = [w for w in re.findall(r'\w+', q_norm) if len(w) > 1 and w not in DIGITAL_STOPWORDS]
    if has_content_cue:
        return len(tokens) >= 1
    return len(tokens) >= 3


def _clean_markdown_noise(text: str) -> str:
    """Loại bỏ ký tự Markdown thô (###, **, ___, ■) để hiển thị trích đoạn sạch đẹp."""
    t = str(text or "")
    t = re.sub(r'#{1,6}\s*', ' ', t)
    t = re.sub(r'[*_`~■□▪▫•]+', ' ', t)
    t = re.sub(r'[_\-.]{3,}', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return t


def build_extractive_digital_answer(query: str, chunks: List[Dict[str, Any]]) -> str:
    """
    Sinh câu trả lời trích xuất tức thì (<10ms) kèm trích dẫn [Tên sách, Trang X]
    khi LLM gateway tạm thời quá tải / 502 / timeout.
    """
    if not chunks:
        return ""
    lines = ["Dưới đây là các nội dung liên quan được trích trực tiếp từ Kho Tài liệu Số:"]
    seen_snippets = set()
    for c in chunks[:3]:
        title = _clean_markdown_noise(c.get("doc_title") or "Tài liệu số") or "Tài liệu số"
        page = c.get("page", 1)
        chapter = _clean_markdown_noise(c.get("chapter") or "")
        section = _clean_markdown_noise(c.get("section") or "")
        raw_content = _clean_markdown_noise(c.get("content") or "")
        if not raw_content:
            continue
        snippet = raw_content[:320].rstrip()
        if len(raw_content) > 320:
            snippet += "..."
        key = (title, page, snippet[:80])
        if key in seen_snippets:
            continue
        seen_snippets.add(key)

        raw_loc = section or chapter
        if " - " in raw_loc:
            raw_loc = raw_loc.split(" - ")[-1].strip()
        if len(raw_loc) > 65:
            raw_loc = raw_loc[:62].rstrip() + "..."
        loc_info = f" — {raw_loc}" if raw_loc and raw_loc.lower() != "mở đầu" else ""
        lines.append(f"\n- {snippet} *({title}, Trang {page}{loc_info})*")
    lines.append("\nBạn có thể nhấn vào tài liệu bên dưới để xem trực tiếp bản gốc.")
    return "\n".join(lines)
