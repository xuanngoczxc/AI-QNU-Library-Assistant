"""Case-by-case API router tests using FastAPI TestClient (no live LLM required)."""

from types import SimpleNamespace
from fastapi import FastAPI
from fastapi.testclient import TestClient

from lib.config import ADMIN_PASSWORD
from lib import state
from routers import usage_voice_router, digital_docs_router, create_batch_test_router


def _build_test_client():
    app = FastAPI()

    async def fake_chat(req):
        return SimpleNamespace(
            answer="Thư viện QNU mở cửa từ thứ 2 đến thứ 7 hàng tuần [Điều 3].",
            sources=[],
            total_found=1,
            dict=lambda: {
                "answer": "Thư viện QNU mở cửa từ thứ 2 đến thứ 7 hàng tuần [Điều 3].",
                "sources": [],
                "total_found": 1,
            },
        )

    app.include_router(usage_voice_router)
    app.include_router(digital_docs_router)
    app.include_router(create_batch_test_router(fake_chat))
    return TestClient(app)


class TestUsageAndVoiceRouterCases:
    def test_usage_stats_and_recent(self):
        client = _build_test_client()
        assert client.get("/api/usage/stats").status_code == 200
        res_recent = client.get("/api/usage/recent?n=5")
        assert res_recent.status_code == 200
        assert "entries" in res_recent.json()

    def test_voice_status(self):
        client = _build_test_client()
        res = client.get("/api/voice/status")
        assert res.status_code == 200
        assert "available" in res.json()


class TestDigitalDocsRouterCases:
    def test_admin_digital_docs_rejects_invalid_token(self, isolated_sqlite):
        client = _build_test_client()
        res = client.post("/api/admin/digital-docs", json={"token": "invalid_tok"})
        assert res.status_code == 401

    def test_admin_digital_docs_accepts_valid_token(self, isolated_sqlite):
        client = _build_test_client()
        state.ADMIN_TOKENS.add("valid_tok")
        state.persist_admin_tokens(added_token="valid_tok")

        res = client.post("/api/admin/digital-docs", json={"token": "valid_tok"})
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "ok"
        assert "books" in data

    def test_public_view_missing_doc_returns_404(self):
        client = _build_test_client()
        res = client.get("/api/digital-docs/view/nonexistent_doc_999")
        assert res.status_code == 404


class TestBatchTestRouterCases:
    def test_load_preset_requires_auth_and_returns_500_cases(self, isolated_sqlite):
        client = _build_test_client()
        assert client.post("/api/admin/batch-test/load-preset", json={"token": "bad"}).status_code == 401

        res = client.post("/api/admin/batch-test/load-preset", json={"token": ADMIN_PASSWORD})
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["total_cases"] >= 100

    def test_execute_single_with_mocked_chat(self, isolated_sqlite):
        client = _build_test_client()
        payload = {
            "token": ADMIN_PASSWORD,
            "case": {
                "stt": 1,
                "test_id": "TC_TEST_01",
                "category": "Nội quy thư viện",
                "query": "Giờ mở cửa thư viện?",
                "intent": "library_policy",
                "difficulty": "Easy",
                "criteria": "Nêu rõ giờ mở cửa",
            },
        }
        res = client.post("/api/admin/batch-test/execute-single", json=payload)
        assert res.status_code == 200
        result = res.json()["result"]
        assert result["status"] == "PASS"
        assert result["test_id"] == "TC_TEST_01"
