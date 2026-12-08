"""Case-by-case tests for BM25 catalog search and Digital Library Qdrant RAG."""

from qdrant_client import QdrantClient
from lib.search_engine import BM25SearchEngine
from lib import doc_rag_engine


class TestBM25SearchCases:
    def test_bm25_ranks_matching_book_first(self):
        docs = [
            {"title": "Kinh tế vi mô", "flat_text": "Kinh tế vi mô cơ bản đại học"},
            {"title": "Lập trình Python nâng cao", "flat_text": "Lập trình Python cấu trúc dữ liệu"},
            {"title": "Lịch sử Việt Nam", "flat_text": "Lịch sử Việt Nam cận đại"},
        ]
        engine = BM25SearchEngine(docs)
        hits = engine.search("lập trình python", top_k=2)
        assert len(hits) >= 1
        assert "Python" in hits[0]["doc"]["title"]


class TestDocRagEngineCases:
    def test_chunk_markdown_preserves_pages_headers_and_tables(self):
        md = (
            "<!-- page: 1 -->\n"
            "# Chương 1: Giới thiệu\n"
            "## 1.1 Tổng quan\n"
            "Đây là đoạn văn bản giới thiệu về hệ thống quản lý thư viện điện tử tại QNU với đầy đủ chi tiết.\n\n"
            "<!-- page: 4 -->\n"
            "## 1.2 Bảng phân quyền\n"
            "| Vai trò | Quyền |\n"
            "| --- | --- |\n"
            "| Admin | Quản trị |\n"
            "| Bạn đọc | Tra cứu |\n"
        )
        chunks = doc_rag_engine.chunk_markdown(md, doc_id="doc_test_1", max_chunk_words=500)
        assert len(chunks) >= 1
        assert all(c["doc_id"] == "doc_test_1" for c in chunks)
        joined = "\n".join(c["content"] for c in chunks)
        assert "| Admin | Quản trị |" in joined

    def test_qdrant_index_and_search_with_bm25_fallback(self, monkeypatch):
        mem_client = QdrantClient(location=":memory:")
        monkeypatch.setattr(doc_rag_engine, "_embedder", None)
        monkeypatch.setattr(doc_rag_engine, "_embedder_checked", True)
        doc_rag_engine._ensure_collection(mem_client, doc_rag_engine.DEFAULT_VECTOR_SIZE)
        monkeypatch.setattr(doc_rag_engine, "get_qdrant_client", lambda: mem_client)

        chunks = [
            {
                "chunk_id": "doc_rag_1_0",
                "doc_id": "doc_rag_1",
                "page": 2,
                "chapter": "Chương 1",
                "section": "Cài đặt",
                "content": "Hướng dẫn cài đặt môi trường Python và thư viện FastAPI.",
                "word_count": 10,
            },
            {
                "chunk_id": "doc_rag_1_1",
                "doc_id": "doc_rag_1",
                "page": 4,
                "chapter": "Chương 2",
                "section": "Đăng nhập hệ thống",
                "content": "Quy trình đăng nhập hệ thống PSCzLIS tại đường dẫn /staff bằng Email cán bộ.",
                "word_count": 14,
            },
        ]
        doc_rag_engine.index_document_chunks("doc_rag_1", chunks)
        hits = doc_rag_engine.search_document_chunks("doc_rag_1", "quy trình đăng nhập staff", top_k=2)
        assert len(hits) >= 1
        assert hits[0]["page"] == 4
        assert "PSCzLIS" in hits[0]["content"]

    def test_build_grounded_rag_prompt_requires_page_citation(self):
        prompt = doc_rag_engine.build_grounded_rag_prompt(
            "Đăng nhập như thế nào?",
            [{"page": 4, "chapter": "Ch.2", "section": "Login", "content": "Vào /staff để đăng nhập."}],
            doc_meta={"title": "PSCzLIS"},
        )
        assert "[Trang X]" in prompt
        assert "Trang 4" in prompt
        assert "PSCzLIS" in prompt

    def test_qdrant_hybrid_rrf_with_mock_embedder(self, monkeypatch):
        class FakeVec:
            def __init__(self, arr):
                self._arr = arr

            def tolist(self):
                return self._arr

        class FakeEmbedder:
            def embed(self, texts):
                out = []
                for t in texts:
                    if "học máy" in t.lower() or "machine learning" in t.lower():
                        out.append(FakeVec([1.0] + [0.0] * 383))
                    else:
                        out.append(FakeVec([0.0, 1.0] + [0.0] * 382))
                return iter(out)

        mem_client = QdrantClient(location=":memory:")
        fake_emb = FakeEmbedder()
        monkeypatch.setattr(doc_rag_engine, "_embedder", fake_emb)
        monkeypatch.setattr(doc_rag_engine, "_embedder_checked", True)
        doc_rag_engine._ensure_collection(mem_client, 384)
        monkeypatch.setattr(doc_rag_engine, "get_qdrant_client", lambda: mem_client)

        chunks = [
            {
                "chunk_id": "hyb_0",
                "doc_id": "doc_hyb_1",
                "page": 1,
                "chapter": "Ch.1",
                "section": "Giới thiệu",
                "content": "Tổng quan về học máy và mạng nơ-ron.",
                "word_count": 8,
            },
            {
                "chunk_id": "hyb_1",
                "doc_id": "doc_hyb_1",
                "page": 3,
                "chapter": "Ch.2",
                "section": "Kế toán",
                "content": "Bảng cân đối kế toán doanh nghiệp.",
                "word_count": 6,
            },
        ]
        doc_rag_engine.index_document_chunks("doc_hyb_1", chunks)
        hits = doc_rag_engine.search_document_chunks("doc_hyb_1", "machine learning", top_k=2)
        assert len(hits) >= 1
        assert hits[0]["chunk_id"] == "hyb_0"


