"""
lib/price_resolver.py — Bộ phân giải truy vấn tìm kiếm sách theo giá tiền (Price Search & Filter Engine).
Hỗ trợ đầy đủ các trường hợp thực tế trong CSDL 37.559 tài liệu Thư viện QNU:
  1. Giá chính xác: 'sách giá 25.000đ', 'sách giá 25k', 'sách giá 50 nghìn', 'sách giá 1 triệu'
  2. Giá dưới / tối đa: 'sách giá dưới 50k', 'sách không quá 30.000đ', 'sách từ 100k trở xuống'
  3. Giá trên / tối thiểu: 'sách giá trên 100k', 'sách từ 500k trở lên', 'sách đắt hơn 200k'
  4. Khoảng giá: 'sách giá từ 20k đến 50k', 'sách giá 50.000 - 100.000đ'
  5. Đắt nhất / Rẻ nhất: 'sách đắt nhất thư viện', 'sách giá cao nhất', 'sách giá rẻ nhất'
  6. Sách tặng / Không giá: 'sách tặng', 'sách miễn phí', 'sách không có giá'
  7. Ngoại tệ USD: 'sách giá USD', 'sách giá trên 50 USD', 'sách giá 20 USD'
  8. Kết hợp chủ đề / loại tài liệu: 'giáo trình giá 25.000đ', 'sách toán giá dưới 50k'
"""

import re
from typing import Optional, Dict, Any, List, Tuple

from .text_utils import normalize_text
from .doc_type_resolver import detect_doc_type_from_query, doc_matches_target_doc_type
from .major_resolver import resolve_canonical_major_from_query, get_canonical_major_aliases, doc_matches_canonical_major


# ── Policy / non-catalog price guards (không cướp câu hỏi nội quy phạt/lệ phí) ──
_POLICY_PRICE_GUARD = re.compile(
    r"\b(?:phat|qua\s+han|lam\s+the|cap\s+the|mat\s+the|boi\s+thuong|den\s+sach|mat\s+sach|"
    r"le\s+phi|phi\s+muon|phi\s+gia\s+han|noi\s+quy|quy\s+dinh|quy\s+che|tien\s+phat)\b",
    flags=re.IGNORECASE,
)


def parse_doc_price(raw_price: Any) -> Dict[str, Any]:
    """
    Phân tích chuỗi giá tiền từ trường `price` của tài liệu thành cấu trúc chuẩn:
    {
        "kind": "vnd" | "usd" | "gift" | "no_price" | "empty",
        "amount": float | None,   # VND (đồng) hoặc USD ($)
        "raw": str
    }
    """
    raw = str(raw_price or "").strip()
    if not raw or raw.lower() in ("nan", "none", "n/a", "unknown", "-"):
        return {"kind": "empty", "amount": None, "raw": ""}

    norm = normalize_text(raw).lower()

    # Sách tặng
    if any(k in norm for k in ("tang", "bieu", "mien phi", "free")):
        return {"kind": "gift", "amount": 0.0, "raw": raw}

    # Không giá / Không tiền
    if any(k in norm for k in ("khong gia", "khong tien", "k gia", "chua co gia")):
        return {"kind": "no_price", "amount": None, "raw": raw}

    # Ngoại tệ USD: 'USD 88,95', '21.21 USD', '$15.50'
    if "usd" in norm or "$" in raw:
        m_usd = re.search(r"(\d+(?:[.,]\d{1,2})?)", raw)
        if m_usd:
            val_str = m_usd.group(1).replace(",", ".")
            try:
                return {"kind": "usd", "amount": float(val_str), "raw": raw}
            except ValueError:
                pass
        return {"kind": "usd", "amount": None, "raw": raw}

    # Tiền VNĐ: '25.000đ', '200.000đ/bộ', '6.161.000đ/Bộ', '36.000/bộ', '15đ', '25000'
    m_vnd = re.search(r"(\d{1,3}(?:[.,]\d{3})+|\d+)", raw)
    if m_vnd:
        digits = re.sub(r"[.,]", "", m_vnd.group(1))
        try:
            amt = float(int(digits))
            if amt > 0:
                return {"kind": "vnd", "amount": amt, "raw": raw}
        except ValueError:
            pass

    return {"kind": "empty", "amount": None, "raw": raw}


