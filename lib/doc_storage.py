"""
lib/doc_storage.py — Content-Addressable Storage (CAS) & Session Lifecycle Manager.
Provides:
- Deduplication via SHA-256 hash (100% deduplication of uploaded files)
- Hierarchical SSD storage: storage/docs/xx/yy/{hash}.ext
- Session active document binding: storage/sessions/{session_id}
- Automatic TTL cleanup for transient session data
"""

import os
import time
import json
import hashlib
import shutil
from pathlib import Path
from typing import Optional, Dict, Any, List

from .logging_setup import logger

BASE_STORAGE_DIR = Path("storage")
DOCS_DIR = BASE_STORAGE_DIR / "docs"
SESSIONS_DIR = BASE_STORAGE_DIR / "sessions"


def init_storage():
    """Khởi tạo cấu trúc thư mục lưu trữ nếu chưa có."""
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)


def compute_file_hash(content: bytes) -> str:
    """Tính mã băm SHA-256 từ nội dung byte của file."""
    return hashlib.sha256(content).hexdigest()


def get_cas_paths(file_hash: str, ext: str = ".pdf") -> Dict[str, Path]:
    """
    Sinh đường dẫn phân cấp 2 tầng theo mã băm SHA-256:
    storage/docs/a1/b2/a1b2c3...pdf
    """
    ext = ext if ext.startswith(".") else f".{ext}"
    sub_dir = DOCS_DIR / file_hash[:2] / file_hash[2:4]
    sub_dir.mkdir(parents=True, exist_ok=True)
    
    return {
        "dir": sub_dir,
        "file": sub_dir / f"{file_hash}{ext}",
        "markdown": sub_dir / f"{file_hash}.md",
        "meta": sub_dir / f"{file_hash}.meta.json",
    }
 

def save_document(file_content: bytes, filename: str) -> Dict[str, Any]:
    """
    Lưu file theo Content-Addressable Storage (CAS).
    Nếu file đã tồn tại (trùng mã băm), tái sử dụng ngay lập tức mà không ghi đè.
    """
    init_storage()
    file_hash = compute_file_hash(file_content)
    ext = Path(filename).suffix.lower()
    paths = get_cas_paths(file_hash, ext)

    is_duplicate = paths["file"].exists() and paths["meta"].exists()
    
    if is_duplicate:
        logger.info("File %s đã tồn tại trong CAS (hash=%s), tái sử dụng.", filename, file_hash[:12])
        try:
            with open(paths["meta"], "r", encoding="utf-8") as f:
                meta = json.load(f)
            return {
                "doc_id": file_hash,
                "file_path": str(paths["file"]),
                "is_new": False,
                "metadata": meta
            }
        except Exception:
            pass

    # Ghi file mới
    with open(paths["file"], "wb") as f:
        f.write(file_content)

    meta = {
        "doc_id": file_hash,
        "original_filename": filename,
        "extension": ext,
        "size_bytes": len(file_content),
        "created_at": time.time(),
        "file_path": str(paths["file"])
    }
    with open(paths["meta"], "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    return {
        "doc_id": file_hash,
        "file_path": str(paths["file"]),
        "is_new": True,
        "metadata": meta
    }


def save_document_markdown(doc_id: str, markdown_text: str, parsed_metadata: Dict[str, Any]):
    """Lưu bản Markdown đã chuyển đổi và metadata bóc tách."""
    paths = get_cas_paths(doc_id)
    with open(paths["markdown"], "w", encoding="utf-8") as f:
        f.write(markdown_text)

    # Cập nhật metadata chi tiết
    if paths["meta"].exists():
        try:
            with open(paths["meta"], "r", encoding="utf-8") as f:
                cur_meta = json.load(f)
        except Exception:
            cur_meta = {}
    else:
        cur_meta = {"doc_id": doc_id}

    cur_meta.update({
        "title": parsed_metadata.get("title", ""),
        "author": parsed_metadata.get("author", ""),
        "total_pages": parsed_metadata.get("total_pages", 0),
        "toc": parsed_metadata.get("toc", []),
        "format": parsed_metadata.get("format", ""),
        "parsed_at": time.time()
    })

    with open(paths["meta"], "w", encoding="utf-8") as f:
        json.dump(cur_meta, f, ensure_ascii=False, indent=2)

def get_document_meta(doc_id: str) -> Optional[Dict[str, Any]]:
    """Đọc metadata của tài liệu từ CAS."""
    paths = get_cas_paths(doc_id)
    if paths["meta"].exists():
        try:
            with open(paths["meta"], "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None
    return None


def get_document_markdown(doc_id: str) -> Optional[str]:
    """Đọc văn bản Markdown đã bóc tách của tài liệu."""
    paths = get_cas_paths(doc_id)
    if paths["markdown"].exists():
        try:
            with open(paths["markdown"], "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            return None
    return None


# ── Session Management (Quản lý tài liệu theo phiên) ──

def bind_document_to_session(session_id: str, doc_id: str, doc_info: Dict[str, Any]):
    """Gắn tài liệu hiện hoạt (Active Document) vào phiên chat."""
    init_storage()
    sess_dir = SESSIONS_DIR / session_id
    sess_dir.mkdir(parents=True, exist_ok=True)
    
    session_file = sess_dir / "active_doc.json"
    session_data = {
        "session_id": session_id,
        "doc_id": doc_id,
        "updated_at": time.time(),
        "info": doc_info
    }
    with open(session_file, "w", encoding="utf-8") as f:
        json.dump(session_data, f, ensure_ascii=False, indent=2)


def get_session_active_doc(session_id: str) -> Optional[Dict[str, Any]]:
    """Lấy thông tin tài liệu hiện hoạt của phiên chat."""
    session_file = SESSIONS_DIR / session_id / "active_doc.json"
    if session_file.exists():
        try:
            with open(session_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                return data
        except Exception:
            return None
    return None


def clear_session_active_doc(session_id: str) -> bool:
    """Gỡ bỏ tài liệu khỏi phiên chat."""
    sess_dir = SESSIONS_DIR / session_id
    if sess_dir.exists():
        try:
            shutil.rmtree(sess_dir)
            return True
        except Exception as e:
            logger.warning("Lỗi gỡ bỏ session %s: %s", session_id, e)
    return False


def clean_expired_sessions(ttl_seconds: int = 7200):
    """
    Dọn dẹp các thư mục phiên chat không hoạt động quá TTL (mặc định 2 giờ).
    Chỉ dọn thư mục session tạm, không xóa kho tài liệu CAS.
    """
    now = time.time()
    if not SESSIONS_DIR.exists():
        return
    for item in SESSIONS_DIR.iterdir():
        if item.is_dir():
            s_file = item / "active_doc.json"
            if s_file.exists():
                try:
                    mtime = s_file.stat().st_mtime
                    if now - mtime > ttl_seconds:
                        shutil.rmtree(item)
                except Exception:
                    pass

