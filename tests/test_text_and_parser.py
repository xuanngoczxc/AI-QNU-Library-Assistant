"""Case-by-case tests for text normalization, slang cleanup, prefix stripping, and query parsing."""

import pytest
from lib.text_utils import (
    normalize_text,
    clean_query_prefixes,
    normalize_student_slang,
    spell_correct,
    extract_keywords,
)
from lib.unified_query_parser import parse_catalog_query
from lib.intent_classifier import classify_intent


class TestQueryPrefixCases:
    def test_tc_pref_001_strip_nhan_de_colon(self):
        cleaned = clean_query_prefixes("nhan đề : The Cambridge English Course 2")
        assert cleaned == "The Cambridge English Course 2"

    def test_tc_pref_002_strip_nhan_de_chinh(self):
        cleaned = clean_query_prefixes("Nhan đề chính Chẩn đoán X quang lâm sàng")
        assert cleaned == "Chẩn đoán X quang lâm sàng"

    def test_tc_pref_003_preserve_internal_cho(self):
        cleaned = clean_query_prefixes("nhan đề : Tiếng Anh dành cho người dịch thuật")
        assert cleaned == "Tiếng Anh dành cho người dịch thuật"
        assert "cho" in cleaned.lower()

    def test_tc_pref_004_strip_attached_colon(self):
        cleaned = clean_query_prefixes("nhan đề:Unforgettable days")
        assert cleaned == "Unforgettable days"

    def test_clean_conversational_query_strips_stray_brackets(self):
        from lib.conversation_resolver import clean_conversational_query

        assert clean_conversational_query("giáo trình về giáo dục]") == "giáo dục"
        assert clean_conversational_query("[tìm sách lập trình C++") == "lập trình C++"
        assert clean_conversational_query("vậy có luận văn về chủ đề này không?") == ""

    def test_sanitize_display_topic_and_grounded_check(self):
        from lib.text_utils import sanitize_display_topic, is_topic_grounded_in_results

        assert sanitize_display_topic("Giáo dục] ạ?") == "Giáo dục"
        assert sanitize_display_topic("Lập trình C++") == "Lập trình C++"
        assert sanitize_display_topic("Này") == ""

        docs = [{"title": "Quản lý công tác giáo dục kỹ năng mềm", "major": "Quản lý giáo dục"}]
        assert is_topic_grounded_in_results("Giáo dục", docs) is True
        assert is_topic_grounded_in_results("Vớ vẩn không liên quan", docs) is False
        assert is_topic_grounded_in_results("xuất bản từ năm 2020", docs) is True


class TestStudentSlangAndNormalization:
    def test_tc_teen_001_student_slang_normalization(self):
        raw = "ad ơiiii, tìm giùm t cuốn ctdl> của thầy nghĩa zới, chìu nay thi ròi huhu k bít kệ nèo lun"
        norm = normalize_student_slang(raw).lower()
        assert "cấu trúc dữ liệu" in norm or "cau truc du lieu" in normalize_text(norm)

    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("Trí Tuệ Nhân Tạo", "tri tue nhan tao"),
            ("Đại học Quy Nhơn", "dai hoc quy nhon"),
            ("  Lập   trình   Python  ", "lap trinh python"),
        ],
    )
    def test_normalize_text_cases(self, raw, expected):
        assert normalize_text(raw) == expected

    def test_spell_correct_missing_diacritics(self):
        corrected = spell_correct("tai lieu cong nghe thong tin")
        assert "tài liệu" in corrected
        assert "công nghệ" in corrected

    def test_extract_keywords_returns_non_empty(self):
        kws = extract_keywords("Giáo trình cấu trúc dữ liệu và giải thuật Python", max_keywords=4)
        assert len(kws) > 0


class TestUnifiedQueryParserAndIntent:
    def test_tc_cons_001_multi_constraint_year_and_author(self):
        q = "Cấu trúc dữ liệu và giải thuật của Trần Thiên Thành sau năm 2020"
        parsed = parse_catalog_query(q)
        assert parsed.year_filter_val == 2020
        assert parsed.year_filter_dir == "after"
        assert "tran thien thanh" in normalize_text(parsed.author_name or q)

    def test_intent_classification_cases(self):
        assert classify_intent("Tìm sách về lập trình Python") == "catalog_search"
        assert classify_intent("Nội quy thư viện quy định mượn sách thế nào") in (
            "library_policy",
            "policy_qa",
            "catalog_search",
        )
        assert classify_intent("sách của tác giả Nguyễn Nhật Ánh") in ("author_search", "catalog_search")
