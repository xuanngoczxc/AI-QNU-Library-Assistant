"""
lib/doc_rag_engine.py — Embedded Qdrant & Markdown-First RAG Retrieval Engine.
Handles:
- Semantic Markdown Header Chunking (preserves # Chapters, ## Sections, Tables, Pages)
- Embedded Qdrant storage (persistent in ./storage/qdrant_db)
- Fast hybrid lexical/BM25 retrieval over document chunks
- Grounded citation prompt generation ([Trang X, Mục Y])
"""

import re
import math
import hashlib
import threading
from pathlib import Path
from typing import Dict, List, Optional, Any
from collections import Counter

from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct, Filter, FieldCondition, MatchValue

from .logging_setup import logger
from .text_utils import normalize_text

QDRANT_STORAGE_PATH = Path("storage/qdrant_db")
COLLECTION_NAME = "qnu_doc_chunks"
FASTEMBED_MODEL = "intfloat/multilingual-e5-small"
DEFAULT_VECTOR_SIZE = 4

_qdrant_client: Optional[QdrantClient] = None
_embedder = None
_embedder_checked = False
_embedder_lock = threading.Lock()


def _get_embedder():
    """Lazy load fastembed ONNX embedder nếu có cài đặt; trả về None nếu dùng chế độ BM25 nhẹ."""
    global _embedder, _embedder_checked
    if _embedder_checked:
        return _embedder
    with _embedder_lock:
        if _embedder_checked:
            return _embedder
        _embedder_checked = True
        try:
            from fastembed import TextEmbedding
            _embedder = TextEmbedding(model_name=FASTEMBED_MODEL)
            logger.info("Đã nạp fastembed ONNX model: %s", FASTEMBED_MODEL)
        except Exception as e:
            logger.info("fastembed chưa sẵn sàng (%s) -> dùng Qdrant + BM25 nhẹ", e)
            _embedder = None
    return _embedder


def _deterministic_point_id(chunk_id: str) -> int:
    """Sinh ID số nguyên ổn định qua các lần khởi động lại server."""
    return int(hashlib.md5(chunk_id.encode("utf-8")).hexdigest()[:12], 16)


def _target_vector_size() -> int:
    return 384 if _get_embedder() is not None else DEFAULT_VECTOR_SIZE


def _ensure_collection(client: QdrantClient, vector_size: int) -> None:
    collections = [c.name for c in client.get_collections().collections]
    if COLLECTION_NAME not in collections:
        client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
        )
        return
    try:
        info = client.get_collection(COLLECTION_NAME)
        cur_size = info.config.params.vectors.size  # type: ignore[union-attr]
        if cur_size != vector_size and vector_size != DEFAULT_VECTOR_SIZE:
            logger.info("Cập nhật kích thước vector Qdrant (%s -> %s)", cur_size, vector_size)
            client.delete_collection(COLLECTION_NAME)
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )
    except Exception:
        pass


def get_qdrant_client() -> QdrantClient:
    """Khởi tạo singleton Qdrant Client ở chế độ nhúng (Embedded)."""
    global _qdrant_client
    v_size = _target_vector_size()
    if _qdrant_client is None:
        QDRANT_STORAGE_PATH.mkdir(parents=True, exist_ok=True)
        try:
            _qdrant_client = QdrantClient(path=str(QDRANT_STORAGE_PATH))
            _ensure_collection(_qdrant_client, v_size)
            logger.info("Qdrant Embedded Engine sẵn sàng tại %s", QDRANT_STORAGE_PATH)
        except Exception as e:
            logger.warning("Không thể mở Qdrant trên đĩa (%s), fallback in-memory: %s", QDRANT_STORAGE_PATH, e)
            _qdrant_client = QdrantClient(location=":memory:")
            _ensure_collection(_qdrant_client, v_size)
    return _qdrant_client


