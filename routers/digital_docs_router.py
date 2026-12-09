"""Digital document management and view-only reader routes."""

import asyncio
import hashlib
from pathlib import Path
from typing import Optional
from urllib.parse import quote
from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File, Form, Query, Body
from fastapi.responses import FileResponse

from lib.state import is_valid_admin_token
from lib.digital_library_manager import (
    DIGITAL_LIB_DIR,
    list_digital_books,
    ingest_file,
    sync_all_digital_books,
    delete_digital_book,
    get_digital_book_detail,
)

router = APIRouter()


@router.post("/api/admin/digital-docs")
async def admin_list_digital_docs(data: dict = Body(...)):
    if not is_valid_admin_token(data.get("token", "")):
        raise HTTPException(401, "Token không hợp lệ")
    books = await asyncio.to_thread(list_digital_books)
    total_pages = sum(b.get("total_pages", 0) for b in books)
    total_chunks = sum(b.get("total_chunks", 0) for b in books)
    return {
        "status": "ok",
        "total_books": len(books),
        "total_pages": total_pages,
        "total_chunks": total_chunks,
        "books": books,
    }


@router.post("/api/admin/digital-docs/upload")
async def admin_upload_digital_doc(
    background_tasks: BackgroundTasks,
    token: str = Form(...),
    file: UploadFile = File(...),
):
    if not is_valid_admin_token(token):
        raise HTTPException(401, "Token không hợp lệ")
    safe_name = Path(file.filename or "document.pdf").name
    ext = Path(safe_name).suffix.lower()
    if ext not in (".pdf", ".epub", ".docx"):
        raise HTTPException(400, "Chỉ chấp nhận tệp định dạng .pdf, .epub hoặc .docx")

    content = await file.read()
    if len(content) > 60 * 1024 * 1024:
        raise HTTPException(400, "Kích thước tệp vượt quá 60MB")

    DIGITAL_LIB_DIR.mkdir(parents=True, exist_ok=True)
    target_path = DIGITAL_LIB_DIR / safe_name
    await asyncio.to_thread(target_path.write_bytes, content)

    # Chạy ingest ở nền (threadpool) để không làm treo event loop hay timeout proxy
    background_tasks.add_task(ingest_file, target_path, True)
    doc_id = hashlib.sha256(content).hexdigest()[:16]
    pending_book = {
        "doc_id": doc_id,
        "title": Path(safe_name).stem,
        "author": "Đang trích xuất...",
        "filename": safe_name,
        "total_pages": 0,
        "total_chunks": 0,
        "concepts": [],
        "status": "indexing",
    }
    return {"status": "ok", "indexing": True, "book": pending_book}


@router.post("/api/admin/digital-docs/sync")
async def admin_sync_digital_docs(
    background_tasks: BackgroundTasks,
    data: dict = Body(...),
):
    if not is_valid_admin_token(data.get("token", "")):
        raise HTTPException(401, "Token không hợp lệ")
    background_tasks.add_task(sync_all_digital_books)
    books = await asyncio.to_thread(list_digital_books)
    return {
        "status": "ok",
        "syncing": True,
        "total_books": len(books),
        "total_pages": sum(b.get("total_pages", 0) for b in books),
        "total_chunks": sum(b.get("total_chunks", 0) for b in books),
        "books": books,
    }


@router.post("/api/admin/digital-docs/delete")
async def admin_delete_digital_doc(data: dict = Body(...)):
    if not is_valid_admin_token(data.get("token", "")):
        raise HTTPException(401, "Token không hợp lệ")
    doc_id = data.get("doc_id", "")
    if not doc_id:
        raise HTTPException(400, "Thiếu doc_id")
    deleted = delete_digital_book(doc_id)
    return {"status": "ok" if deleted else "not_found"}


@router.post("/api/admin/digital-docs/detail")
async def admin_digital_doc_detail(data: dict = Body(...)):
    if not is_valid_admin_token(data.get("token", "")):
        raise HTTPException(401, "Token không hợp lệ")
    doc_id = data.get("doc_id", "")
    if not doc_id:
        raise HTTPException(400, "Thiếu doc_id")
    detail = get_digital_book_detail(doc_id)
    if not detail:
        raise HTTPException(404, "Không tìm thấy thông tin tài liệu")
    return {"status": "ok", "book": detail}


@router.get("/api/admin/digital-docs/raw/{doc_id}")
async def admin_get_digital_doc_raw(
    doc_id: str,
    token: str = Query(...),
    download: Optional[int] = Query(None),
):
    """Trả về nguyên tệp gốc (PDF/EPUB/DOCX) để xem trực tiếp hoặc tải về."""
    if not is_valid_admin_token(token):
        raise HTTPException(401, "Token không hợp lệ")
    detail = get_digital_book_detail(doc_id)
    if not detail:
        raise HTTPException(404, "Không tìm thấy thông tin tài liệu số")
    filename = detail.get("filename")
    if not filename:
        raise HTTPException(404, "Tài liệu không có tên tệp gốc")
    file_path = DIGITAL_LIB_DIR / filename
    if not file_path.exists():
        raise HTTPException(404, f"Không tìm thấy tệp gốc trên máy chủ: {filename}")

    ext = file_path.suffix.lower()
    media_type = "application/pdf"
    if ext == ".epub":
        media_type = "application/epub+zip"
    elif ext == ".docx":
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif ext in (".jpg", ".jpeg"):
        media_type = "image/jpeg"
    elif ext == ".png":
        media_type = "image/png"

    encoded_fn = quote(filename)
    disp_type = "attachment" if download else "inline"
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        headers={
            "Content-Disposition": f"{disp_type}; filename*=UTF-8''{encoded_fn}",
            "Accept-Ranges": "bytes",
            "Cache-Control": "public, max-age=3600",
        },
    )


@router.get("/api/digital-docs/view/{doc_id}")
async def public_view_digital_doc(doc_id: str):
    """Chỉ hiển thị xem trực tiếp tệp PDF/tài liệu số cho bạn đọc (inline, không cho tải về)."""
    detail = get_digital_book_detail(doc_id)
    if not detail:
        raise HTTPException(404, "Không tìm thấy thông tin tài liệu số")
    filename = detail.get("filename")
    if not filename:
        raise HTTPException(404, "Tài liệu không có tên tệp gốc")
    file_path = DIGITAL_LIB_DIR / filename
    if not file_path.exists():
        raise HTTPException(404, f"Không tìm thấy tệp trên máy chủ: {filename}")

    ext = file_path.suffix.lower()
    media_type = "application/pdf"
    if ext == ".epub":
        media_type = "application/epub+zip"
    elif ext == ".docx":
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    encoded_fn = quote(filename)
    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{encoded_fn}",
            "Accept-Ranges": "bytes",
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