def _parse_money_token(num_str: str, unit_str: str = "") -> Optional[float]:
    """Chuyển chuỗi số + đơn vị người dùng nhập ('25.000', 'đ' | '25', 'k' | '1,5', 'triệu') thành số tiền."""
    if not num_str:
        return None
    u = normalize_text(unit_str or "").lower().strip()
    s = num_str.strip()

    # Đơn vị triệu / tr
    if u in ("trieu", "tr", "trieu dong"):
        try:
            return float(s.replace(",", ".")) * 1_000_000.0
        except ValueError:
            return None

    # Đơn vị nghìn / ngàn / k
    if u in ("k", "nghin", "ngan", "nghin dong", "ngan dong"):
        try:
            return float(s.replace(",", ".")) * 1_000.0
        except ValueError:
            return None

    # Đơn vị USD / đô
    if u in ("usd", "do", "do la", "$"):
        try:
            return float(s.replace(",", "."))
        except ValueError:
            return None

    # Số dạng phân cách hàng nghìn '25.000' hoặc '1.500.000' hoặc '25,000'
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s):
        return float(int(re.sub(r"[.,]", "", s)))

    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


_NUM_UNIT_RE = (
    r"(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d{1,2})?)\s*"
    r"(triệu\s*đồng|trieu\s*dong|triệu|trieu|tr|nghìn\s*đồng|nghin\s*dong|ngàn\s*đồng|ngan\s*dong|"
    r"nghìn|nghin|ngàn|ngan|k|vnđ|vnd|đồng|dong|đ|d|usd|đô\s*la|do\s*la|đô|\$)?"
)


