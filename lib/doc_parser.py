"""
lib/doc_parser.py — Markdown-First Document Parser for Academic RAG.
Converts PDF, EPUB, DOCX into clean, structured Markdown preserving:
- Semantic hierarchy (# Chapter, ## Section)
- Tables (Markdown tables | Col 1 | Col 2 |)
- Real physical page numbers (<!-- page: X --> markers)
"""

import os
import re
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any

import pymupdf
try:
    import pymupdf4llm
except ImportError:
    pymupdf4llm = None

try:
    import ebooklib
    from ebooklib import epub
    from bs4 import BeautifulSoup
except ImportError:
    ebooklib = None
    epub = None
    BeautifulSoup = None

try:
    from markitdown import MarkItDown
    _markitdown = MarkItDown()
except Exception:
    _markitdown = None

from .logging_setup import logger


def convert_pdf_to_markdown(file_path_or_bytes: Any, filename: str = "document.pdf") -> Dict[str, Any]:
    """
    Chuyển đổi file PDF sang Markdown chất lượng cao bằng pymupdf4llm hoặc pymupdf native.
    Bảo tồn bảng biểu số liệu và đánh dấu số trang thực tế.
    """
    temp_file = None
    try:
        if isinstance(file_path_or_bytes, (bytes, bytearray)):
            temp_file = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
            temp_file.write(file_path_or_bytes)
            temp_file.flush()
            temp_file.close()
            target_path = temp_file.name
        else:
            target_path = str(file_path_or_bytes)

        doc = pymupdf.open(target_path)
        total_pages = len(doc)
        doc_metadata = doc.metadata or {}
        
        # 1. Trích xuất mục lục (Outlines / Table of Contents)
        toc_items = []
        try:
            raw_toc = doc.get_toc()  # [[lvl, title, page], ...]
            for item in raw_toc:
                if len(item) >= 3:
                    lvl, title, page = item[0], str(item[1]).strip(), int(item[2])
                    if title:
                        toc_items.append({"level": lvl, "title": title, "page": page})
        except Exception as e:
            logger.warning("Không thể đọc TOC của PDF %s: %s", filename, e)

        # 2. Sử dụng pymupdf4llm để xuất Markdown bảo tồn bảng biểu
        markdown_pages = []
        full_markdown = ""
        
        if pymupdf4llm:
            try:
                # page_chunks=True trả về list dict: [{"text": "...", "page": 1}, ...]
                chunks = pymupdf4llm.to_markdown(
                    target_path,
                    page_chunks=True,
                    ignore_images=True,
                    ignore_graphics=True
                )
                for c in chunks:
                    p_no = c.get("metadata", {}).get("page", len(markdown_pages) + 1)
                    p_text = c.get("text", "").strip()
                    markdown_pages.append({
                        "page": p_no,
                        "text": p_text
                    })
                full_markdown = "\n\n".join([f"<!-- page: {p['page']} -->\n{p['text']}" for p in markdown_pages])
            except Exception as e:
                logger.warning("pymupdf4llm thất bại, dùng fallback pymupdf native: %s", e)

        # 3. Fallback bằng pymupdf native nếu pymupdf4llm gặp lỗi
        if not markdown_pages:
            for p_idx in range(total_pages):
                page = doc[p_idx]
                p_text = page.get_text("text").strip()
                p_no = p_idx + 1
                markdown_pages.append({
                    "page": p_no,
                    "text": p_text
                })
            full_markdown = "\n\n".join([f"<!-- page: {p['page']} -->\n{p['text']}" for p in markdown_pages])

        # 4. Trích xuất tiêu đề gợi ý
        title_candidate = doc_metadata.get("title") or ""
        if not title_candidate or len(title_candidate.strip()) < 3:
            # Lấy dòng đầu tiên của trang 1 làm tên tài liệu
            if markdown_pages and markdown_pages[0]["text"]:
                lines = [line.strip().lstrip("#").strip() for line in markdown_pages[0]["text"].splitlines() if line.strip()]
                if lines:
                    title_candidate = lines[0][:150]
        if not title_candidate:
            title_candidate = Path(filename).stem

        return {
            "title": title_candidate.strip(),
            "author": doc_metadata.get("author") or "",
            "total_pages": total_pages,
            "toc": toc_items,
            "pages": markdown_pages,
            "markdown": full_markdown,
            "format": "pdf"
        }

    finally:
        if temp_file and os.path.exists(temp_file.name):
            try:
                os.remove(temp_file.name)
            except Exception:
                pass


