"""
lib/cross_recommender.py — Cross-Catalog Recommendation Engine.
Extracts academic core concepts, keyphrases, and subject topics from an uploaded paper/book
and projects them into QNU Library's 37,559 physical catalog documents.
"""

import re
from typing import Dict, List, Optional, Any
from collections import Counter

from .text_utils import normalize_text
from .doc_type_resolver import doc_matches_target_doc_type
from .logging_setup import logger


def _normalize_vn_iy(text: str) -> str:
    """Chuẩn hóa nhẹ i/y để so khớp từ khóa như kĩ năng / kỹ năng."""
    return normalize_text(text).replace("ky ", "ki ").replace(" ky", " ki")


def _clean_article_title(raw_line: str) -> str:
    t = re.sub(r'^[#*•\-\d.\s]+', '', raw_line or '').strip()
    t = re.sub(r'\s+', ' ', t)
    return t


def extract_referenced_entries(text: str, max_refs: int = 8) -> List[Dict[str, str]]:
    """Trích xuất (tác giả, năm, tên sách) từ mục Tài liệu tham khảo (nếu có trong văn bản)."""
    if not text:
        return []
    m = re.search(
        r'(?:tài\s+liệu\s+tham\s+khảo|references|bibliography)\s*[:：]?\s*\n([\s\S]+)$',
        text,
        flags=re.IGNORECASE,
    )
    if not m:
        return []
    ref_block = m.group(1)
    entries: List[Dict[str, str]] = []
    seen_titles = set()
    for raw_line in ref_block.splitlines():
        line = raw_line.strip()
        if len(line) < 12:
            continue
        # Bỏ phần tác giả + năm ở đầu: "Tác giả (2019), Tên sách, NXB..."
        m_entry = re.search(
            r'^[-*•\d.\[\]\s]*([^(\n]{2,80}?)\s*\(\s*((?:19|20)\d{2})\s*\)\s*[,.:]\s*([^,\n.;]{6,120})',
            line,
        )
        author = ""
        year = ""
        cand = ""
        if m_entry:
            author = m_entry.group(1).strip(" ,.;:-")
            year = m_entry.group(2).strip()
            cand = m_entry.group(3).strip().strip('"\'“”*')
        else:
            # Dạng "Tác giả (Sưu tầm...), Tên sách, NXB..."
            m_title = re.search(r'^[-*•\d.\[\]\s]*([^(\n]{2,80}?)\s*\([^)]+\)\s*[,.:]\s*([^,\n.;]{6,120})', line)
            if m_title:
                author = m_title.group(1).strip(" ,.;:-")
                cand = m_title.group(2).strip().strip('"\'“”*')
        if cand:
            if len(cand) > 65 and '–' in cand:
                cand = cand.split('–', 1)[0].strip()
            t_norm = normalize_text(cand)
            if 6 <= len(cand) <= 110 and t_norm not in seen_titles:
                seen_titles.add(t_norm)
                entries.append({"title": cand, "author": author, "year": year})
        if len(entries) >= max_refs:
            break
    return entries


def extract_referenced_titles(text: str, max_refs: int = 8) -> List[str]:
    """Trích xuất tên sách/tài liệu từ mục Tài liệu tham khảo (nếu có trong văn bản)."""
    return [e["title"] for e in extract_referenced_entries(text, max_refs=max_refs)]


def _extract_phrases_from_title(title: str) -> List[str]:
    """Tách các cụm chủ đề học thuật gọn từ tiêu đề dài."""
    if not title:
        return []
    t = re.sub(r'\.(?:pdf|epub|docx|txt)$', '', title, flags=re.IGNORECASE)
    t = re.sub(r'[()\[\]"]', ' ', t)
    t = re.sub(
        r'^(?:nghiên\s+cứu|khảo\s+sát|đánh\s+giá|tìm\s+hiểu|báo\s+cáo|giáo\s+trình|sách|ứng\s+dụng|tác\s+động|ảnh\s+hưởng|thực\s+trạng|giải\s+pháp|phát\s+triển|một\s+số)\s+(?:của|về|với)?\s*',
        '',
        t.strip(),
        flags=re.IGNORECASE,
    )
    parts = re.split(
        r'\s*(?:[,:;–\-]|(?:\b(?:và|trong|của|về|đến|tại|theo|bằng|cho|nhằm|giúp|với|trên)\b))\s*',
        t,
        flags=re.IGNORECASE,
    )
    out = []
    for p in parts:
        p_clean = re.sub(r'\s+', ' ', p).strip(" .,:;-")
        w_cnt = len(p_clean.split())
        if 2 <= w_cnt <= 6 and 5 <= len(p_clean) <= 55:
            out.append(p_clean)
    return out