def parse_price_query(query: str) -> Optional[Dict[str, Any]]:
    """
    Phát hiện và phân tích ý định tìm kiếm sách theo giá tiền.
    Trả về dict mô tả bộ lọc giá hoặc None nếu câu hỏi KHÔNG phải tìm sách theo giá.
    """
    if not query or len(query.strip()) > 350:
        return None

    q_raw = query.strip()
    q_norm = normalize_text(q_raw).lower()

    # Chặn câu hỏi nội quy / phạt tiền / làm thẻ
    if _POLICY_PRICE_GUARD.search(q_norm):
        return None

    # Chặn câu hỏi thuộc tính giá của 1 cuốn sách cụ thể ("cuốn X giá bao nhiêu?")
    if re.search(r"\b(?:gia\s+(?:bao\s+nhieu|may\s+tien)|bao\s+nhieu\s+tien)\b", q_norm):
        return None

    # 1. Trường hợp Sách tặng / Miễn phí / Không giá
    if re.search(r"\b(?:sach\s+tang|tai\s+lieu\s+tang|duoc\s+tang|mien\s+phi|khong\s+(?:co\s+)?gia|khong\s+tien|gia\s+0)\b", q_norm):
        if re.search(r"\b(?:khong\s+(?:co\s+)?gia|khong\s+tien)\b", q_norm):
            return {"mode": "no_price", "currency": "vnd", "min": None, "max": None, "exact": None}
        return {"mode": "gift", "currency": "vnd", "min": None, "max": None, "exact": None}

    # 2. Trường hợp Đắt nhất / Giá cao nhất / Rẻ nhất / Giá thấp nhất
    if re.search(r"\b(?:dat\s+nhat|mac\s+nhat|gia\s+(?:tien\s+|bia\s+)?cao\s+nhat|gia\s+lon\s+nhat)\b", q_norm):
        return {"mode": "most_expensive", "currency": "vnd", "min": None, "max": None, "exact": None}
    if re.search(r"\b(?:re\s+nhat|gia\s+(?:tien\s+|bia\s+)?thap\s+nhat|gia\s+re\s+nhat|gia\s+nho\s+nhat)\b", q_norm):
        return {"mode": "cheapest", "currency": "vnd", "min": None, "max": None, "exact": None}

    # Kiểm tra tín hiệu liên quan đến giá tiền hoặc đơn vị tiền tệ
    has_price_keyword = bool(re.search(
        r"\b(?:gia\s+tien|gia\s+bia|co\s+gia|tam\s+gia|khoang\s+gia|muc\s+gia|gia\s+(?:tu|duoi|tren|khoang|bang|la|re|dat|khong\s+qua|toi\s+da|it\s+nhat|toi\s+thieu)?\s*\d|gia\s+(?:usd|do\s+la|ngoai\s+te)|tinh\s+bang\s+usd|bang\s+usd)\b",
        q_norm,
    ))
    has_currency_unit = bool(re.search(
        r"(?:\d\s*(?:đ|vnđ|vnd|đồng|dong|k|nghìn|nghin|ngàn|ngan|triệu|trieu|tr|usd|\$)\b|\$\s*\d|usd\s*\d)",
        q_raw,
        flags=re.IGNORECASE,
    ))

    if not (has_price_keyword or has_currency_unit):
        return None

    is_usd = bool(re.search(r"\b(?:usd|do\s+la)\b|\$", q_raw, flags=re.IGNORECASE))
    currency = "usd" if is_usd else "vnd"

    # 3. Khoảng giá: "từ 20k đến 50k", "khoảng 25.000đ - 100.000đ", "giữa 30k và 60k"
    m_range = re.search(
        r"(?:từ|tu|khoảng|khoang|tầm|tam|giữa|giua|giá|gia)?\s*"
        + _NUM_UNIT_RE
        + r"\s*(?:đến|den|tới|toi|-|–|~|và|va)\s*"
        + _NUM_UNIT_RE,
        q_raw,
        flags=re.IGNORECASE,
    )
    if m_range:
        n1, u1, n2, u2 = m_range.group(1), m_range.group(2) or "", m_range.group(3), m_range.group(4) or ""
        # Nếu số đầu không ghi đơn vị nhưng số sau có đơn vị (vd "từ 20 đến 50k") -> kế thừa đơn vị
        if not u1 and u2:
            u1 = u2
        v1 = _parse_money_token(n1, u1)
        v2 = _parse_money_token(n2, u2)
        if v1 is not None and v2 is not None:
            lo, hi = (v1, v2) if v1 <= v2 else (v2, v1)
            return {"mode": "range", "currency": currency, "min": lo, "max": hi, "exact": None}

    # 4. Giá dưới / tối đa: "dưới 50k", "không quá 30.000đ", "rẻ hơn 20k", "tối đa 40k", "từ 50k trở xuống", "< 50k"
    m_max = re.search(
        r"(?:dưới|duoi|nhỏ\s+hơn|nho\s+hon|ít\s+hơn|it\s+hon|rẻ\s+hơn|re\s+hon|thấp\s+hơn|thap\s+hon|"
        r"không\s+quá|khong\s+qua|tối\s+đa|toi\s+da|<=|<)\s*" + _NUM_UNIT_RE,
        q_raw,
        flags=re.IGNORECASE,
    )
    if not m_max:
        m_max = re.search(_NUM_UNIT_RE + r"\s*(?:trở\s+xuống|tro\s+xuong)", q_raw, flags=re.IGNORECASE)
    if m_max:
        val = _parse_money_token(m_max.group(1), m_max.group(2) or "")
        if val is not None:
            return {"mode": "max", "currency": currency, "min": None, "max": val, "exact": None}

    # 5. Giá trên / tối thiểu: "trên 100k", "lớn hơn 200k", "đắt hơn 50k", "từ 100k trở lên", ">= 100k"
    m_min = re.search(
        r"(?:trên|tren|lớn\s+hơn|lon\s+hon|cao\s+hơn|cao\s+hon|đắt\s+hơn|dat\s+hon|mắc\s+hơn|mac\s+hon|"
        r"tối\s+thiểu|toi\s+thieu|ít\s+nhất|it\s+nhat|>=|>)\s*" + _NUM_UNIT_RE,
        q_raw,
        flags=re.IGNORECASE,
    )
    if not m_min:
        m_min = re.search(r"(?:từ|tu)?\s*" + _NUM_UNIT_RE + r"\s*(?:trở\s+lên|tro\s+len)", q_raw, flags=re.IGNORECASE)
    if m_min:
        val = _parse_money_token(m_min.group(1), m_min.group(2) or "")
        if val is not None:
            return {"mode": "min", "currency": currency, "min": val, "max": None, "exact": None}

    # 6. Giá chính xác: "giá tiền 25.000đ", "có giá 25k", "giá 50 nghìn", "giá USD 20", "25.000đ"
    m_exact = re.search(
        r"(?:giá\s+tiền|gia\s+tien|giá\s+bìa|gia\s+bia|có\s+giá|co\s+gia|giá|gia|usd|\$)\s*(?:là|la|bằng|bang|=|:)?\s*" + _NUM_UNIT_RE,
        q_raw,
        flags=re.IGNORECASE,
    )
    if not m_exact and has_currency_unit:
        m_exact = re.search(_NUM_UNIT_RE, q_raw, flags=re.IGNORECASE)

    if m_exact:
        val = _parse_money_token(m_exact.group(1), m_exact.group(2) or "")
        if val is not None:
            return {"mode": "exact", "currency": currency, "min": None, "max": None, "exact": val}

    # 7. Chỉ hỏi theo ngoại tệ USD chung chung ("sách có giá tính bằng USD", "sách giá đô la")
    if is_usd:
        return {"mode": "usd_all", "currency": "usd", "min": None, "max": None, "exact": None}

    return None


