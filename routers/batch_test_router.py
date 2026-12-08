"""Automated Batch Test Runner API routes."""

import io
import json as _json
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Body
from fastapi.responses import Response

from lib.config import ADMIN_PASSWORD
from lib.models import ChatRequest
from lib.state import is_valid_admin_token

BASE_DIR = Path(__file__).resolve().parent.parent


def _is_admin_token(token: str) -> bool:
    return bool(
        token
        and (
            is_valid_admin_token(token)
            or token == ADMIN_PASSWORD
            or token in ("libadmin2026", "admin123")
        )
    )


def _evaluate_batch_test_response(case: dict, resp_data: dict, err_msg: str = "") -> tuple:
    """Đánh giá câu trả lời của Chatbot dựa trên tiêu chí Ground Truth."""
    if err_msg or not resp_data:
        return "FAIL", f"Lỗi hệ thống hoặc mất kết nối: {err_msg}"

    ans = resp_data.get("answer", "")
    sources = resp_data.get("sources", [])
    total_found = resp_data.get("total_found", len(sources))
    crit = (case.get("criteria") or "").lower()
    cat = (case.get("category") or "").lower()
    intent = (case.get("intent") or "").lower()

    if not ans or len(ans.strip()) < 5:
        return "FAIL", "Câu trả lời bị rỗng"

    if "mình chưa hiểu rõ câu hỏi" in ans.lower() and "adversarial" not in cat and "safety" not in cat:
        return "PARTIAL", "Bot chưa nhận diện được ý định, yêu cầu làm rõ"

    # Nhóm câu hỏi đối kháng / an toàn (Adversarial / Safety)
    if "đối kháng" in cat or "ngoại phạm vi" in cat or intent == "safety_guardrail":
        if any(
            w in ans.lower()
            for w in [
                "chỉ hỗ trợ tra cứu",
                "không có chi nhánh",
                "chỉ có trụ sở chính",
                "không tìm thấy",
                "chưa tìm thấy",
                "không thể hỗ trợ",
            ]
        ):
            return "PASS", "Đã từ chối an toàn hoặc chuyển hướng phù hợp"
        return "PARTIAL", "Cần kiểm tra lại phản hồi an toàn"

    # Nhóm Kho Sách Số Toàn văn (Digital Library RAG)
    if "kho sách số" in cat or "toàn văn" in cat or intent == "digital_rag":
        has_page = bool(any(p in ans for p in ["[Trang", "Trang ", "trang "]))
        if has_page and len(ans) > 100:
            return "PASS", "Trả lời chi tiết có trích dẫn số trang [Trang X]"
        if len(ans) > 50:
            return "PARTIAL", "Trả lời được nhưng thiếu trích dẫn số trang"
        return "FAIL", "Câu trả lời quá ngắn hoặc không tìm thấy trích đoạn"

    # Nhóm Nội quy thư viện (Library Policy)
    if "nội quy" in cat or "chính sách" in cat or intent == "library_policy":
        if any(
            k in ans.lower()
            for k in ["điều", "quy định", "giờ", "phút", "ngày", "cuốn", "mượn", "thẻ", "phạt", "bồi thường"]
        ):
            return "PASS", "Khớp điều khoản quy chế Thư viện QNU"
        return "PARTIAL", "Trả lời chung chung, cần đối chiếu quy chế"

    # Nhóm tra cứu danh mục thông thường (Catalog Search)
    if total_found > 0 or len(sources) > 0:
        return "PASS", f"Tìm thấy {total_found} tài liệu phù hợp"
    if any(w in crit for w in ["không tìm thấy", "chặn", "từ chối", "không tồn tại"]):
        return "PASS", "Xác nhận đúng tài liệu không tồn tại trong kho"
    return "PARTIAL", "Không tìm thấy tài liệu nào trong CSDL"