def _prune_article_structure(markdown_text: str, max_chars: int = 4500) -> str:
    """
    Tầng 1 (Structural Pruning): Với bài báo dài, chỉ giữ lại Tiêu đề, Tóm tắt (Abstract),
    Keywords, các Heading (# / ## / ###) và mục Tài liệu tham khảo để loại bỏ nhiễu thân bài.
    """
    if not markdown_text or len(markdown_text) <= max_chars:
        return markdown_text or ""

    parts: List[str] = [markdown_text[:1800]]
    m_abs = re.search(
        r'(?:tóm\s+tắt|abstract)\s*[:：]?\s*([\s\S]{40,1200}?)(?=\n\s*(?:#{1,3}\s|từ\s+khóa|keywords|1\.|đặt\s+vấn\s+đề|mở\s+đầu))',
        markdown_text,
        flags=re.IGNORECASE,
    )
    if m_abs:
        parts.append(m_abs.group(0))

    headings = re.findall(r'^(?:#{1,3}\s+[^\n\r]+|\s*\d+\.\d+(?:\.\d+)?\.?\s+[^\n\r]{4,80})$', markdown_text, flags=re.MULTILINE)
    if headings:
        parts.append("\n".join(headings[:35]))

    m_ref = re.search(r'(?:tài\s+liệu\s+tham\s+khảo|references|bibliography)\s*[:：]?\s*([\s\S]{20,1500})$', markdown_text, flags=re.IGNORECASE)
    if m_ref:
        parts.append(m_ref.group(0))

    return "\n\n".join(parts)[:max_chars]


_PHRASE_STOPWORDS = {
    "của", "và", "trong", "về", "cho", "với", "tại", "từ", "đến", "theo", "những", "các",
    "một", "này", "đó", "khi", "để", "là", "có", "được", "trên", "như", "bằng", "qua",
    "nghiên", "cứu", "khảo", "sát", "đánh", "giá", "thực", "trạng", "giải", "pháp",
    "đoạn", "trích", "tóm", "tắt", "bài", "báo", "gợi", "ý", "đề", "xuất", "liên", "quan",
    "tài", "liệu", "sách", "luận", "văn", "giáo", "trình", "tham", "hãy", "tôi", "mình",
}


def _extract_domain_ngrams(text: str, max_items: int = 4) -> List[str]:
    """Rút cụm 2-4 từ học thuật không phụ thuộc lĩnh vực (domain-agnostic)."""
    clean = re.sub(r'[#*|`"\'“”()\[\].,;:!?/\\]+', ' ', text or "")
    words = [w.strip() for w in clean.split() if len(w.strip()) >= 2]
    chunks: List[str] = []
    cur: List[str] = []
    for w in words:
        if w.lower() in _PHRASE_STOPWORDS or w.isdigit():
            if len(cur) >= 2:
                chunks.append(" ".join(cur))
            cur = []
        else:
            cur.append(w)
            if len(cur) == 4:
                chunks.append(" ".join(cur))
                cur = cur[2:]
    if len(cur) >= 2:
        chunks.append(" ".join(cur))

    counts = Counter(chunks)
    out: List[str] = []
    for phrase, _ in counts.most_common(max_items * 3):
        if 6 <= len(phrase) <= 55 and phrase not in out:
            out.append(phrase)
        if len(out) >= max_items:
            break
    return out