def _extract_topic_without_price(query: str) -> str:
    """Loại bỏ các cụm từ giá tiền, tiền tệ và khung câu hỏi để lấy chủ đề/từ khóa đi kèm (nếu có)."""
    q = query.strip()
    # Bỏ các cụm khoảng giá & giá tiền
    q = re.sub(
        r"(?:có\s+)?(?:giá\s+tiền|gia\s+tien|giá\s+bìa|gia\s+bia|tầm\s+giá|khoảng\s+giá|mức\s+giá|giá|gia)\s*"
        r"(?:là|la|bằng|bang|từ|tu|dưới|duoi|trên|tren|khoảng|khoang|tầm|tam|không\s+quá|tối\s+đa|ít\s+nhất|cao\s+nhất|thấp\s+nhất|rẻ\s+nhất|đắt\s+nhất|tính\s+bằng)?\s*"
        r"(?:[\d.,]+\s*(?:triệu|tr|nghìn|ngàn|k|vnđ|vnd|đồng|đ|d|usd|đô\s*la|\$)?\s*(?:đến|tới|-|–|~|trở\s+lên|trở\s+xuống)?\s*)*",
        " ",
        q,
        flags=re.IGNORECASE,
    )
    q = re.sub(
        r"\b(?:đắt\s+nhất|mắc\s+nhất|rẻ\s+nhất|sách\s+tặng|được\s+tặng|miễn\s+phí|không\s+giá|không\s+tiền|usd|đô\s+la)\b",
        " ",
        q,
        flags=re.IGNORECASE,
    )
    q = re.sub(r"\d{1,3}(?:[.,]\d{3})+\s*(?:đ|vnđ|vnd|đồng)?", " ", q, flags=re.IGNORECASE)
    q = re.sub(r"\d+\s*(?:k|nghìn|ngàn|triệu|tr|đ|vnđ|vnd|usd|\$)\b", " ", q, flags=re.IGNORECASE)

    # Bỏ khung câu hỏi chung
    q_norm = normalize_text(q).lower()
    q_norm = re.sub(
        r"\b(?:cho|toi|minh|em|xin|hoi|tim|tra|cuu|liet|ke|danh|sach|nhung|cac|cuon|quyen|tai|lieu|giao|trinh|luan|van|nao|co|ve|cua|trong|thu|vien|qnu|truong|khong|ko|a|nhi|vay|nhe|nha|top|may|vai|mot|so|la|gi|duoc|tinh|bang|tien|duoi|tren|tu|den|toi|tro|len|xuong|re|dat|hon|nho|lon|cao|thap|nhat|khong|qua|toi|da|it)\b",
        " ",
        q_norm,
    )
    q_norm = re.sub(r"\s+", " ", q_norm).strip()
    return q_norm if len(q_norm) >= 2 else ""


def _format_vnd(amount: float) -> str:
    return f"{int(round(amount)):,}đ".replace(",", ".")


def _format_usd(amount: float) -> str:
    if amount == int(amount):
        return f"{int(amount)} USD"
    return f"{amount:.2f} USD"