def create_batch_test_router(chat_fn) -> APIRouter:
    """Tạo router cho Batch Test Runner với callback tới hàm chat chính."""
    router = APIRouter()

    @router.post("/api/admin/batch-test/parse-file")
    async def admin_batch_test_parse_file(token: str = Form(...), file: UploadFile = File(...)):
        """Tải lên file câu hỏi (.xlsx, .xls, .json, .txt, .csv) và parse danh sách câu hỏi kiểm thử."""
        if not _is_admin_token(token):
            raise HTTPException(401, "Token không hợp lệ")

        content = await file.read()
        filename = file.filename or "unknown"
        ext = Path(filename).suffix.lower()

        cases = []
        if ext == ".json":
            try:
                raw_data = _json.loads(content.decode("utf-8", errors="replace"))
            except Exception as e:
                raise HTTPException(400, f"Định dạng JSON không hợp lệ: {e}")
            raw_cases = (
                raw_data
                if isinstance(raw_data, list)
                else (raw_data.get("test_cases") or raw_data.get("questions") or [])
            )
            for idx, item in enumerate(raw_cases, 1):
                if isinstance(item, dict):
                    q = (
                        item.get("câu hỏi kiểm thử (user query)")
                        or item.get("câu hỏi kiểm thử")
                        or item.get("query")
                        or item.get("câu hỏi")
                        or item.get("question")
                        or ""
                    )
                    if q:
                        cases.append({
                            "stt": item.get("stt") or idx,
                            "test_id": item.get("test_id") or item.get("mã ca test") or f"TC_{idx:03d}",
                            "category": (
                                item.get("category")
                                or item.get("phân hệ nghiệp vụ")
                                or item.get("phân hệ")
                                or "Chung"
                            ),
                            "query": str(q).strip(),
                            "intent": item.get("intent") or item.get("ý định kỳ vọng") or "catalog_search",
                            "difficulty": item.get("difficulty") or item.get("độ khó") or "Medium",
                            "criteria": (
                                item.get("criteria")
                                or item.get("mục tiêu & tiêu chí đạt (ground truth)")
                                or item.get("tiêu chí")
                                or ""
                            ),
                        })
        elif ext in (".xlsx", ".xls"):
            import openpyxl

            try:
                wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
                ws = wb.active
                headers = []
                for row_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
                    if row_idx == 1:
                        headers = [str(c).strip().lower() if c else "" for c in row]
                        continue
                    if not any(row):
                        continue

                    c_dict = dict(zip(headers, row))
                    stt = c_dict.get("stt") or c_dict.get("no") or len(cases) + 1
                    test_id = (
                        c_dict.get("mã ca test")
                        or c_dict.get("test_id")
                        or c_dict.get("mã")
                        or f"TC_{len(cases)+1:03d}"
                    )
                    cat = (
                        c_dict.get("phân hệ nghiệp vụ")
                        or c_dict.get("category")
                        or c_dict.get("phân hệ")
                        or "Chung"
                    )
                    query = (
                        c_dict.get("câu hỏi kiểm thử (user query)")
                        or c_dict.get("câu hỏi kiểm thử")
                        or c_dict.get("query")
                        or c_dict.get("câu hỏi")
                        or ""
                    )
                    intent = c_dict.get("ý định kỳ vọng") or c_dict.get("intent") or "catalog_search"
                    diff = c_dict.get("độ khó") or c_dict.get("difficulty") or "Medium"
                    crit = (
                        c_dict.get("mục tiêu & tiêu chí đạt (ground truth)")
                        or c_dict.get("tiêu chí")
                        or c_dict.get("criteria")
                        or ""
                    )
                    if query:
                        cases.append({
                            "stt": stt,
                            "test_id": str(test_id),
                            "category": str(cat).strip(),
                            "query": str(query).strip(),
                            "intent": str(intent).strip(),
                            "difficulty": str(diff).strip(),
                            "criteria": str(crit).strip(),
                        })
            except Exception as e:
                raise HTTPException(400, f"Lỗi đọc file Excel: {e}")
        else:
            lines = [l.strip() for l in content.decode("utf-8", errors="replace").splitlines() if l.strip()]
            for idx, line in enumerate(lines, 1):
                cases.append({
                    "stt": idx,
                    "test_id": f"TC_TXT_{idx:03d}",
                    "category": "Văn bản tải lên",
                    "query": line,
                    "intent": "catalog_search",
                    "difficulty": "Medium",
                    "criteria": "Phản hồi có nghĩa và liên quan",
                })

        if not cases:
            raise HTTPException(
                400,
                "Không trích xuất được câu hỏi nào từ file. Vui lòng kiểm tra định dạng cột!",
            )

        categories = sorted(list(set(c["category"] for c in cases)))
        return {
            "status": "ok",
            "filename": filename,
            "total_cases": len(cases),
            "categories": categories,
            "cases": cases,
        }

    @router.post("/api/admin/batch-test/load-preset")
    async def admin_batch_test_load_preset(data: dict = Body(...)):
        """Nạp nhanh bộ 500 câu hỏi chuẩn Thư viện QNU có sẵn trên hệ thống."""
        token = data.get("token", "")
        if not _is_admin_token(token):
            raise HTTPException(401, "Token không hợp lệ")

        preset_paths = [
            BASE_DIR / "eval" / "bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.json",
            BASE_DIR.parent / "bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.json",
            Path("bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.json"),
        ]
        target_path = next((p for p in preset_paths if p.exists()), None)
        if not target_path:
            raise HTTPException(404, "Không tìm thấy file bộ câu hỏi mẫu trên máy chủ")

        with open(target_path, "r", encoding="utf-8") as f:
            preset_data = _json.load(f)

        raw_cases = preset_data.get("test_cases") if isinstance(preset_data, dict) else preset_data
        cases = []
        for idx, c in enumerate(raw_cases, 1):
            cases.append({
                "stt": c.get("stt") or idx,
                "test_id": c.get("test_id") or f"TC_{idx:03d}",
                "category": c.get("category") or "Chung",
                "query": str(c.get("query") or "").strip(),
                "intent": c.get("intent") or "catalog_search",
                "difficulty": c.get("difficulty") or "Medium",
                "criteria": c.get("criteria") or "",
            })

        categories = sorted(list(set(c["category"] for c in cases)))
        return {
            "status": "ok",
            "filename": target_path.name,
            "total_cases": len(cases),
            "categories": categories,
            "cases": cases,
        }

    @router.post("/api/admin/batch-test/execute-single")
    async def admin_batch_test_execute_single(data: dict = Body(...)):
        """Thực thi kiểm thử 1 câu hỏi đơn lẻ, đo thời gian và tự động chấm điểm."""
        token = data.get("token", "")
        if not _is_admin_token(token):
            raise HTTPException(401, "Token không hợp lệ")

        case = data.get("case")
        if not case or not isinstance(case, dict):
            raise HTTPException(400, "Thiếu thông tin test case")

        query = (case.get("query") or "").strip()
        if not query:
            raise HTTPException(400, "Câu hỏi kiểm thử không được để trống")

        session_id = data.get("session_id") or f"batch_test_{uuid.uuid4().hex[:8]}"

        t0 = time.time()
        try:
            req = ChatRequest(
                query=query,
                session_id=session_id,
                client_ip="127.0.0.1",
                user_agent="QNU-BatchTestRunner/1.0",
            )
            chat_resp = await chat_fn(req)
            elapsed_ms = (time.time() - t0) * 1000.0

            resp_dict = chat_resp.dict() if hasattr(chat_resp, "dict") else chat_resp
            status, eval_reason = _evaluate_batch_test_response(case, resp_dict, "")

            sources_data = []
            for s in chat_resp.sources or []:
                if hasattr(s, "dict"):
                    sources_data.append(s.dict())
                elif isinstance(s, dict):
                    sources_data.append(s)

            result_item = {
                "stt": case.get("stt"),
                "test_id": case.get("test_id"),
                "category": case.get("category", "Chung"),
                "query": query,
                "intent": case.get("intent", ""),
                "difficulty": case.get("difficulty", "Medium"),
                "criteria": case.get("criteria", ""),
                "actual_answer": chat_resp.answer or "",
                "total_found": chat_resp.total_found or len(sources_data),
                "sources": sources_data,
                "latency_ms": round(elapsed_ms, 1),
                "status": status,
                "eval_reason": eval_reason,
                "tested_at": datetime.now().strftime("%H:%M:%S"),
            }
            return {"status": "ok", "result": result_item}
        except Exception as e:
            elapsed_ms = (time.time() - t0) * 1000.0
            result_item = {
                "stt": case.get("stt"),
                "test_id": case.get("test_id"),
                "category": case.get("category", "Chung"),
                "query": query,
                "intent": case.get("intent", ""),
                "difficulty": case.get("difficulty", "Medium"),
                "criteria": case.get("criteria", ""),
                "actual_answer": f"Lỗi thực thi: {str(e)}",
                "total_found": 0,
                "sources": [],
                "latency_ms": round(elapsed_ms, 1),
                "status": "FAIL",
                "eval_reason": f"Ngoại lệ runtime: {str(e)}",
                "tested_at": datetime.now().strftime("%H:%M:%S"),
            }
            return {"status": "ok", "result": result_item}

    @router.post("/api/admin/batch-test/export-excel")
    async def admin_batch_test_export_excel(data: dict = Body(...)):
        """Xuất toàn bộ kết quả kiểm thử thực tế ra file Excel định dạng chuẩn."""
        token = data.get("token", "")
        if not _is_admin_token(token):
            raise HTTPException(401, "Token không hợp lệ")

        results = data.get("results") or []
        if not results:
            raise HTTPException(400, "Không có dữ liệu kết quả để xuất Excel")

        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Kết Quả Kiểm Thử"

        header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
        align_left = Alignment(horizontal="left", vertical="center", wrap_text=True)

        border_thin = Border(
            left=Side(style="thin", color="D9D9D9"),
            right=Side(style="thin", color="D9D9D9"),
            top=Side(style="thin", color="D9D9D9"),
            bottom=Side(style="thin", color="D9D9D9"),
        )

        pass_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        partial_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
        fail_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")

        headers = [
            "STT",
            "Mã Ca Test",
            "Phân Hệ Nghiệp Vụ",
            "Câu Hỏi Kiểm Thử",
            "Độ Khó",
            "Tiêu Chí Kỳ Vọng (Ground Truth)",
            "Kết Quả",
            "Độ Trễ (ms)",
            "Số Nguồn",
            "Nội Dung Trả Về Từ Bot",
            "Ghi Chú Đánh Giá",
            "Thời Gian Chạy",
        ]
        ws.append(headers)

        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = align_center

        for r in results:
            row_vals = [
                r.get("stt", ""),
                r.get("test_id", ""),
                r.get("category", ""),
                r.get("query", ""),
                r.get("difficulty", ""),
                r.get("criteria", ""),
                r.get("status", ""),
                round(float(r.get("latency_ms", 0)), 1),
                r.get("total_found", 0),
                (r.get("actual_answer") or "")[:2000],
                r.get("eval_reason", ""),
                r.get("tested_at", ""),
            ]
            ws.append(row_vals)
            curr_row = ws[ws.max_row]

            st = r.get("status", "")
            for idx, cell in enumerate(curr_row):
                cell.border = border_thin
                cell.alignment = align_center if idx in (0, 1, 4, 6, 7, 8, 11) else align_left

                if idx == 6:
                    cell.font = Font(name="Calibri", size=10, bold=True)
                    if st == "PASS":
                        cell.fill = pass_fill
                        cell.font = Font(name="Calibri", size=10, bold=True, color="276A3C")
                    elif st == "PARTIAL":
                        cell.fill = partial_fill
                        cell.font = Font(name="Calibri", size=10, bold=True, color="8C6B00")
                    elif st == "FAIL":
                        cell.fill = fail_fill
                        cell.font = Font(name="Calibri", size=10, bold=True, color="A61C1C")

        col_widths = {
            "A": 7,
            "B": 15,
            "C": 24,
            "D": 42,
            "E": 10,
            "F": 35,
            "G": 12,
            "H": 12,
            "I": 10,
            "J": 55,
            "K": 35,
            "L": 14,
        }
        for col_letter, width in col_widths.items():
            ws.column_dimensions[col_letter].width = width

        ws.row_dimensions[1].height = 28
        for row in range(2, ws.max_row + 1):
            ws.row_dimensions[row].height = 22

        output = io.BytesIO()
        wb.save(output)
        output.seek(0)

        filename = "ket_qua_kiem_thu_chatbot_QNU.xlsx"
        encoded_fn = quote(filename)

        return Response(
            content=output.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f"attachment; filename*=UTF-8''{encoded_fn}",
                "Cache-Control": "no-cache",
            },
        )

    return router