def extract_core_concepts(markdown_text: str, title: str = "", max_concepts: int = 6) -> List[str]:
    """
    Trích xuất các khái niệm / từ khóa nghiên cứu cốt lõi từ văn bản bài viết/tài liệu.
    Ưu tiên:
    1. Các dòng Keywords / Từ khóa
    2. Tiêu đề bài viết (kể cả tiêu đề dài -> bóc cụm danh từ) và tiêu đề mục (# hoặc 2.1. ...)
    3. Danh mục thuật ngữ học thuật đa lĩnh vực
    4. Cụm từ học thuật / thuật ngữ tiếng Anh lặp lại nhiều trong bài
    """
    concepts: List[str] = []

    def _add_concept(c: str):
        c_clean = re.sub(r'\s+', ' ', (c or '')).strip().strip("'\"[]*#:.")
        if 3 <= len(c_clean) <= 65 and _normalize_vn_iy(c_clean) not in {_normalize_vn_iy(x) for x in concepts}:
            concepts.append(c_clean)

    # 1. Tìm mục Keywords / Từ khóa trong bài viết
    m_kw = re.search(r'(?:keywords|từ\s+khóa|tu\s+khoa)\s*[:：]\s*([^\n\r.]+)', markdown_text, flags=re.IGNORECASE)
    if m_kw:
        raw_kw_line = m_kw.group(1).strip()
        for p in re.split(r'[,;•|\-]+', raw_kw_line):
            if 3 <= len(p.strip()) <= 45:
                _add_concept(p)

    # 2. Bóc tách từ các tiêu đề Markdown (#, ##) hoặc tiêu đề đánh số (2.1. ..., 3.2. ...)
    headers = re.findall(r'^#{1,3}\s+([^\n\r]+)', markdown_text, flags=re.MULTILINE)
    headers += re.findall(r'^\s*\d+\.\d+(?:\.\d+)?\.?\s+([^\n\r]{4,70})', markdown_text, flags=re.MULTILINE)
    stopwords_headers = {
        "mở đầu", "giới thiệu", "đặt vấn đề", "kết luận", "kết luận và khuyến nghị",
        "tài liệu tham khảo", "phương pháp", "phương pháp nghiên cứu",
        "kết quả", "kết quả nghiên cứu", "kết quả thử nghiệm", "tóm tắt",
        "abstract", "introduction", "conclusion", "references", "methodology", "results"
    }
    for h in headers:
        h_clean = re.sub(r'^(?:(?:chương|phần|mục|bài|tiết)\s+)?\d+(?:\.\d+)*[:.]?\s*', '', h, flags=re.IGNORECASE).strip()
        h_clean = h_clean.strip("'\"*#:")
        if h_clean.lower() not in stopwords_headers and 4 <= len(h_clean) <= 55:
            _add_concept(h_clean)

    # 3. Kết hợp tiêu đề bài viết (cả tiêu đề ngắn lẫn bóc cụm từ tiêu đề dài)
    if title:
        clean_title = re.sub(r'\.(?:pdf|epub|docx|txt)$', '', title, flags=re.IGNORECASE)
        clean_title = clean_title.replace('_', ' ').strip()
        clean_title = re.sub(r'^(?:nghiên\s+cứu|khảo\s+sát|đánh\s+giá|tìm\s+hiểu|báo\s+cáo|giáo\s+trình|sách|ứng\s+dụng)\s+(?:về\s+)?', '', clean_title, flags=re.IGNORECASE).strip()
        if 3 <= len(clean_title) <= 65:
            _add_concept(clean_title)
        else:
            for tp in _extract_phrases_from_title(title):
                _add_concept(tp)

    # 4. Quét các thuật ngữ học thuật đa lĩnh vực từ phần đã prune (Title + Abstract + Headings + Refs)
    pruned_text = _prune_article_structure(markdown_text)
    common_academic_terms = [
        "giá trị sống", "kỹ năng sống", "kĩ năng sống", "kỹ năng mềm",
        "tham vấn học đường", "tâm lý học đường", "tâm lý học", "giáo dục học",
        "nghiệp vụ sư phạm", "phương pháp dạy học", "giáo dục trải nghiệm",
        "cảm xúc xã hội", "bạo lực học đường", "định hướng nghề nghiệp",
        "kỹ năng giao tiếp", "trí tuệ nhân tạo", "chatbot",
        "học máy", "học sâu", "deep learning", "machine learning",
        "xử lý ngôn ngữ tự nhiên", "phân tích cảm xúc", "chuyển đổi số",
        "thư viện số", "khoa học máy tính", "công nghệ thông tin",
        "mạng máy tính", "cơ sở dữ liệu", "ngân hàng thương mại",
        "tín dụng xanh", "hiệu quả kinh doanh", "du lịch sinh thái",
        "kinh tế vi mô", "kinh tế vĩ mô", "quản trị kinh doanh",
        "tài chính ngân hàng", "luật dân sự", "luật hình sự",
        "thương mại điện tử", "quyền lợi người tiêu dùng",
        "toán cao cấp", "vật lý đại cương", "triết học", "lịch sử việt nam"
    ]
    sample_text = _normalize_vn_iy(f"{title} {pruned_text}")
    for term in common_academic_terms:
        if _normalize_vn_iy(term) in sample_text:
            _add_concept(term)
            if len(concepts) >= max_concepts:
                break

    # 5. Fallback domain-agnostic: rút cụm danh từ/thuật ngữ 2-4 từ và cụm viết hoa
    if len(concepts) < max_concepts and pruned_text:
        for ng in _extract_domain_ngrams(f"{title} {pruned_text[:2500]}", max_items=max_concepts):
            _add_concept(ng)
            if len(concepts) >= max_concepts:
                break

    if len(concepts) < 2 and pruned_text:
        tech_or_proper = re.findall(r'\b([A-Z][A-Za-z0-9\-]{2,}(?:\s+[A-Z][A-Za-z0-9\-]{2,})?)\b', pruned_text[:2500])
        stop_cap = {"Trong", "Tuy", "Theo", "Nghiên", "Kết", "Các", "Việc", "Đây", "Bên", "Tóm", "Đặt"}
        for tok, _cnt in Counter(tech_or_proper).most_common(6):
            if tok not in stop_cap and len(tok) >= 3:
                _add_concept(tok)
                if len(concepts) >= max_concepts:
                    break

    return concepts[:max_concepts]