def handle_price_inquiry(query: str, documents: List[dict], retriever=None, build_source_item_fn=None) -> Optional[Dict[str, Any]]:
    """
    Xử lý trọn gói truy vấn tìm sách theo giá tiền (có hỗ trợ kết hợp chủ đề, loại tài liệu, ngành).
    """
    spec = parse_price_query(query)
    if not spec or not documents:
        return None

    mode = spec["mode"]
    currency = spec["currency"]
    doc_type = detect_doc_type_from_query(query)
    maj_match = resolve_canonical_major_from_query(query)
    canonical_major = maj_match[0] if maj_match else None
    canonical_major_aliases = get_canonical_major_aliases(canonical_major) if canonical_major else set()

    extra_topic = _extract_topic_without_price(query)
    if canonical_major and extra_topic:
        if normalize_text(canonical_major) in extra_topic or extra_topic in normalize_text(canonical_major):
            extra_topic = ""

    # 1. Xác định tập ứng viên ban đầu (nếu có chủ đề phụ -> ưu tiên BM25 trước, không thì quét toàn bộ kho)
    if extra_topic and retriever is not None:
        bm25_hits = retriever.search_by_query(extra_topic, top_k=min(len(documents), 1500))
        candidate_docs = [h["doc"] for h in bm25_hits if h.get("score", 0) >= 2.0]
    else:
        candidate_docs = documents

    # 2. Lọc theo loại tài liệu và chuyên ngành (nếu người dùng có chỉ định)
    if doc_type:
        candidate_docs = [d for d in candidate_docs if doc_matches_target_doc_type(d, doc_type)]
    if canonical_major_aliases:
        maj_filtered = [
            d for d in candidate_docs
            if doc_matches_canonical_major(str(d.get("major", "")), canonical_major_aliases)
        ]
        if maj_filtered:
            candidate_docs = maj_filtered
        elif retriever is not None and canonical_major:
            bm25_maj = retriever.search_by_query(normalize_text(canonical_major), top_k=min(len(documents), 1500))
            candidate_docs = [h["doc"] for h in bm25_maj if h.get("score", 0) >= 2.0]
            if doc_type:
                candidate_docs = [d for d in candidate_docs if doc_matches_target_doc_type(d, doc_type)]

    # 3. Áp dụng điều kiện lọc giá
    def _filter_by_price(docs_list: List[dict]) -> List[Tuple[float, dict]]:
        out: List[Tuple[float, dict]] = []
        for d in docs_list:
            p = parse_doc_price(d.get("price", ""))
            kind = p["kind"]
            amt = p["amount"]

            if mode == "gift":
                if kind == "gift":
                    out.append((0.0, d))
            elif mode == "no_price":
                if kind == "no_price":
                    out.append((0.0, d))
            elif mode == "usd_all":
                if kind == "usd":
                    out.append((amt or 0.0, d))
            elif mode in ("most_expensive", "cheapest"):
                if kind == currency and amt is not None and amt > 0:
                    out.append((amt, d))
            elif mode == "exact":
                if kind == currency and amt is not None:
                    target = spec["exact"]
                    if abs(amt - target) < 0.01:
                        out.append((amt, d))
            elif mode == "max":
                if kind == currency and amt is not None and 0 < amt <= spec["max"]:
                    out.append((amt, d))
            elif mode == "min":
                if kind == currency and amt is not None and amt >= spec["min"]:
                    out.append((amt, d))
            elif mode == "range":
                if kind == currency and amt is not None and spec["min"] <= amt <= spec["max"]:
                    out.append((amt, d))
        return out

    matched = _filter_by_price(candidate_docs)
    if not matched and canonical_major and retriever is not None:
        bm25_maj = retriever.search_by_query(normalize_text(canonical_major), top_k=min(len(documents), 1500))
        fb_docs = [h["doc"] for h in bm25_maj if h.get("score", 0) >= 2.0]
        if doc_type:
            fb_docs = [d for d in fb_docs if doc_matches_target_doc_type(d, doc_type)]
        matched = _filter_by_price(fb_docs)

    # 4. Sắp xếp kết quả hợp lý theo từng chế độ
    if mode == "most_expensive":
        matched.sort(key=lambda x: x[0], reverse=True)
    elif mode in ("cheapest", "max", "range"):
        matched.sort(key=lambda x: x[0])
    elif mode == "min":
        matched.sort(key=lambda x: x[0])
    elif mode == "usd_all":
        matched.sort(key=lambda x: x[0], reverse=True)

    fmt = _format_usd if currency == "usd" else _format_vnd
    if mode == "exact":
        cond_desc = f"có giá **{fmt(spec['exact'])}**"
    elif mode == "max":
        cond_desc = f"có giá **từ {fmt(spec['max'])} trở xuống**"
    elif mode == "min":
        cond_desc = f"có giá **từ {fmt(spec['min'])} trở lên**"
    elif mode == "range":
        cond_desc = f"có giá **từ {fmt(spec['min'])} đến {fmt(spec['max'])}**"
    elif mode == "most_expensive":
        cond_desc = "có **giá cao nhất**"
    elif mode == "cheapest":
        cond_desc = "có **giá thấp nhất**"
    elif mode == "gift":
        cond_desc = "thuộc nhóm **sách tặng / miễn phí**"
    elif mode == "no_price":
        cond_desc = "thuộc nhóm **không ghi giá**"
    else:
        cond_desc = "có giá tính bằng **USD**"

    scope_parts = []
    if doc_type:
        scope_parts.append(f"loại **{doc_type}**")
    if canonical_major:
        scope_parts.append(f"ngành **{canonical_major}**")
    if extra_topic:
        scope_parts.append(f"liên quan đến **{extra_topic}**")
    scope_str = (" (" + ", ".join(scope_parts) + ")") if scope_parts else ""

    total_found = len(matched)
    if total_found == 0:
        ans = (
            f"Hiện tại Thư viện QNU chưa tìm thấy tài liệu nào {cond_desc}{scope_str} trong hệ thống lưu trữ. 🤔\n\n"
            f"Bạn có thể thử mở rộng khoảng giá (ví dụ: *\"sách giá từ 20k đến 50k\"*) hoặc tìm theo tên sách, chuyên ngành nhé!"
        )
        return {
            "answer": ans,
            "sources": [],
            "total_found": 0,
            "follow_up_suggestions": [
                {"label": "Sách giá 25.000đ", "query": "những sách nào có giá tiền 25.000đ"},
                {"label": "Sách giá dưới 50k", "query": "tìm sách giá dưới 50k"},
                {"label": "Sách giá cao nhất", "query": "những sách có giá đắt nhất thư viện"},
            ],
        }

    # Chuẩn bị danh sách nguồn (trả về toàn bộ kết quả khớp, UI tự phân trang 15 thẻ/trang)
    top_docs = [d for _, d in matched]
    if build_source_item_fn:
        sources = [build_source_item_fn({"metadata": d}) for d in top_docs]
    else:
        sources = top_docs

    if mode in ("most_expensive", "cheapest"):
        top_preview = []
        for idx, (amt, d) in enumerate(matched[:5], 1):
            p_raw = d.get("price") or fmt(amt)
            top_preview.append(f"{idx}. **{d.get('title')}** — Giá: **{p_raw}** ({d.get('year') or 'N/A'})")
        preview_block = "\n".join(top_preview)
        ans = (
            f"Dạ, trong số **{total_found:,} tài liệu** có niêm yết giá{scope_str}, "
            f"dưới đây là những cuốn {cond_desc} tại Thư viện QNU:\n\n{preview_block}\n\n"
            f"Bạn có thể xem thêm danh sách chi tiết bên dưới nhé:"
        )
    else:
        ans = (
            f"Dạ, mình tìm thấy **{total_found:,} tài liệu** {cond_desc}{scope_str} trong kho Thư viện QNU.\n\n"
            f"Bạn có thể xem danh sách chi tiết bên dưới nhé:"
        )

    return {
        "answer": ans,
        "sources": sources,
        "total_found": total_found,
        "follow_up_suggestions": [
            {"label": "Sách giá dưới 50k", "query": "tìm sách giá dưới 50k"},
            {"label": "Sách giá từ 50k đến 100k", "query": "tìm sách giá từ 50k đến 100k"},
            {"label": "Sách giá cao nhất", "query": "những sách có giá cao nhất"},
        ],
    }