class TestDigitalLibraryIntentAndFallbackCases:
    def test_should_search_digital_library_intent_gate(self):
        from lib.digital_library_manager import should_search_digital_library

        assert should_search_digital_library("Thư viện mở cửa lúc mấy giờ?") is False
        assert should_search_digital_library("ok") is False
        assert should_search_digital_library("Quy trình đăng nhập hệ thống PSCzLIS") is True
        assert should_search_digital_library("Các nguyên tắc giáo dục kỹ năng sống là gì?") is True

    def test_build_extractive_digital_answer_formats_citations(self):
        from lib.digital_library_manager import build_extractive_digital_answer

        ans = build_extractive_digital_answer(
            "nguyên tắc kỹ năng sống",
            [
                {
                    "doc_title": "Giáo trình kỹ năng sống",
                    "page": 12,
                    "chapter": "Chương 2",
                    "section": "Nguyên tắc",
                    "content": "Giáo dục kỹ năng sống cần đảm bảo tính thực tiễn và trải nghiệm.",
                }
            ],
        )
        assert "[Giáo trình kỹ năng sống, Trang 12" in ans
        assert "tính thực tiễn" in ans


class TestLongArticleCrossRecommenderCases:
    def test_extract_article_search_profile_inline_quote(self):
        from lib.cross_recommender import extract_article_search_profile

        q = "Đoạn trích bài báo về 'Pháp luật về bảo vệ quyền lợi người tiêu dùng trong thương mại điện tử tại Việt Nam'. Hãy gợi ý sách và luận văn liên quan."
        profile = extract_article_search_profile(q)
        assert profile["concepts"]
        joined = " ".join(profile["concepts"]).lower()
        assert "thương mại điện tử" in joined or "quyền lợi người tiêu dùng" in joined

    def test_prune_article_structure_keeps_abstract_and_references(self):
        from lib.cross_recommender import _prune_article_structure

        long_doc = (
            "Tiêu đề bài báo: Ứng dụng AI trong giáo dục\n"
            "Tóm tắt: Nghiên cứu này tập trung vào trí tuệ nhân tạo và học máy.\n"
            "## 1. Mở đầu\n" + ("Nội dung chi tiết bảng số liệu thử nghiệm. " * 200) +
            "\nTài liệu tham khảo:\nNguyễn Văn A (2022), Trí tuệ nhân tạo cơ bản, NXB KHKT."
        )
        pruned = _prune_article_structure(long_doc, max_chars=2800)
        assert len(pruned) <= 2800
        assert "Tóm tắt" in pruned
        assert "Tài liệu tham khảo" in pruned

    def test_recommend_multi_query_rrf_prefers_multi_concept_match(self):
        from types import SimpleNamespace
        from lib.cross_recommender import recommend_qnu_library_materials

        docs = [
            {"doc_id": "d1", "title": "Nhập môn kinh tế", "doc_type": "Sách", "flat_text": "kinh tế cơ bản"},
            {"doc_id": "d2", "title": "Pháp luật thương mại điện tử", "doc_type": "Sách", "flat_text": "thương mại điện tử"},
            {
                "doc_id": "d3",
                "title": "Bảo vệ quyền lợi người tiêu dùng trong thương mại điện tử",
                "doc_type": "Sách",
                "flat_text": "pháp luật bảo vệ quyền lợi người tiêu dùng thương mại điện tử",
            },
        ]
        bm25 = BM25SearchEngine(docs)
        fake_retriever = SimpleNamespace(bm25=bm25)
        res = recommend_qnu_library_materials(
            ["thương mại điện tử", "quyền lợi người tiêu dùng"],
            retriever=fake_retriever,
            top_k_per_type=3,
        )
        assert res["total_found"] >= 2
        assert res["references"][0]["doc_id"] == "d3"