def convert_epub_to_markdown(file_path_or_bytes: Any, filename: str = "document.epub") -> Dict[str, Any]:
    """
    Chuyển đổi file EPUB sang Markdown, phân tách theo từng chương.
    """
    temp_file = None
    try:
        if isinstance(file_path_or_bytes, (bytes, bytearray)):
            temp_file = tempfile.NamedTemporaryFile(suffix=".epub", delete=False)
            temp_file.write(file_path_or_bytes)
            temp_file.flush()
            temp_file.close()
            target_path = temp_file.name
        else:
            target_path = str(file_path_or_bytes)

        if not epub:
            raise ImportError("ebooklib chưa được cài đặt.")

        book = epub.read_epub(target_path)
        title = book.get_metadata('DC', 'title')
        title = title[0][0] if title else Path(filename).stem
        creator = book.get_metadata('DC', 'creator')
        author = creator[0][0] if creator else ""

        chapters = []
        toc_items = []
        chap_num = 1

        for item in book.get_items():
            if item.get_type() == ebooklib.ITEM_DOCUMENT:
                soup = BeautifulSoup(item.get_content(), 'html.parser')
                h1_or_h2 = soup.find(['h1', 'h2', 'h3'])
                chap_title = h1_or_h2.get_text().strip() if h1_or_h2 else f"Chương {chap_num}"
                
                # Chuyển HTML của chương sang văn bản
                text = soup.get_text(separator="\n\n").strip()
                if len(text) > 100:
                    chapters.append({
                        "chapter": chap_num,
                        "title": chap_title,
                        "text": f"## {chap_title}\n\n{text}"
                    })
                    toc_items.append({"level": 1, "title": chap_title, "page": chap_num})
                    chap_num += 1

        full_markdown = "\n\n".join([c["text"] for c in chapters])

        return {
            "title": title,
            "author": author,
            "total_pages": len(chapters),
            "toc": toc_items,
            "pages": [{"page": c["chapter"], "text": c["text"]} for c in chapters],
            "markdown": full_markdown,
            "format": "epub"
        }

    finally:
        if temp_file and os.path.exists(temp_file.name):
            try:
                os.remove(temp_file.name)
            except Exception:
                pass


def convert_docx_to_markdown(file_path_or_bytes: Any, filename: str = "document.docx") -> Dict[str, Any]:
    """
    Chuyển đổi file DOCX sang Markdown bằng markitdown.
    """
    temp_file = None
    try:
        if isinstance(file_path_or_bytes, (bytes, bytearray)):
            temp_file = tempfile.NamedTemporaryFile(suffix=".docx", delete=False)
            temp_file.write(file_path_or_bytes)
            temp_file.flush()
            temp_file.close()
            target_path = temp_file.name
        else:
            target_path = str(file_path_or_bytes)

        if not _markitdown:
            raise ImportError("markitdown chưa sẵn sàng.")

        result = _markitdown.convert(target_path)
        md_text = result.text_content if hasattr(result, "text_content") else str(result)
        
        return {
            "title": Path(filename).stem,
            "author": "",
            "total_pages": 1,
            "toc": [],
            "pages": [{"page": 1, "text": md_text}],
            "markdown": md_text,
            "format": "docx"
        }
    finally:
        if temp_file and os.path.exists(temp_file.name):
            try:
                os.remove(temp_file.name)
            except Exception:
                pass


def parse_document(file_content: bytes, filename: str) -> Dict[str, Any]:
    """
    Hàm phân phối bóc tách tổng hợp dựa trên phần mở rộng của file.
    """
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return convert_pdf_to_markdown(file_content, filename)
    elif ext == ".epub":
        return convert_epub_to_markdown(file_content, filename)
    elif ext in (".docx", ".doc"):
        return convert_docx_to_markdown(file_content, filename)
    elif ext in (".txt", ".md"):
        text = file_content.decode("utf-8", errors="ignore")
        return {
            "title": Path(filename).stem,
            "author": "",
            "total_pages": 1,
            "toc": [],
            "pages": [{"page": 1, "text": text}],
            "markdown": text,
            "format": ext.lstrip(".")
        }
    else:
        raise ValueError(f"Định dạng file {ext} chưa được hỗ trợ. Vui lòng tải file PDF, EPUB, DOCX hoặc TXT.")

