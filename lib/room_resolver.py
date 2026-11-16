#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
lib/room_resolver.py — Tra cứu tài liệu theo Vị trí lưu trữ & Phòng đọc Thư viện QNU.

Xử lý các dạng câu hỏi:
1. Hỏi phòng đó có những sách gì / tài liệu gì:
   - "những sách nào nằm ở phòng đọc mở 3?"
   - "phòng đọc mở 3 có những sách gì?"
   - "phòng giáo trình có tài liệu gì?"
2. Hỏi tài liệu theo loại tài liệu tại phòng đọc:
   - "những giáo trình nằm ở phòng đọc mở 3" -> Chỉ trả về duy nhất Giáo trình tại phòng đó.
   - "luận văn ở phòng đọc nghiên cứu"
3. Hỏi sách theo chủ đề, tác giả tại phòng đọc:
   - "sách về trí tuệ nhân tạo ở phòng đọc mở 3"
   - "sách của tác giả Tô Hoài ở phòng đọc mở 3"
4. Hỏi sách cụ thể nằm ở đâu / có ở phòng đó không:
   - "cuốn Giải tích 1 nằm ở đâu / ở phòng nào?"
   - "cuốn Giải tích 1 có ở phòng đọc mở 3 không?"
"""

import re
import logging
from typing import Dict, Any, List, Optional, Tuple
from .text_utils import normalize_text
from .doc_type_resolver import (
    detect_doc_type_from_query,
    clean_query_doc_type_terms,
    doc_matches_target_doc_type,
    infer_doc_type_from_doc,
)

logger = logging.getLogger("qnu.library.room")


def build_room_source_item(doc: dict) -> dict:
    meta = doc.get("doc", doc).get("metadata", doc.get("doc", doc))
    dt = infer_doc_type_from_doc(meta)
    return {
        "doc_id": str(meta.get("doc_id", "") or "").strip(),
        "title": str(meta.get("title", "") or "").strip(),
        "subtitle": str(meta.get("subtitle", "") or "").strip(),
        "author": str(meta.get("author", "") or "").strip(),
        "year": str(meta.get("year", "") or "").strip(),
        "publisher": str(meta.get("publisher", "") or "").strip(),
        "place": str(meta.get("place", "") or "").strip(),
        "location": str(meta.get("location", "") or "").strip(),
        "locations": meta.get("locations", []),
        "doc_type": dt,
        "format": str(meta.get("format", "Sách") or "Sách"),
        "ddc": str(meta.get("ddc", "") or "").strip(),
        "major": str(meta.get("major", "") or "").strip(),
    }

ROOM_DEFINITIONS = {
    "Phòng Đọc Mở 3": {
        "name": "Phòng Đọc Mở 3",
        "floor": "Tầng 3",
        "aliases": [
            "phong doc mo 3", "phong doc 3", "phong 3", "doc mo 3",
            "pdm 3", "pdm3", "phong doc mo tang 3", "phong doc tang 3",
        ],
        "aliases_raw": [
            "phòng đọc mở 3", "phòng đọc 3", "phòng 3", "đọc mở 3",
            "pđm 3", "pđm3", "phòng đọc mở tầng 3", "phòng đọc tầng 3",
        ],
        "desc": "Lưu trữ sách chuyên ngành, sách tham khảo các lĩnh vực Kinh tế, Kỹ thuật, Khoa học Tự nhiên & Xã hội, Tin học...",
    },
    "Phòng Đọc Mở 2": {
        "name": "Phòng Đọc Mở 2",
        "floor": "Tầng 2",
        "aliases": [
            "phong doc mo 2", "phong doc 2", "phong 2", "doc mo 2",
            "pdm 2", "pdm2", "phong doc mo tang 2", "phong doc tang 2",
        ],
        "aliases_raw": [
            "phòng đọc mở 2", "phòng đọc 2", "phòng 2", "đọc mở 2",
            "pđm 2", "pđm2", "phòng đọc mở tầng 2", "phòng đọc tầng 2",
        ],
        "desc": "Lưu trữ tài liệu ngoại văn, sách tra cứu, từ điển chuyên ngành...",
    },
    "Phòng Đọc Mở 1": {
        "name": "Phòng Đọc Mở 1",
        "floor": "Tầng 1",
        "aliases": [
            "phong doc mo 1", "phong doc 1", "phong 1", "doc mo 1",
            "pdm 1", "pdm1", "phong doc mo tang 1", "phong doc tang 1",
        ],
        "aliases_raw": [
            "phòng đọc mở 1", "phòng đọc 1", "phòng 1", "đọc mở 1",
            "pđm 1", "pđm1", "phòng đọc mở tầng 1", "phòng đọc tầng 1",
        ],
        "desc": "Lưu trữ báo, tạp chí, ấn phẩm định kỳ và sách tra cứu tổng hợp...",
    },
    "Phòng Giáo trình": {
        "name": "Phòng Giáo trình",
        "floor": "Tầng 2",
        "aliases": [
            "phong giao trinh", "kho giao trinh", "phong muon giao trinh",
            "muon giao trinh ve nha", "giao trinh ve nha",
        ],
        "aliases_raw": [
            "phòng giáo trình", "kho giáo trình", "phòng mượn giáo trình",
            "mượn giáo trình về nhà", "giáo trình về nhà",
        ],
        "desc": "Toàn bộ giáo trình chính thức các học phần phục vụ sinh viên mượn về nhà (tối đa 05 cuốn/kỳ)...",
    },
    "Phòng Mượn": {
        "name": "Phòng Mượn",
        "floor": "Tầng 1",
        "aliases": [
            "phong muon", "kho muon", "phong muon sach", "kho sach muon",
            "muon sach ve nha", "muon ve nha",
        ],
        "aliases_raw": [
            "phòng mượn", "kho mượn", "phòng mượn sách", "kho sách mượn",
            "mượn sách về nhà", "mượn về nhà",
        ],
        "desc": "Lưu trữ sách chuyên khảo, tài liệu tham khảo phục vụ mượn về nhà (thời hạn tối đa 90 ngày)...",
    },
    "Luận văn": {
        "name": "Luận văn",
        "floor": "Tầng 3",
        "aliases": [
            "phong luan van", "kho luan van", "luan van thac si", "khoa luan", "do an tot nghiep",
        ],
        "aliases_raw": [
            "phòng luận văn", "kho luận văn", "luận văn thạc sĩ", "khóa luận", "đồ án tốt nghiệp",
        ],
        "desc": "Lưu trữ các công trình luận văn thạc sĩ, khóa luận tốt nghiệp của sinh viên và học viên QNU...",
    },
    "Đọc nghiên cứu": {
        "name": "Đọc nghiên cứu",
        "floor": "Tầng 2",
        "aliases": [
            "phong doc nghien cuu", "phong nghien cuu", "kho nghien cuu",
        ],
        "aliases_raw": [
            "phòng đọc nghiên cứu", "phòng nghiên cứu", "kho nghiên cứu",
        ],
        "desc": "Phục vụ bạn đọc nghiên cứu chuyên sâu, tài liệu quý hiếm...",
    },
    "Ngoại văn": {
        "name": "Ngoại văn",
        "floor": "Tầng 2",
        "aliases": [
            "phong ngoai van", "kho ngoai van", "sach ngoai van", "sach tieng nuoc ngoai",
        ],
        "aliases_raw": [
            "phòng ngoại văn", "kho ngoại văn", "sách ngoại văn", "sách tiếng nước ngoài",
        ],
        "desc": "Lưu trữ sách, tài liệu bằng tiếng Anh, Pháp, Nga, Trung...",
    },
    "Hán ngữ": {
        "name": "Hán ngữ",
        "floor": "Tầng 2",
        "aliases": [
            "phong han ngu", "kho han ngu", "sach han ngu",
        ],
        "aliases_raw": [
            "phòng hán ngữ", "kho hán ngữ", "sách hán ngữ",
        ],
        "desc": "Lưu trữ sách và giáo trình tiếng Trung, Hán ngữ...",
    },
    "Sách pháp luật": {
        "name": "Sách pháp luật",
        "floor": "Tầng 3",
        "aliases": [
            "phong sach phap luat", "phong phap luat", "kho sach phap luat", "sach phap luat",
        ],
        "aliases_raw": [
            "phòng sách pháp luật", "phòng pháp luật", "kho sách pháp luật", "sách pháp luật",
        ],
        "desc": "Lưu trữ văn bản quy phạm pháp luật, giáo trình và tài liệu nghiên cứu ngành Luật...",
    },
    "Luận án": {
        "name": "Luận án",
        "floor": "Tầng 3",
        "aliases": [
            "phong luan an", "kho luan an", "luan an tien si",
        ],
        "aliases_raw": [
            "phòng luận án", "kho luận án", "luận án tiến sĩ",
        ],
        "desc": "Lưu trữ các luận án tiến sĩ bảo vệ tại Trường Đại học Quy Nhơn...",
    },
    "Báo - Tạp chí": {
        "name": "Báo - Tạp chí",
        "floor": "Tầng 1",
        "aliases": [
            "phong bao", "phong tap chi", "phong bao tap chi", "kho bao tap chi",
        ],
        "aliases_raw": [
            "phòng báo", "phòng tạp chí", "phòng báo tạp chí", "kho báo tạp chí",
        ],
        "desc": "Lưu trữ các số báo, tạp chí khoa học trong nước và quốc tế...",
    },
}


def detect_room_from_query(query: str) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """
    Phát hiện phòng đọc / kho tài liệu được người dùng chỉ định trong câu hỏi.
    Trả về (room_standard_name, room_info_dict) hoặc (None, None).
    """
    if not query:
        return None, None

    q_norm = normalize_text(query).lower()

    # Kiểm tra theo thứ tự ưu tiên các phòng cụ thể hơn trước (Đọc mở 3, 2, 1 trước; phòng mượn, phòng giáo trình...)
    for room_name, info in ROOM_DEFINITIONS.items():
        for alias in info["aliases"]:
            # Khớp nguyên cụm từ alias
            if re.search(r"\b" + re.escape(alias) + r"\b", q_norm):
                return room_name, info

    return None, None


def doc_matches_room(doc: dict, target_room: str) -> bool:
    """
    Kiểm tra một tài liệu có bản lưu tại phòng đọc / kho được yêu cầu hay không.
    """
    if not target_room:
        return True

    meta = doc.get("doc", doc)
    target_norm = normalize_text(target_room).lower()

    # Kiểm tra trong trường locations (dạng list các dict)
    locations = meta.get("locations") or []
    if isinstance(locations, list):
        for loc in locations:
            if isinstance(loc, dict):
                r_name = normalize_text(loc.get("room", "")).lower()
                if target_norm in r_name or r_name in target_norm:
                    return True

    # Kiểm tra chuỗi location tổng hợp
    loc_str = normalize_text(str(meta.get("location") or "")).lower()
    return target_norm in loc_str


def is_room_inventory_query(query: str) -> bool:
    """
    Kiểm tra xem truy vấn có phải là dạng câu hỏi tra cứu sách/tài liệu theo phòng đọc hay không.
    Ví dụ:
      - 'những sách nào nằm ở phòng đọc mở 3?'
      - 'phòng đọc mở 3 có những sách gì?'
      - 'những giáo trình nằm ở phòng đọc mở 3'
      - 'sách về trí tuệ nhân tạo ở phòng đọc mở 3'
      - 'sách của Tô Hoài ở phòng đọc mở 3'
    """
    room_name, _ = detect_room_from_query(query)
    if not room_name:
        return False

    q_norm = normalize_text(query).lower()

    # Nếu hỏi về QUY ĐỊNH (mượn bao nhiêu cuốn, có được mang về không, thời hạn mượn...) -> Để Policy Engine xử lý
    is_rule_inquiry = bool(re.search(
        r"\b(?:quy\s+dinh|noi\s+quy|may\s+cuon|bao\s+nhieu\s+cuon|thoi\s+han|bao\s+lau|mang\s+ve\s+duoc\s+khong|duoc\s+mang\s+ve\s+khong)\b",
        q_norm
    ))
    if is_rule_inquiry:
        return False

    # Các từ khóa chỉ ý định tìm sách tại phòng đó
    has_book_inquiry = bool(re.search(
        r"\b(?:sach|tai\s+lieu|giao\s+trinh|luan\s+van|cuon|nhung|cac|danh\s+sach|tim|co\s+nhung|co\s+sach|co\s+tai\s+lieu|nam\s+o|o\s+phong|o\s+kho|tai\s+phong)\b",
        q_norm
    ))
    return has_book_inquiry


def clean_room_and_inquiry_terms(query: str, room_info: dict) -> str:
    """
    Bóc tách tên phòng đọc và các từ hỏi định vị để lấy lại từ khóa chủ đề / tên sách / tác giả còn lại.
    """
    q = query
    # Bóc bỏ các alias của phòng
    all_aliases = (room_info.get("aliases_raw") or []) + (room_info.get("aliases") or [])
    for alias in sorted(all_aliases, key=len, reverse=True):
        q = re.sub(r"\b(?:nằm\s+ở|ở\s+tại|trong|tại|ở)\s+" + re.escape(alias) + r"\b", " ", q, flags=re.IGNORECASE)
        q = re.sub(r"\b" + re.escape(alias) + r"\b", " ", q, flags=re.IGNORECASE)

    # Bóc bỏ các cụm định vị và nghi vấn từ
    q = re.sub(
        r"\b(?:những|các|danh\s+sách|có\s+những|có|tìm)\s+(?:sách|tài\s+liệu|giáo\s+trình|luận\s+văn)?\s*(?:nào)?\s*(?:nằm\s+ở|ở\s+tại|tại|ở)?\b",
        " ", q, flags=re.IGNORECASE
    )
    q = re.sub(r"\b(?:nằm\s+ở|ở\s+tại|ở|tại)\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\b(?:có\s+những\s+sách\s+gì|có\s+sách\s+gì|có\s+tài\s+liệu\s+gì|có\s+gì|những\s+gì|gì)\b", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\b(?:về\s+chủ\s+đề|thuộc\s+chủ\s+đề|chủ\s+đề|về|nói\s+về|liên\s+quan\s+đến)\s*", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"[?.,!]+", " ", q)
    return re.sub(r"\s+", " ", q).strip()


def resolve_room_query(
    query: str,
    all_documents: List[dict],
    retriever_instance=None
) -> Optional[Dict[str, Any]]:
    """
    Xử lý toàn diện câu hỏi tra cứu theo Phòng đọc / Kho lưu trữ.
    Đảm bảo:
    - Nếu hỏi Loại tài liệu (ví dụ: 'những giáo trình nằm ở phòng đọc mở 3'):
      CHỈ TRẢ VỀ DUY NHẤT LOẠI TÀI LIỆU ĐÓ (không bị lẫn Sách hay Luận văn).
    - Nếu hỏi chung ('những sách nào nằm ở phòng đọc mở 3?'):
      Trả về danh sách tài liệu trong phòng kèm thống kê cơ cấu loại sách rõ ràng.
    - Nếu hỏi kết hợp Chủ đề / Tác giả:
      Tìm đúng tài liệu khớp chủ đề / tác giả VÀ lưu tại phòng đó.
    """
    target_room, room_info = detect_room_from_query(query)
    if not target_room or not room_info:
        return None

    if not is_room_inventory_query(query):
        return None

    # Phát hiện loại tài liệu yêu cầu (nếu có)
    target_doc_type = detect_doc_type_from_query(query)

    # Lọc toàn bộ tài liệu nằm ở phòng này
    room_docs = [d for d in all_documents if doc_matches_room(d, target_room)]
    if not room_docs:
        ans = f"Hiện tại Thư viện QNU chưa ghi nhận tài liệu nào được phân bổ tại **{target_room}**."
        return {
            "answer": ans,
            "sources": [],
            "total_sources": 0,
            "total_found": 0,
            "follow_up_suggestions": [
                {"label": "Phòng Đọc Mở 3", "query": "những sách nào nằm ở phòng đọc mở 3?"},
                {"label": "Phòng Giáo trình", "query": "phòng giáo trình có những tài liệu gì?"},
                {"label": "Phòng Mượn", "query": "phòng mượn có những sách gì?"},
            ]
        }

    # Bóc tách từ khóa chủ đề / tác giả còn lại (nếu có)
    clean_kw = clean_room_and_inquiry_terms(query, room_info)
    if target_doc_type:
        clean_kw = clean_query_doc_type_terms(clean_kw, target_doc_type).strip()

    # Làm sạch các từ thừa như 'sách', 'tài liệu'
    clean_kw = re.sub(r"^(?:sách|tai\s+lieu|giao\s+trinh|luan\s+van)\s+", "", clean_kw, flags=re.IGNORECASE).strip()
    clean_kw = re.sub(r"\s+(?:ở|tại|phòng|kho).*$", "", clean_kw, flags=re.IGNORECASE).strip()

    filtered_docs = room_docs

    # ÁP DỤNG BỘ LỌC CỨNG THEO LOẠI TÀI LIỆU (STRICT FILTERING)
    if target_doc_type:
        filtered_docs = [
            d for d in filtered_docs
            if doc_matches_target_doc_type(d, target_doc_type)
        ]

    # Nếu có từ khóa chủ đề hoặc tác giả còn lại
    matched_topic_or_author = False
    topic_display = ""
    if clean_kw and len(clean_kw) >= 2:
        norm_kw = normalize_text(clean_kw).lower()
        # 1. Thử lọc theo tác giả trước
        author_matches = [
            d for d in filtered_docs
            if norm_kw in normalize_text(str(d.get("author", ""))).lower()
        ]
        if author_matches:
            filtered_docs = author_matches
            matched_topic_or_author = True
            topic_display = f"của tác giả **{clean_kw}**"
        else:
            # 2. Thử lọc theo tên sách hoặc chủ đề trong phòng
            kw_matches = [
                d for d in filtered_docs
                if norm_kw in normalize_text(str(d.get("title", ""))).lower()
                or norm_kw in normalize_text(str(d.get("subject", ""))).lower()
                or norm_kw in normalize_text(str(d.get("flat_text", ""))).lower()
            ]
            if kw_matches:
                filtered_docs = kw_matches
                matched_topic_or_author = True
                topic_display = f"về chủ đề **{clean_kw}**"
            elif retriever_instance and hasattr(retriever_instance, "search_by_query"):
                # Dùng BM25 tìm trong phòng
                bm_hits = retriever_instance.search_by_query(clean_kw, top_k=500)
                bm_in_room = []
                for hit in bm_hits:
                    d_hit = hit.get("doc", hit)
                    if doc_matches_room(d_hit, target_room):
                        if not target_doc_type or doc_matches_target_doc_type(d_hit, target_doc_type):
                            bm_in_room.append(d_hit)
                if bm_in_room:
                    filtered_docs = bm_in_room
                    matched_topic_or_author = True
                    topic_display = f"về **{clean_kw}**"

    total_count = len(filtered_docs)
    floor_str = f" ({room_info.get('floor')})" if room_info.get("floor") else ""

    # TH1: Có chỉ định loại tài liệu nhưng không có tài liệu nào thỏa mãn
    if total_count == 0:
        if target_doc_type:
            ans = (
                f"Hiện tại Thư viện QNU chưa tìm thấy tài liệu loại **{target_doc_type}** "
                f"{f'({topic_display}) ' if topic_display else ''}tại **{target_room}**{floor_str}. 🤔\n\n"
                f"Bạn có thể thử tra cứu tại các phòng chức năng khác hoặc xem toàn bộ tài liệu hiện có tại {target_room} nhé!"
            )
        else:
            ans = (
                f"Hiện tại Thư viện QNU chưa tìm thấy tài liệu nào {topic_display} tại **{target_room}**{floor_str}. 🤔\n\n"
                f"Bạn có thể thử tra cứu với từ khóa khác hoặc đến quầy thủ thư để được hướng dẫn trực tiếp."
            )
        return {
            "answer": ans,
            "sources": [],
            "total_sources": 0,
            "total_found": 0,
            "follow_up_suggestions": [
                {"label": f"Xem tất cả sách tại {target_room}", "query": f"những sách nào nằm ở {target_room}?"},
                {"label": "Phòng Giáo trình", "query": "phòng giáo trình có những tài liệu gì?"},
                {"label": "Quy định mượn trả sách", "query": "quy định mượn trả tài liệu in"},
            ]
        }

    # TH2: Có kết quả -> Xây dựng câu trả lời tự nhiên, rõ ràng
    # Sắp xếp tài liệu: năm mới nhất lên trước
    def _doc_sort_key(d):
        y = str(d.get("year", "")).strip()
        return int(y) if y.isdigit() else 0
    filtered_docs.sort(key=_doc_sort_key, reverse=True)

    # Thống kê cơ cấu nếu là câu hỏi toàn bộ phòng
    breakdown_text = ""
    if not target_doc_type and not matched_topic_or_author:
        type_counts = {}
        for d in filtered_docs:
            dt = infer_doc_type_from_doc(d)
            type_counts[dt] = type_counts.get(dt, 0) + 1
        sorted_types = sorted(type_counts.items(), key=lambda x: x[1], reverse=True)
        type_strs = [f"**{c:,} {t}**" for t, c in sorted_types[:4]]
        if type_strs:
            breakdown_text = f" (gồm {', '.join(type_strs)})"

    if target_doc_type:
        dt_label = target_doc_type.lower()
        if matched_topic_or_author:
            ans = (
                f"Thư viện QNU hiện có **{total_count:,} {dt_label}** {topic_display} "
                f"được lưu trữ tại **{target_room}**{floor_str}. Dưới đây là danh sách chi tiết:"
            )
        else:
            ans = (
                f"Dạ, Thư viện QNU hiện có **{total_count:,} {dt_label}** "
                f"đang được lưu trữ tại **{target_room}**{floor_str}. Bạn xem danh sách chi tiết bên dưới nhé:"
            )
    else:
        if matched_topic_or_author:
            ans = (
                f"Thư viện QNU tìm thấy **{total_count:,} tài liệu** {topic_display} "
                f"đang có bản lưu tại **{target_room}**{floor_str}. Mời bạn tham khảo danh sách bên dưới:"
            )
        else:
            ans = (
                f"**{target_room}**{floor_str} của Thư viện QNU hiện đang lưu trữ **{total_count:,} tài liệu**{breakdown_text}.\n\n"
                f"📌 *{room_info.get('desc')}*\n\n"
                f"Dưới đây là các tài liệu nổi bật hiện có trong phòng để bạn tra cứu:"
            )

    # Chuyển đổi thành sources (giới hạn tối đa 50 tài liệu hiển thị dạng card)
    sources = [build_room_source_item(d) for d in filtered_docs[:min(len(filtered_docs), 50)]]

    # Đề xuất câu hỏi tiếp theo thông minh
    follow_ups = []
    if target_room == "Phòng Đọc Mở 3":
        if not target_doc_type:
            follow_ups.append({"label": "Giáo trình ở phòng đọc mở 3", "query": "những giáo trình nằm ở phòng đọc mở 3"})
            follow_ups.append({"label": "Sách CNTT ở phòng đọc mở 3", "query": "sách công nghệ thông tin ở phòng đọc mở 3"})
        follow_ups.append({"label": "Quy định đọc tại chỗ", "query": "quy định mượn đọc tại phòng đọc mở"})
    elif target_room == "Phòng Giáo trình":
        follow_ups.append({"label": "Quy định mượn giáo trình về nhà", "query": "sinh viên được mượn giáo trình bao lâu?"})
        follow_ups.append({"label": "Giáo trình ngành CNTT", "query": "giáo trình ngành công nghệ thông tin"})
    else:
        follow_ups.append({"label": f"Xem giáo trình tại {target_room}", "query": f"giáo trình ở {target_room}"})
        follow_ups.append({"label": "Giờ mở cửa thư viện", "query": "thư viện mở cửa vào những khung giờ nào?"})

    return {
        "answer": ans,
        "sources": sources,
        "total_sources": len(sources),
        "total_found": total_count,
        "follow_up_suggestions": follow_ups[:3],
    }