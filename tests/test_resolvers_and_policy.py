"""Case-by-case tests for author resolver, major anti-noise filter, policy engine, and relevance gate."""

from lib.text_utils import (
    strip_trailing_punct_preserving_initials,
    extract_author_candidate,
    check_relevance_gate,
    normalize_text,
)
from lib.author_resolver import AuthorIndex
from lib.major_resolver import resolve_canonical_major_from_query
from lib.policy_engine import PolicyEngine


class TestAuthorResolutionCases:
    def test_tc_auth_001_western_initials_preserved(self):
        cleaned = strip_trailing_punct_preserving_initials("Alexander, L.G.")
        assert cleaned.endswith("L.G.")
        cand = extract_author_candidate("tác giả Alexander, L.G.")
        assert "alexander" in normalize_text(cand)

    def test_tc_auth_002_western_surname_first(self):
        cand = extract_author_candidate("sách của tác giả West, Morris L.")
        assert "west" in normalize_text(cand)

    def test_author_index_lookup(self):
        docs = [
            {"title": "Cấu trúc dữ liệu", "author": "Nguyễn Đức Nghĩa", "year": "2021"},
            {"title": "Lập trình C++", "author": "Trần Thiên Thành", "year": "2022"},
        ]
        idx = AuthorIndex(docs)
        assert len(idx.author_to_docs) >= 2


class TestMajorFilterAntiNoiseCases:
    def test_tc_maj_001_cham_towers_not_misclassified_as_it(self):
        res = resolve_canonical_major_from_query(
            "Tìm các công trình nghiên cứu về Cụm tháp Chăm Bánh Ít và Tháp Đôi tại Quy Nhơn?"
        )
        assert res is None or res[0] != "Công nghệ thông tin"

    def test_tc_maj_002_dai_viet_su_ky_not_misclassified_as_accounting(self):
        res = resolve_canonical_major_from_query(
            "Bộ 'Đại Việt Sử ký Toàn thư' thư viện có trọn bộ bao nhiêu tập? Có bị thiếu tập nào không?"
        )
        assert res is None or res[0] != "Kế toán"

    def test_valid_canonical_majors(self):
        assert resolve_canonical_major_from_query("sách ngành công nghệ thông tin")[0] == "Công nghệ thông tin"
        assert resolve_canonical_major_from_query("tài liệu quản trị kinh doanh")[0] == "Quản trị kinh doanh"
        assert resolve_canonical_major_from_query("giáo trình ngôn ngữ anh")[0] == "Ngôn ngữ Anh"


class TestPolicyEngineCases:
    def test_policy_loads_16_articles(self):
        engine = PolicyEngine()
        assert len(engine.articles) == 16

    def test_tc_pol_002_opening_hours(self):
        engine = PolicyEngine()
        res = engine.search_policy(
            "Thư viện trường mở cửa vào những khung giờ nào?",
            normalize_text("Thư viện trường mở cửa vào những khung giờ nào?"),
        )
        assert res is not None

    def test_tc_pol_003_overdue_90_days_article_13(self):
        engine = PolicyEngine()
        res = engine.search_policy(
            "vậy nếu tôi mượn sách quá 90 ngày thì sao??",
            normalize_text("vậy nếu tôi mượn sách quá 90 ngày thì sao??"),
        )
        assert res is not None
        assert res.get("answer") or res.get("articles")


class TestAdversarialRelevanceGate:
    def test_tc_adv_001_blocks_nonsense_code(self):
        fake_hits = [
            {"title": "Kinh tế vi mô", "flat_text": "Kinh tế học cơ bản", "author": "Nguyễn Văn A"}
        ]
        assert check_relevance_gate("ABCXYZ123456 Không Tồn Tại", fake_hits) is False