def extract_article_search_profile(raw_query: str) -> Dict[str, Any]:
    """
    Phân tích đoạn văn bản / bài báo dài được dán trực tiếp vào khung chat để rút trích:
    - Tiêu đề bài báo
    - Yêu cầu ngắn của người dùng (ở đầu hoặc cuối)
    - Các chủ đề cốt lõi (concepts)
    - Tài liệu tham khảo được trích dẫn trong bài (nếu có)
    """
    text = (raw_query or "").strip()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    user_instruction = ""
    if lines and re.search(
        r'(?:gợi\s+ý|tìm|tra\s+cứu|tài\s+liệu\s+liên\s+quan|sách\s+liên\s+quan|tóm\s+tắt)',
        lines[-1],
        flags=re.IGNORECASE,
    ) and len(lines[-1]) <= 180:
        user_instruction = lines[-1]
        article_lines = lines[:-1]
    elif lines and re.search(
        r'(?:gợi\s+ý|tìm|tra\s+cứu|tài\s+liệu\s+liên\s+quan|sách\s+liên\s+quan)',
        lines[0],
        flags=re.IGNORECASE,
    ) and len(lines[0]) <= 180:
        user_instruction = lines[0]
        article_lines = lines[1:]
    else:
        article_lines = lines

    # Tách thêm đoạn trích dẫn trong ngoặc đơn/kép (VD: "Đoạn trích bài báo về '...'. Hãy gợi ý...")
    article_title = ""
    quoted_blocks = re.findall(r"['\"“]([^'\"”]{12,350})['\"”]", text)
    if quoted_blocks:
        article_title = _clean_article_title(quoted_blocks[0])

    article_body = "\n".join(article_lines)
    if quoted_blocks:
        article_body = "\n".join(quoted_blocks) + "\n" + article_body

    # Loại bỏ câu lệnh yêu cầu dạng inline ở đầu/cuối câu
    article_body = re.sub(
        r'^(?:đoạn\s+(?:tóm\s+tắt|trích)(?:\s+(?:nghiên\s+cứu|bài\s+báo))?(?:\s+của\s+tôi)?(?:\s+về)?\s*[:：]?\s*)',
        '',
        article_body.strip(),
        flags=re.IGNORECASE,
    )
    article_body = re.sub(
        r'(?:hãy\s+)?(?:đề\s+xuất|gợi\s+ý|cho\s+tôi\s+xin)\s+(?:các\s+)?(?:luận\s+văn|sách|tài\s+liệu)[^.!?\n]*[.!?]?$',
        '',
        article_body.strip(),
        flags=re.IGNORECASE,
    ).strip()

    if not article_title:
        for ln in article_lines[:5]:
            if re.match(r'^\[Trang\s+\d+\]$', ln.strip(), flags=re.IGNORECASE):
                continue
            cleaned = _clean_article_title(ln)
            if 8 <= len(cleaned) <= 220 and not cleaned.lower().startswith(("tóm tắt", "abstract", "từ khóa", "keywords")):
                article_title = cleaned
                break
    if not article_title and article_lines:
        first_sentence = re.split(r'[.!?\n]', article_lines[0])[0].strip()
        if 8 <= len(first_sentence) <= 220:
            article_title = _clean_article_title(first_sentence)

    concepts = extract_core_concepts(article_body, title=article_title, max_concepts=6)
    referenced_entries = extract_referenced_entries(article_body, max_refs=6)
    referenced_titles = [e["title"] for e in referenced_entries]
    search_terms = concepts[:4] if concepts else ([article_title] if article_title else [text[:120]])

    return {
        "article_title": article_title,
        "user_instruction": user_instruction or "Gợi ý tài liệu liên quan",
        "concepts": concepts,
        "referenced_titles": referenced_titles,
        "referenced_entries": referenced_entries,
        "search_query": " ".join(search_terms[:3])[:220],
    }