def chunk_markdown(markdown_text: str, doc_id: str, max_chunk_words: int = 500) -> List[Dict[str, Any]]:
    """
    Kỹ thuật Markdown Header Chunking:
    - Bóc tách theo cấu trúc phân cấp `# Chương`, `## Mục`, `### Tiểu mục`.
    - Bảo toàn số trang từ thẻ `<!-- page: X -->`.
    - Bảo toàn tính toàn vẹn của Bảng biểu Markdown (`| ... |`).
    """
    if not markdown_text:
        return []

    lines = markdown_text.splitlines()
    chunks = []
    
    current_page = 1
    current_chapter = "Mở đầu"
    current_section = ""
    
    current_buffer = []
    current_word_count = 0
    chunk_idx = 0

    def flush_chunk():
        nonlocal chunk_idx, current_buffer, current_word_count
        if not current_buffer:
            return
        
        chunk_content = "\n".join(current_buffer).strip()
        if len(chunk_content) > 30:  # Bỏ qua đoạn quá ngắn/rác
            chunks.append({
                "chunk_id": f"{doc_id}_{chunk_idx}",
                "doc_id": doc_id,
                "page": current_page,
                "chapter": current_chapter,
                "section": current_section or current_chapter,
                "content": chunk_content,
                "word_count": current_word_count
            })
            chunk_idx += 1
        current_buffer = []
        current_word_count = 0

    in_table = False

    for line in lines:
        stripped = line.strip()
        
        # 1. Nhận diện số trang
        m_page = re.match(r'^<!--\s*page:\s*(\d+)\s*-->$', stripped, flags=re.IGNORECASE)
        if m_page:
            current_page = int(m_page.group(1))
            continue

        # 2. Nhận diện tiêu đề Markdown
        if stripped.startswith("# ") or stripped.startswith("## ") or stripped.startswith("### "):
            # Nếu trong buffer đã có nội dung, flush trước khi sang tiêu đề mới
            if current_word_count >= 150:
                flush_chunk()

            title_text = re.sub(r'^#+\s*', '', stripped).strip()
            if stripped.startswith("# "):
                current_chapter = title_text
                current_section = ""
            elif stripped.startswith("## "):
                current_section = title_text
            elif stripped.startswith("### "):
                current_section = f"{current_section} - {title_text}" if current_section else title_text

        # 3. Theo dõi bảng biểu
        if stripped.startswith("|") and stripped.endswith("|"):
            in_table = True
        elif in_table and not stripped.startswith("|"):
            in_table = False

        # Thêm dòng vào buffer
        current_buffer.append(line)
        line_words = len(stripped.split())
        current_word_count += line_words

        # Nếu vượt quá kích thước chunk và không đang nằm giữa một bảng biểu
        if current_word_count >= max_chunk_words and not in_table:
            flush_chunk()

    # Flush phần còn lại cuối cùng
    flush_chunk()
    return chunks


def index_document_chunks(doc_id: str, chunks: List[Dict[str, Any]]):
    """
    Nạp các đoạn trích (chunks) vào Qdrant Collection.
    Dùng vector ONNX fastembed nếu khả dụng, ngược lại fallback vector 4D + BM25 payload.
    """
    if not chunks:
        return

    client = get_qdrant_client()
    embedder = _get_embedder()
    vectors: List[List[float]] = []

    if embedder is not None:
        try:
            texts = [f"passage: {c.get('chapter', '')} {c.get('section', '')}\n{c.get('content', '')}" for c in chunks]
            vectors = [v.tolist() for v in embedder.embed(texts)]
        except Exception as e:
            logger.warning("Lỗi sinh vector fastembed, fallback vector 4D: %s", e)
            vectors = []

    points = []
    for idx, c in enumerate(chunks):
        vec = vectors[idx] if idx < len(vectors) else [0.1, 0.2, 0.3, 0.4]
        points.append(
            PointStruct(
                id=_deterministic_point_id(c["chunk_id"]),
                vector=vec,
                payload=c,
            )
        )

    client.upsert(collection_name=COLLECTION_NAME, points=points)
    logger.info("Đã lập chỉ mục Qdrant cho %d chunks của doc_id=%s", len(chunks), doc_id[:12])


def search_document_chunks(doc_id: str, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
    """
    Truy xuất các đoạn trích liên quan nhất bên trong một tài liệu cụ thể (doc_id)
    bằng thuật toán lai (Hybrid Vector RRF + BM25 payload) nếu có fastembed,
    hoặc BM25 Term Frequency trên payload.
    """
    client = get_qdrant_client()
    scroll_filter = Filter(
        must=[FieldCondition(key="doc_id", match=MatchValue(value=doc_id))]
    )

    # 1. Lọc tất cả chunks thuộc doc_id này từ Qdrant (hỗ trợ phân trang nếu > 1000 chunks)
    chunks = []
    try:
        offset = None
        while len(chunks) < 5000:
            scroll_res, next_offset = client.scroll(
                collection_name=COLLECTION_NAME,
                scroll_filter=scroll_filter,
                limit=1000,
                offset=offset,
                with_payload=True,
            )
            if not scroll_res:
                break
            chunks.extend(p.payload for p in scroll_res if p.payload)
            if next_offset is None:
                break
            offset = next_offset
    except Exception as e:
        logger.warning("Lỗi truy vấn Qdrant scroll: %s", e)
        return []

    if not chunks:
        return []

    # 2. Xếp hạng BM25 Term Frequency trên chunks
    q_norm = normalize_text(query).lower()
    q_tokens = [w for w in re.findall(r'\w+', q_norm) if len(w) >= 2]

    if not q_tokens:
        return chunks[:top_k]

    scored_chunks = []
    for c in chunks:
        content_norm = normalize_text(c.get("content", "")).lower()
        title_norm = normalize_text(f"{c.get('chapter', '')} {c.get('section', '')}").lower()

        score = 0.0
        c_words = content_norm.split()
        t_words = title_norm.split()

        for token in q_tokens:
            tf_content = c_words.count(token)
            if tf_content > 0:
                score += (tf_content / (tf_content + 1.5)) * 2.0
            if token in t_words:
                score += 3.0

        if q_norm in content_norm:
            score += 5.0

        if score > 0:
            scored_chunks.append((score, c))

    scored_chunks.sort(key=lambda x: x[0], reverse=True)
    bm25_ranked = [item[1] for item in scored_chunks]

    # 3. Nếu fastembed khả dụng & collection đang dùng vector 384D -> kết hợp RRF
    embedder = _get_embedder()
    if embedder is not None:
        try:
            q_vec = next(embedder.embed([f"query: {query}"])).tolist()
            if hasattr(client, "query_points"):
                vec_hits = client.query_points(
                    collection_name=COLLECTION_NAME,
                    query=q_vec,
                    query_filter=scroll_filter,
                    limit=max(top_k * 3, 10),
                    with_payload=True,
                ).points
            else:
                vec_hits = client.search(
                    collection_name=COLLECTION_NAME,
                    query_vector=q_vec,
                    query_filter=scroll_filter,
                    limit=max(top_k * 3, 10),
                    with_payload=True,
                )

            rrf_scores: Dict[str, float] = {}
            by_id: Dict[str, Dict[str, Any]] = {}
            for rank, c in enumerate(bm25_ranked[: max(top_k * 3, 10)], 1):
                cid = str(c.get("chunk_id", rank))
                by_id[cid] = c
                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60 + rank)
            for rank, hit in enumerate(vec_hits, 1):
                p = getattr(hit, "payload", None) or {}
                if not p:
                    continue
                cid = str(p.get("chunk_id", rank))
                by_id[cid] = p
                rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (60 + rank)

            if by_id:
                merged = sorted(by_id.keys(), key=lambda k: rrf_scores[k], reverse=True)
                return [by_id[k] for k in merged[:top_k]]
        except Exception as e:
            logger.debug("Bỏ qua hybrid vector search, dùng BM25 thuần: %s", e)

    return bm25_ranked[:top_k]


