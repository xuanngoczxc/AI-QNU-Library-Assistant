"""
lib/session_article.py — Ephemeral per-session uploaded article store (RAM-only, TTL + LRU).
Allows users to attach a PDF/DOCX article in chat, ask multi-turn Q&A on its content,
or find related books in QNU's 37,559 catalog — without writing files to disk or Qdrant.
"""

from __future__ import annotations

import hashlib
import io
import math
import re
import time
from collections import Counter, OrderedDict
from typing import Any, Dict, List, Optional

from .cross_recommender import extract_article_search_profile
from .text_utils import normalize_text

MAX_FILE_BYTES = 15 * 1024 * 1024  # 15 MB
SESSION_TTL_SEC = 1800  # 30 minutes
MAX_SESSIONS = 50
MAX_DOCS_PER_SESSION = 5

# In-memory LRU store: session_id -> {"docs": [article_record, ...], "updated_at": float}
_SESSION_ARTICLES: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()


def _prune_expired() -> None:
    now = time.time()
    expired = [sid for sid, rec in _SESSION_ARTICLES.items() if now - rec.get("updated_at", 0) > SESSION_TTL_SEC]
    for sid in expired:
        _SESSION_ARTICLES.pop(sid, None)
    while len(_SESSION_ARTICLES) > MAX_SESSIONS:
        _SESSION_ARTICLES.popitem(last=False)


def _extract_pdf_pages(content: bytes) -> List[Dict[str, Any]]:
    import fitz

    doc = fitz.open(stream=content, filetype="pdf")
    total_pages = len(doc)
    # Read first 20 pages + last 3 pages (references) to stay fast on large files
    if total_pages <= 23:
        page_indices = list(range(total_pages))
    else:
        page_indices = list(range(20)) + list(range(total_pages - 3, total_pages))

    pages: List[Dict[str, Any]] = []
    for idx in page_indices:
        raw_txt = (doc[idx].get_text("text") or "").strip()
        cleaned = re.sub(r"[ \t]+", " ", raw_txt)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        if cleaned:
            pages.append({"page": idx + 1, "text": cleaned})
    doc.close()

    total_chars = sum(len(re.sub(r"\s+", "", p["text"])) for p in pages)
    if total_chars < 100:
        raise ValueError(
            "File PDF này là bản ảnh scan chưa có lớp văn bản. "
            "Vui lòng dùng file PDF có text hoặc copy phần tóm tắt dán trực tiếp vào ô chat."
        )
    return pages, total_pages