_GROUNDING_STOPWORDS = {
    "va", "cua", "cho", "voi", "trong", "tren", "tu", "den", "ve", "theo",
    "hoc", "giao", "trinh", "sach", "tai", "lieu", "nghien", "cuu", "phuong",
    "phap", "co", "ban", "hien", "nay", "mot", "so", "van", "de", "cac",
    "nhung", "bai", "viet", "bao", "luan", "an", "khoa", "bo", "mon",
}

_FOREIGN_LANG_MARKERS = (
    "tieng anh", "ngon ngu anh", "ngoai ngu", "english", "tieng trung",
    "tieng nhat", "tieng han", "tieng phap", "dich thuat",
)


def _doc_passes_topic_grounding(doc: Dict[str, Any], concept_norms: List[str], concept_tokens: set) -> bool:
    """Đảm bảo tài liệu gợi ý thực sự bám chủ đề (khớp cụm khái niệm hoặc >= 2 từ khóa thực nghĩa)."""
    blob = _normalize_vn_iy(
        f"{doc.get('title', '')} {doc.get('subject', '')} {doc.get('keywords', '')} {doc.get('major', '')}"
    )
    for c_norm in concept_norms:
        if len(c_norm.split()) >= 2 and c_norm in blob:
            return True
    blob_tokens = set(blob.split())
    matched = concept_tokens & blob_tokens
    if len(matched) >= 2:
        return True
    if len(concept_tokens) <= 1 and len(matched) == 1:
        return True
    return False