def build_grounded_rag_prompt(query: str, chunks: List[Dict[str, Any]], doc_meta: Optional[Dict[str, Any]] = None) -> str:
    """
    Tạo cấu trúc prompt kiểm soát chống ảo giác, yêu cầu dẫn chứng chính xác số trang và tài liệu nguồn.
    """
    doc_meta = doc_meta or {}
    single_title = doc_meta.get("title")

    context_blocks = []
    titles_seen = []
    for i, c in enumerate(chunks, 1):
        p_num = c.get("page", 1)
        chap = c.get("chapter", "")
        sec = c.get("section", "")
        b_title = c.get("doc_title") or single_title or "Tài liệu Thư viện"
        b_author = c.get("author") or doc_meta.get("author") or ""
        if b_title not in titles_seen:
            titles_seen.append(b_title)

        author_part = f" - Tác giả: {b_author}" if b_author else ""
        header_part = f" | {chap} - {sec}" if (chap or sec) else ""
        ctx_header = f"[Trích đoạn {i} | Nguồn: '{b_title}'{author_part} | Trang {p_num}{header_part}]"
        context_blocks.append(f"{ctx_header}\n{c.get('content', '')}")

    joined_context = "\n\n---\n\n".join(context_blocks)
    docs_summary = ", ".join(f"'{t}'" for t in titles_seen) if titles_seen else (f"'{single_title}'" if single_title else "Kho Tài liệu Số Thư viện QNU")

    prompt = (
        f"Bạn là trợ lý học thuật chuyên sâu của Thư viện QNU.\n"
        f"Dưới đây là các đoạn trích từ tài liệu: {docs_summary}.\n\n"
        f"NỘI DUNG TRÍCH ĐOẠN:\n"
        f"{joined_context}\n\n"
        f"CÂU HỎI CỦA BẠN ĐỌC: {query}\n\n"
        f"QUY TẮC BẮT BUỘC KHI TRẢ LỜI:\n"
        f"1. CHỈ sử dụng thông tin có trong các đoạn trích trên. Nếu các đoạn trích hoàn toàn KHÔNG liên quan hoặc không chứa thông tin về câu hỏi của bạn đọc, chỉ trả lời ngắn gọn đúng một câu: \"Tài liệu hiện có không đề cập đến nội dung này.\" (KHÔNG tóm tắt các nội dung không liên quan trong trích đoạn). Chỉ giải thích chi tiết dựa trên trích đoạn khi trích đoạn thực sự đề cập đến vấn đề được hỏi.\n"
        f"2. Mọi thông tin cốt lõi, số liệu, nguyên tắc hoặc định nghĩa đều PHẢI ghi rõ nguồn số trang theo định dạng: `[Trang X]` (hoặc `[Tên sách, Trang X]` nếu tổng hợp từ nhiều sách).\n"
        f"3. Trình bày khoa học, súc tích, các ý chính xuống dòng rõ ràng với gạch đầu dòng.\n"
        f"4. Trả lời bằng tiếng Việt chuẩn xác, tôn trọng bạn đọc."
    )
    return prompt