def _extract_docx_pages(content: bytes) -> List[Dict[str, Any]]:
    from docx import Document

    doc = Document(io.BytesIO(content))
    parts: List[str] = []
    for p in doc.paragraphs:
        t = (p.text or "").strip()
        if t:
            parts.append(t)
    for tbl in doc.tables:
        for row in tbl.rows:
            row_txt = " | ".join((c.text or "").strip() for c in row.cells if (c.text or "").strip())
            if row_txt:
                parts.append(row_txt)
    full = "\n".join(parts).strip()
    if len(re.sub(r"\s+", "", full)) < 80:
        raise ValueError("File DOCX không có đủ nội dung văn bản để phân tích.")

    # Split into virtual pages (~2200 chars each) for clean citations
    pages: List[Dict[str, Any]] = []
    chunk_size = 2200
    for i in range(0, len(full), chunk_size):
        pages.append({"page": (i // chunk_size) + 1, "text": full[i:i + chunk_size]})
    return pages, len(pages)


def _chunk_pages(pages: List[Dict[str, Any]], max_chars: int = 700, overlap: int = 120) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    for p in pages:
        page_num = p["page"]
        txt = p["text"]
        if len(txt) <= max_chars:
            chunks.append({"page": page_num, "text": txt})
            continue
        start = 0
        while start < len(txt):
            end = min(len(txt), start + max_chars)
            piece = txt[start:end].strip()
            if len(piece) >= 40:
                chunks.append({"page": page_num, "text": piece})
            if end >= len(txt):
                break
            start = max(start + 1, end - overlap)
    return chunks


class _MiniBM25:
    """Lightweight BM25 over a single uploaded article's chunks (runs in <5ms in RAM)."""

    def __init__(self, chunks: List[Dict[str, Any]]):
        self.chunks = chunks
        self.tokenized = [normalize_text(c["text"]).split() for c in chunks]
        self.n = len(chunks)
        self.avgdl = (sum(len(t) for t in self.tokenized) / self.n) if self.n else 1.0
        self.df: Counter = Counter()
        for toks in self.tokenized:
            for w in set(toks):
                self.df[w] += 1

    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        if not self.n:
            return []
        q_toks = [w for w in normalize_text(query).split() if len(w) >= 2]
        if not q_toks:
            return [{"page": c["page"], "text": c["text"], "score": 0.0} for c in self.chunks[:top_k]]

        k1, b = 1.5, 0.75
        scored = []
        for idx, toks in enumerate(self.tokenized):
            if not toks:
                continue
            tf_map = Counter(toks)
            dl = len(toks)
            score = 0.0
            for qt in q_toks:
                tf = tf_map.get(qt, 0)
                if tf == 0:
                    continue
                df = self.df.get(qt, 0)
                idf = math.log(1.0 + (self.n - df + 0.5) / (df + 0.5))
                denom = tf + k1 * (1.0 - b + b * dl / self.avgdl)
                score += idf * (tf * (k1 + 1.0)) / denom
            if score > 0:
                scored.append((score, idx))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "page": self.chunks[idx]["page"],
                "text": self.chunks[idx]["text"],
                "score": round(sc, 3),
            }
            for sc, idx in scored[:top_k]
        ]


def store_session_article(session_id: str, content: bytes, filename: str) -> Dict[str, Any]:
    """Extract text & build ephemeral in-memory index for a session. Discards raw binary bytes immediately."""
    if not content:
        raise ValueError("File tải lên bị rỗng.")
    if len(content) > MAX_FILE_BYTES:
        raise ValueError("File vượt quá giới hạn 15 MB.")

    fname = (filename or "tai_lieu.pdf").strip()
    ext = fname.rsplit(".", 1)[-1].lower() if "." in fname else ""
    if ext == "pdf":
        pages, total_pages = _extract_pdf_pages(content)
    elif ext == "docx":
        pages, total_pages = _extract_docx_pages(content)
    else:
        raise ValueError("Chỉ hỗ trợ file bài báo định dạng .pdf hoặc .docx.")

    full_text = "\n\n".join(f"[Trang {p['page']}]\n{p['text']}" for p in pages)
    chunks = _chunk_pages(pages)
    bm25 = _MiniBM25(chunks)
    profile = extract_article_search_profile(full_text)
    title = profile.get("article_title") or fname
    doc_id = "sess_" + hashlib.sha1(f"{session_id}:{fname}:{len(content)}".encode("utf-8")).hexdigest()[:12]

    meta = {
        "doc_id": doc_id,
        "original_filename": fname,
        "title": title,
        "author": "",
        "format": ext.upper(),
        "total_pages": total_pages,
        "total_chunks": len(chunks),
        "expires_in_sec": SESSION_TTL_SEC,
    }

    _prune_expired()
    sess = _SESSION_ARTICLES.get(session_id)
    if not sess:
        sess = {"docs": [], "updated_at": time.time()}
        _SESSION_ARTICLES[session_id] = sess

    new_doc = {
        "doc_id": doc_id,
        "meta": meta,
        "pages": pages,
        "chunks": chunks,
        "bm25": bm25,
        "full_text": full_text,
        "profile": profile,
    }
    # Replace if same doc_id or same filename, else append (capped at MAX_DOCS_PER_SESSION)
    docs_list: List[Dict[str, Any]] = [
        d for d in sess["docs"]
        if d["doc_id"] != doc_id and d["meta"].get("original_filename") != fname
    ]
    docs_list.append(new_doc)
    if len(docs_list) > MAX_DOCS_PER_SESSION:
        docs_list = docs_list[-MAX_DOCS_PER_SESSION:]
    sess["docs"] = docs_list
    sess["updated_at"] = time.time()
    _SESSION_ARTICLES.move_to_end(session_id)
    return {"doc_id": doc_id, "meta": meta, "docs": [d["meta"] for d in docs_list]}


def get_session_articles(session_id: str) -> List[Dict[str, Any]]:
    _prune_expired()
    sess = _SESSION_ARTICLES.get(session_id)
    if not sess or not sess.get("docs"):
        return []
    sess["updated_at"] = time.time()
    _SESSION_ARTICLES.move_to_end(session_id)
    return sess["docs"]


def get_session_article(session_id: str) -> Optional[Dict[str, Any]]:
    docs = get_session_articles(session_id)
    return docs[-1] if docs else None


def clear_session_article(session_id: str, doc_id: Optional[str] = None) -> bool:
    if not doc_id:
        return _SESSION_ARTICLES.pop(session_id, None) is not None
    sess = _SESSION_ARTICLES.get(session_id)
    if not sess:
        return False
    before = len(sess.get("docs", []))
    sess["docs"] = [d for d in sess.get("docs", []) if d["doc_id"] != doc_id]
    if not sess["docs"]:
        _SESSION_ARTICLES.pop(session_id, None)
    return len(sess.get("docs", [])) < before or (session_id not in _SESSION_ARTICLES and before > 0)


def search_session_article_chunks(session_id: str, query: str, top_k: int = 6) -> List[Dict[str, Any]]:
    docs = get_session_articles(session_id)
    if not docs:
        return []
    all_hits: List[Dict[str, Any]] = []
    for d in docs:
        doc_label = d["meta"].get("original_filename") or d["meta"].get("title") or "Tài liệu"
        hits = d["bm25"].search(query, top_k=top_k)
        if not hits and d["chunks"]:
            hits = [{"page": c["page"], "text": c["text"], "score": 0.0} for c in d["chunks"][:2]]
        for h in hits:
            all_hits.append({**h, "doc_title": doc_label})
    all_hits.sort(key=lambda x: x.get("score", 0.0), reverse=True)
    return all_hits[:top_k]


def classify_session_article_query(query: str, docs_or_rec: Any) -> str:
    """
    Decide how to route a query when one or more session articles are attached:
    - 'article_recommend': user wants library books/theses related to the attached article(s)
    - 'article_qa': user is asking about content inside the attached article(s)
    - 'bypass': user is asking an unrelated library catalog/policy question (avoid getting stuck)
    """
    q_norm = normalize_text(query)
    if not q_norm:
        return "bypass"

    docs = docs_or_rec if isinstance(docs_or_rec, list) else [docs_or_rec]

    has_file_ref = bool(re.search(
        r"\b(?:file\s+nay|cac\s+file|bai\s+nay|cac\s+bai|bai\s+bao\s+nay|bai\s+viet\s+nay|tai\s+lieu\s+nay|cac\s+tai\s+lieu|tai\s+lieu\s+vua|tai\s+lieu\s+dinh\s+kem|trong\s+file|trong\s+bai|trong\s+tai\s+lieu|tac\s+gia\s+bai)\b",
        q_norm,
    ))
    wants_rec = bool(
        re.search(r"\b(?:goi\s+y|tim|de\s+xuat|tuong\s+tu|lien\s+quan|tham\s+khao)\b", q_norm)
        and re.search(r"\b(?:sach|tai\s+lieu|giao\s+trinh|luan\s+van|luan\s+an|nguon)\b", q_norm)
    )
    wants_qa_kw = bool(re.search(
        r"\b(?:tom\s+tat|phuong\s+phap|ket\s+qua|ket\s+luan|muc\s+tieu|noi\s+dung\s+chinh|y\s+chinh|muc\s+luc|giai\s+thich|phan\s+tich|nhan\s+xet|so\s+sanh|muc\s+\d+|chuong\s+\d+|trang\s+\d+|bang\s+\d+)\b",
        q_norm,
    ))

    is_policy = bool(re.search(
        r"\b(?:quy\s+che|noi\s+quy|gio\s+mo\s+cua|lam\s+the|muon\s+sach|tra\s+sach|qua\s+han|thu\s+vien\s+mo\s+cua|phong\s+doc)\b",
        q_norm,
    ))
    is_code = bool(re.search(r"\b(?:isbn|dkcb|ddc|cutter|udc|chi\s+so\s+phan\s+loai)\b", q_norm)) or bool(
        re.search(r"\b[a-z]{1,4}\d{2,5}[a-z]?\b", q_norm)
    )
    if (is_policy or is_code) and not has_file_ref:
        return "bypass"

    if wants_rec and (has_file_ref or not re.search(r"\b(?:cua\s+tac\s+gia|nam\s+\d{4}|nganh\s+|ve\s+(?!bai|file|tai\s+lieu|chu\s+de\s+nay))", q_norm)):
        if re.search(r"\b(?:tim|tra\s+cuu)\s+(?:sach|giao\s+trinh|luan\s+van)\s+(?!lien\s+quan|tuong\s+tu|cua\s+bai|cho\s+bai|theo\s+bai)\w+", q_norm) and not has_file_ref:
            return "bypass"
        return "article_recommend"

    if not has_file_ref and not wants_qa_kw:
        if re.search(r"\b(?:tim\s+sach|sach\s+ve|giao\s+trinh\s+ve|luan\s+van\s+ve|sach\s+cua\s+tac\s+gia|co\s+bao\s+nhieu\s+cuon)\b", q_norm):
            return "bypass"

    if has_file_ref or wants_qa_kw:
        return "article_qa"

    for d in docs:
        hits = d["bm25"].search(query, top_k=1)
        if hits and hits[0]["score"] >= 3.5:
            return "article_qa"

    return "bypass"