def recommend_qnu_library_materials(
    concepts: List[str],
    retriever=None,
    top_k_per_type: int = 3,
    target_majors: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Truy vấn ngược đa khái niệm vào CSDL 37.559 tài liệu Thư viện QNU bằng
    Multi-Query Reciprocal Rank Fusion (RRF) + Topic Grounding + Major Boost + Optional Semantic Rerank,
    sau đó phân nhóm thành Giáo trình, Luận văn và Sách tham khảo.
    """
    if not retriever or not hasattr(retriever, 'bm25') or not concepts:
        return {
            "total_found": 0,
            "textbooks": [],
            "theses": [],
            "references": [],
            "all_sources": []
        }

    rrf_scores: Dict[str, float] = {}
    doc_by_id: Dict[str, Dict[str, Any]] = {}
    concept_hits_cnt: Dict[str, int] = {}

    concept_norms = [_normalize_vn_iy(c) for c in concepts if c and len(c.strip()) >= 2]
    concept_tokens = {
        tok for cn in concept_norms for tok in cn.split()
        if len(tok) >= 2 and tok not in _GROUNDING_STOPWORDS
    }
    article_is_foreign_lang = any(
        any(m in cn for m in _FOREIGN_LANG_MARKERS) for cn in concept_norms
    )
    major_norms = [_normalize_vn_iy(m) for m in (target_majors or []) if m and len(m.strip()) >= 2]

    for c_idx, concept in enumerate(concepts):
        if not concept or len(concept.strip()) < 2:
            continue
        hits = retriever.bm25.search(concept, top_k=20)
        strong_hits = [h for h in hits if h.get("score", 0) >= 2.5]
        if not strong_hits and len(concept.split()) >= 2:
            strong_hits = [h for h in hits if h.get("score", 0) >= 1.8][:3]
        if not strong_hits:
            continue
        weight = 1.15 if c_idx < 2 else 1.0
        seen_in_concept = set()
        for rank, h in enumerate(strong_hits, 1):
            doc = h["doc"]
            doc_id = str(doc.get("doc_id") or doc.get("title", ""))
            if not doc_id:
                continue
            doc_by_id[doc_id] = doc
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + (weight / (60 + rank))
            if doc_id not in seen_in_concept:
                seen_in_concept.add(doc_id)
                concept_hits_cnt[doc_id] = concept_hits_cnt.get(doc_id, 0) + 1

    # Thưởng điểm cho tài liệu khớp nhiều khái niệm, khớp ngành mục tiêu; phạt nhẹ tài liệu ngoại ngữ lạc đề
    for doc_id, cnt in concept_hits_cnt.items():
        if cnt > 1:
            rrf_scores[doc_id] += 0.015 * (cnt - 1)
        doc = doc_by_id[doc_id]
        if major_norms:
            doc_major_blob = _normalize_vn_iy(
                f"{doc.get('major', '')} {doc.get('department', '')} {doc.get('subject', '')}"
            )
            if any(mn in doc_major_blob for mn in major_norms):
                rrf_scores[doc_id] += 0.012
        if not article_is_foreign_lang:
            title_subj_norm = _normalize_vn_iy(f"{doc.get('title', '')} {doc.get('subject', '')}")
            if any(m in title_subj_norm for m in _FOREIGN_LANG_MARKERS):
                rrf_scores[doc_id] -= 0.015

    # Lọc Topic Grounding để loại các kết quả chỉ trùng 1 từ đơn chung chung
    grounded_ids = [
        did for did in doc_by_id.keys()
        if _doc_passes_topic_grounding(doc_by_id[did], concept_norms, concept_tokens)
    ]
    if not grounded_ids:
        grounded_ids = list(doc_by_id.keys())

    ranked_ids = sorted(grounded_ids, key=lambda did: rrf_scores.get(did, 0.0), reverse=True)
    top_candidates = [doc_by_id[did] for did in ranked_ids[:30]]

    # Tầng 4 (Optional Semantic Rerank trên Top 30 nếu fastembed đã sẵn sàng trong RAM)
    try:
        from . import doc_rag_engine
        if getattr(doc_rag_engine, "_embedder", None) is not None and len(top_candidates) > 1:
            emb = doc_rag_engine._embedder
            q_text = "query: " + " ".join(concepts[:4])
            cand_texts = [
                f"passage: {d.get('title', '')} {d.get('subject', '')} {d.get('major', '')}"
                for d in top_candidates
            ]
            q_vec = next(emb.embed([q_text])).tolist()
            c_vecs = [v.tolist() for v in emb.embed(cand_texts)]

            def _dot(a, b):
                return sum(x * y for x, y in zip(a, b))

            sem_order = sorted(range(len(top_candidates)), key=lambda i: _dot(q_vec, c_vecs[i]), reverse=True)
            final_rrf: Dict[int, float] = {}
            for r_bm25, idx in enumerate(range(len(top_candidates)), 1):
                final_rrf[idx] = final_rrf.get(idx, 0.0) + 1.0 / (60 + r_bm25)
            for r_sem, idx in enumerate(sem_order, 1):
                final_rrf[idx] = final_rrf.get(idx, 0.0) + 1.0 / (60 + r_sem)
            top_candidates = [top_candidates[i] for i in sorted(final_rrf.keys(), key=lambda i: final_rrf[i], reverse=True)]
    except Exception:
        pass

    all_matched_docs = top_candidates + [doc_by_id[did] for did in ranked_ids[30:]]

    # Phân nhóm theo Loại tài liệu
    textbooks = []
    theses = []
    references = []

    for d in all_matched_docs:
        if doc_matches_target_doc_type(d, "Giáo trình") or doc_matches_target_doc_type(d, "Tài liệu chính"):
            if len(textbooks) < top_k_per_type:
                textbooks.append(d)
        elif doc_matches_target_doc_type(d, "Luận văn") or doc_matches_target_doc_type(d, "Khóa luận"):
            if len(theses) < top_k_per_type:
                theses.append(d)
        else:
            if len(references) < top_k_per_type:
                references.append(d)

    total_count = len(textbooks) + len(theses) + len(references)
    all_selected = textbooks + theses + references

    return {
        "concepts": concepts,
        "total_found": total_count,
        "textbooks": textbooks,
        "theses": theses,
        "references": references,
        "all_sources": all_selected
    }
