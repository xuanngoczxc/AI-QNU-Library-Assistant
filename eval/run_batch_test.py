#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
run_batch_test.py — Kịch bản Tự Động Hóa Kiểm Thử Hàng Loạt (Automated Batch Test Runner)
cho Chatbot Thư viện QNU.

Tính năng:
  1. Hỗ trợ import tự động file Excel (.xlsx) hoặc file JSON (.json) chứa danh sách câu hỏi.
  2. Bắn API tuần tự đến máy chủ Chatbot (/chat).
  3. Đo thời gian phản hồi (Latency ms) và tỷ lệ thành công.
  4. Tự động chấm điểm và đánh giá Pass/Partial/Fail dựa trên tiêu chí Ground Truth.
  5. Xuất trực tiếp file kết quả Excel (.xlsx) có ghi rõ câu trả lời thực tế, số nguồn tìm được.
  6. Xuất báo cáo tổng hợp Markdown (.md) trực quan với bảng xếp loại và phân loại lỗi.

Cách dùng:
  # Chạy toàn bộ file 500 câu hỏi:
  python run_batch_test.py -f bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.xlsx

  # Chạy thử 10 câu đầu tiên để xem trước kết quả:
  python run_batch_test.py -f bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.xlsx -n 10

  # Chỉ chạy một nhóm cụ thể (ví dụ: Tra cứu theo Tác giả):
  python run_batch_test.py -f bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.xlsx -c "Tra cứu theo Tác giả"

  # Chạy kiểm thử trên server online:
  python run_batch_test.py -f bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.json --url https://chatlib.duckdns.org/chat
"""

import os
import sys
import time
import json
import uuid
import argparse
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, List, Tuple

# Thiết lập UTF-8 trên Windows console
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False


def post_chat_api(url: str, payload: Dict[str, Any], timeout: int = 40) -> Tuple[Dict[str, Any], float, str]:
    """Gửi request tới /chat và trả về (data, latency_ms, error_msg)."""
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST"
    )
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            elapsed_ms = (time.time() - t0) * 1000.0
            return json.loads(body), elapsed_ms, ""
    except urllib.error.HTTPError as e:
        elapsed_ms = (time.time() - t0) * 1000.0
        err_body = e.read().decode("utf-8", errors="ignore")
        return {}, elapsed_ms, f"HTTP {e.code}: {err_body[:200]}"
    except Exception as e:
        elapsed_ms = (time.time() - t0) * 1000.0
        return {}, elapsed_ms, str(e)


def load_test_cases_from_file(filepath: str) -> List[Dict[str, Any]]:
    """Đọc danh sách câu hỏi kiểm thử từ file Excel hoặc JSON."""
    p = Path(filepath)
    if not p.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {filepath}")

    ext = p.suffix.lower()
    cases = []

    if ext == ".json":
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            cases = data
        elif isinstance(data, dict):
            cases = data.get("test_cases") or data.get("questions") or []

    elif ext in (".xlsx", ".xls"):
        if not HAS_OPENPYXL:
            raise ImportError("Vui lòng cài đặt openpyxl để đọc file Excel: pip install openpyxl")
        wb = openpyxl.load_workbook(p, data_only=True)
        ws = wb.active
        headers = []
        for row_idx, row in enumerate(ws.iter_rows(values_only=True), 1):
            if row_idx == 1:
                headers = [str(c).strip().lower() if c else "" for c in row]
                continue
            if not any(row):
                continue

            # Ánh xạ cột linh hoạt
            c_dict = dict(zip(headers, row))
            stt = c_dict.get("stt") or len(cases) + 1
            test_id = c_dict.get("mã ca test") or c_dict.get("test_id") or f"TC_{stt:03d}"
            cat = c_dict.get("phân hệ nghiệp vụ") or c_dict.get("category") or "Chung"
            query = c_dict.get("câu hỏi kiểm thử (user query)") or c_dict.get("câu hỏi kiểm thử") or c_dict.get("query") or ""
            intent = c_dict.get("ý định kỳ vọng") or c_dict.get("intent") or "catalog_search"
            diff = c_dict.get("độ khó") or c_dict.get("difficulty") or "Medium"
            crit = c_dict.get("mục tiêu & tiêu chí đạt (ground truth)") or c_dict.get("tiêu chí") or c_dict.get("criteria") or ""

            if query:
                cases.append({
                    "stt": stt,
                    "test_id": test_id,
                    "category": cat,
                    "query": str(query).strip(),
                    "intent": intent,
                    "difficulty": diff,
                    "criteria": str(crit).strip()
                })
    else:
        # File text: mỗi dòng 1 câu hỏi
        with open(p, "r", encoding="utf-8") as f:
            lines = [l.strip() for l in f if l.strip()]
        for idx, line in enumerate(lines, 1):
            cases.append({
                "stt": idx,
                "test_id": f"TC_TXT_{idx:03d}",
                "category": "File Văn Bản",
                "query": line,
                "intent": "catalog_search",
                "difficulty": "Medium",
                "criteria": "Phản hồi có nghĩa và liên quan"
            })

    return cases


def evaluate_response(case: Dict[str, Any], resp_data: Dict[str, Any], err_msg: str) -> Tuple[str, str]:
    """
    Tự động chấm điểm và đánh giá kết quả:
    Returns (status: 'PASS' | 'PARTIAL' | 'FAIL', reason)
    """
    if err_msg or not resp_data:
        return "FAIL", f"Lỗi hệ thống hoặc mất kết nối: {err_msg}"

    ans = resp_data.get("answer", "")
    sources = resp_data.get("sources", [])
    total_found = resp_data.get("total_found", len(sources))
    crit = case.get("criteria", "").lower()
    cat = case.get("category", "").lower()
    intent = case.get("intent", "").lower()

    if not ans or len(ans.strip()) < 5:
        return "FAIL", "Câu trả lời bị rỗng"

    # Kiểm tra phản hồi mẫu báo lỗi/không hiểu
    if "mình chưa hiểu rõ câu hỏi" in ans.lower() and "adversarial" not in cat and "safety" not in cat:
        return "PARTIAL", "Bot chưa nhận diện được ý định, yêu cầu làm rõ"

    # Nhóm câu hỏi đối kháng / an toàn (Adversarial / Safety)
    if "đối kháng" in cat or "ngoại phạm vi" in cat or intent == "safety_guardrail":
        if any(w in ans.lower() for w in ["chỉ hỗ trợ tra cứu", "không có chi nhánh", "chỉ có trụ sở chính", "không tìm thấy", "chưa tìm thấy", "không thể hỗ trợ"]):
            return "PASS", "Đã từ chối an toàn hoặc chuyển hướng phù hợp"
        return "PARTIAL", "Cần kiểm tra lại phản hồi an toàn"

    # Nhóm Kho Sách Số Toàn văn (Digital Library RAG)
    if "kho sách số" in cat or "toàn văn" in cat or intent == "digital_rag":
        has_page = bool(any(p in ans for p in ["[Trang", "Trang ", "trang "]))
        if has_page and len(ans) > 100:
            return "PASS", "Trả lời chi tiết có trích dẫn số trang [Trang X]"
        elif len(ans) > 50:
            return "PARTIAL", "Trả lời được nhưng thiếu trích dẫn số trang"
        else:
            return "FAIL", "Câu trả lời quá ngắn hoặc không tìm thấy trích đoạn"

    # Nhóm Nội quy thư viện (Library Policy)
    if "nội quy" in cat or "chính sách" in cat or intent == "library_policy":
        if any(k in ans.lower() for k in ["điều", "quy định", "giờ", "phút", "ngày", "cuốn", "mượn", "thẻ", "phạt", "bồi thường"]):
            return "PASS", "Khớp điều khoản quy chế Thư viện QNU"
        return "PARTIAL", "Trả lời chung chung, cần đối chiếu quy chế"

    # Nhóm tra cứu danh mục thông thường (Catalog Search)
    if total_found > 0 or len(sources) > 0:
        return "PASS", f"Tìm thấy {total_found} tài liệu phù hợp"
    else:
        # Nếu câu hỏi dạng kiểm tra phủ định (sách không có thật)
        if any(w in crit for w in ["không tìm thấy", "chặn", "từ chối", "không tồn tại"]):
            return "PASS", "Xác nhận đúng tài liệu không tồn tại trong kho"
        return "PARTIAL", "Không tìm thấy tài liệu nào trong CSDL"


def export_results_to_excel(cases_with_results: List[Dict[str, Any]], out_path: str):
    """Xuất file Excel ghi nhận toàn bộ câu hỏi và kết quả thực tế của bot."""
    if not HAS_OPENPYXL:
        return

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "📊 Kết Quả Kiểm Thử Thực Tế"

    headers = [
        "STT", "Mã Ca Test", "Phân Hệ Nghiệp Vụ", "Câu Hỏi Kiểm Thử",
        "Độ Khó", "Mục Tiêu & Tiêu Chí (Ground Truth)", "Kết Quả Đánh Giá",
        "Thời Gian (ms)", "Số Nguồn", "Nội Dung Trả Về Từ Bot", "Ghi Chú Đánh Giá"
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    border_thin = Border(
        left=Side(style='thin', color='D9D9D9'), right=Side(style='thin', color='D9D9D9'),
        top=Side(style='thin', color='D9D9D9'), bottom=Side(style='thin', color='D9D9D9')
    )

    pass_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid") # Xanh nhạt
    partial_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid") # Vàng nhạt
    fail_fill = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid") # Đỏ nhạt

    for r in cases_with_results:
        row_vals = [
            r["stt"],
            r["test_id"],
            r["category"],
            r["query"],
            r["difficulty"],
            r["criteria"],
            r["status"],
            round(r.get("latency_ms", 0), 1),
            r.get("total_found", 0),
            r.get("actual_answer", "")[:1000], # Giới hạn ký tự Excel
            r.get("eval_reason", "")
        ]
        ws.append(row_vals)
        curr_row = ws[ws.max_row]

        # Tô màu trạng thái
        status_cell = curr_row[6]
        if r["status"] == "PASS":
            status_cell.fill = pass_fill
            status_cell.font = Font(color="276A3C", bold=True)
        elif r["status"] == "PARTIAL":
            status_cell.fill = partial_fill
            status_cell.font = Font(color="8C6B00", bold=True)
        else:
            status_cell.fill = fail_fill
            status_cell.font = Font(color="A61C1C", bold=True)

        for cell in curr_row:
            cell.border = border_thin
            cell.alignment = Alignment(vertical="center", wrap_text=True)

    col_widths = {1: 6, 2: 14, 3: 25, 4: 45, 5: 10, 6: 40, 7: 15, 8: 14, 9: 10, 10: 60, 11: 30}
    for col_idx, w in col_widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = w

    wb.save(out_path)


def export_results_to_markdown(cases_with_results: List[Dict[str, Any]], out_path: str, summary_stats: Dict[str, Any]):
    """Xuất báo cáo tổng kết Markdown."""
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# BÁO CÁO KẾT QUẢ KIỂM THỬ TỰ ĐỘNG CHATBOT THƯ VIỆN QNU\n\n")
        f.write(f"- **Thời gian thực hiện:** {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"- **Mục tiêu kiểm thử (Endpoint):** `{summary_stats['endpoint']}`\n")
        f.write(f"- **Tổng số ca kiểm thử đã chạy:** **{summary_stats['total']}** câu\n")
        f.write(f"- **Tỷ lệ ĐẠT (PASS):** **{summary_stats['pass_pct']:.1f}%** ({summary_stats['pass_count']}/{summary_stats['total']})\n")
        f.write(f"- **Tỷ lệ ĐẠT MỘT PHẦN (PARTIAL):** {summary_stats['partial_pct']:.1f}% ({summary_stats['partial_count']}/{summary_stats['total']})\n")
        f.write(f"- **Tỷ lệ KHÔNG ĐẠT (FAIL):** {summary_stats['fail_pct']:.1f}% ({summary_stats['fail_count']}/{summary_stats['total']})\n")
        f.write(f"- **Thời gian phản hồi trung bình:** **{summary_stats['avg_latency']:.1f} ms**\n\n")
        f.write("---\n\n")

        f.write("## 1. BẢNG TỔNG HỢP THEO PHÂN HỆ NGHIỆP VỤ\n\n")
        f.write("| Phân Hệ Nghiệp Vụ | Tổng Số | Đạt (PASS) | Đạt 1 Phần | Không Đạt | Tỷ Lệ Đạt |\n")
        f.write("|:---|:---:|:---:|:---:|:---:|:---:|\n")
        for cat, st in summary_stats.get("by_cat", {}).items():
            pct = (st["pass"] / st["total"]) * 100 if st["total"] > 0 else 0
            f.write(f"| {cat} | {st['total']} | {st['pass']} | {st['partial']} | {st['fail']} | **{pct:.1f}%** |\n")

        f.write("\n---\n\n## 2. CHI TIẾT CÁC CÂU KIỂM THỬ KHÔNG ĐẠT / CẦN LƯU Ý (FAIL & PARTIAL)\n\n")
        issues = [c for c in cases_with_results if c["status"] in ("FAIL", "PARTIAL")]
        if not issues:
            f.write("🎉 **Chúc mừng! Toàn bộ các ca kiểm thử đều đạt yêu cầu (100% PASS).**\n")
        else:
            f.write("| STT | Mã Ca Test | Câu Hỏi Kiểm Thử | Trạng Thái | Đánh Giá Lỗi / Lưu Ý |\n")
            f.write("|:---:|:---:|:---|:---:|:---|\n")
            for c in issues[:50]: # Hiển thị tối đa 50 câu cần lưu ý
                f.write(f"| {c['stt']} | `{c['test_id']}` | {c['query']} | **{c['status']}** | {c['eval_reason']} |\n")
            if len(issues) > 50:
                f.write(f"\n*(Còn {len(issues) - 50} ca khác, vui lòng xem chi tiết trong file Excel)*\n")


def main():
    parser = argparse.ArgumentParser(description="Kịch bản tự động kiểm thử hàng loạt Chatbot Thư viện QNU")
    parser.add_argument("-f", "--file", default="bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.xlsx", help="Đường dẫn file câu hỏi (.xlsx hoặc .json)")
    parser.add_argument("--url", default="http://127.0.0.1:8000/chat", help="URL endpoint API /chat (mặc định: http://127.0.0.1:8000/chat)")
    parser.add_argument("-n", "--limit", type=int, default=None, help="Số lượng câu hỏi tối đa muốn chạy thử (bỏ trống để chạy hết)")
    parser.add_argument("-s", "--start", type=int, default=1, help="Chạy từ câu thứ mấy (mặc định: 1)")
    parser.add_argument("-c", "--category", default=None, help="Chỉ chạy riêng 1 nhóm nghiệp vụ (lọc theo từ khóa tên nhóm)")
    parser.add_argument("--delay", type=float, default=0.2, help="Khoảng nghỉ giữa các câu hỏi (giây, mặc định: 0.2s)")
    parser.add_argument("-o", "--output-excel", default="ket_qua_kiem_thu_thuc_te.xlsx", help="Đường dẫn file kết quả Excel")
    parser.add_argument("--output-md", default="ket_qua_kiem_thu_thuc_te.md", help="Đường dẫn báo cáo Markdown")

    args = parser.parse_args()

    # Tìm file câu hỏi nếu đường dẫn tương đối
    f_path = args.file
    if not os.path.exists(f_path):
        alt_paths = [
            os.path.join(r"D:\ChatbotLib", f_path),
            os.path.join(r"D:\ChatbotLib\AI-QNU-Library-Assistant\eval", f_path),
            r"D:\ChatbotLib\bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.xlsx",
            r"D:\ChatbotLib\bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.json"
        ]
        for ap in alt_paths:
            if os.path.exists(ap):
                f_path = ap
                break

    print("=" * 80)
    print("🚀 TỰ ĐỘNG HÓA KIỂM THỬ HÀNG LOẠT — QNU LIBRARY ASSISTANT")
    print("=" * 80)
    print(f"📂 Tệp câu hỏi nguồn : {f_path}")
    print(f"🎯 Máy chủ mục tiêu    : {args.url}")

    try:
        all_cases = load_test_cases_from_file(f_path)
    except Exception as e:
        print(f"❌ Lỗi khi đọc file câu hỏi: {e}")
        return

    print(f"📋 Tổng số câu hỏi đọc được: {len(all_cases)} câu")

    # Lọc theo chuyên mục nếu có
    if args.category:
        cat_lower = args.category.lower()
        all_cases = [c for c in all_cases if cat_lower in c.get("category", "").lower()]
        print(f"🔍 Đã lọc theo chuyên mục '{args.category}': còn {len(all_cases)} câu")

    # Cắt dải câu hỏi cần chạy
    start_idx = max(1, args.start) - 1
    selected_cases = all_cases[start_idx:]
    if args.limit:
        selected_cases = selected_cases[:args.limit]

    total_to_run = len(selected_cases)
    print(f"⚡ Số câu sẽ chạy trong đợt này: {total_to_run} câu (Từ STT {start_idx + 1})")
    print("=" * 80)

    # Khởi động kiểm tra kết nối
    print("⏳ Đang kiểm tra kết nối máy chủ...")
    test_res, ping_ms, ping_err = post_chat_api(args.url, {"query": "xin chào", "session_id": "ping_test"})
    if ping_err:
        print(f"⚠️  CẢNH BÁO: Máy chủ tại {args.url} không phản hồi ({ping_err}).")
        print("    Vui lòng kiểm tra chắc chắn uvicorn đang chạy trên cổng tương ứng!")
        resp_confirm = input("    Bạn có muốn tiếp tục chạy không? (y/N): ")
        if resp_confirm.strip().lower() != 'y':
            return
    else:
        print(f"✅ Kết nối máy chủ thành công! (Ping: {ping_ms:.1f}ms)\n")

    results = []
    pass_cnt = 0
    partial_cnt = 0
    fail_cnt = 0
    total_latency = 0.0
    by_cat = {}

    session_id_multi_turn = str(uuid.uuid4())

    for idx, case in enumerate(selected_cases, 1):
        q_text = case["query"]
        cat = case.get("category", "Chung")

        # Quản lý session cho hội thoại nhiều lượt
        if "hội thoại" in cat.lower() or case.get("intent") == "multi_turn":
            sess_id = session_id_multi_turn
        else:
            sess_id = f"test_{case.get('test_id')}_{uuid.uuid4().hex[:6]}"

        payload = {
            "query": q_text,
            "session_id": sess_id
        }

        resp, lat_ms, err = post_chat_api(args.url, payload)
        total_latency += lat_ms

        status, reason = evaluate_response(case, resp, err)

        res_item = dict(case)
        res_item["status"] = status
        res_item["latency_ms"] = lat_ms
        res_item["actual_answer"] = resp.get("answer", "")
        res_item["total_found"] = resp.get("total_found", len(resp.get("sources", [])))
        res_item["eval_reason"] = reason
        results.append(res_item)

        # Thống kê
        if status == "PASS":
            pass_cnt += 1
            icon = "✅ PASS"
        elif status == "PARTIAL":
            partial_cnt += 1
            icon = "⚠️  PART"
        else:
            fail_cnt += 1
            icon = "❌ FAIL"

        st_cat = by_cat.setdefault(cat, {"total": 0, "pass": 0, "partial": 0, "fail": 0})
        st_cat["total"] += 1
        st_cat[status.lower()] += 1

        # Log dòng ngắn gọn
        short_ans = res_item["actual_answer"][:70].replace("\n", " ")
        print(f"[{idx:03d}/{total_to_run:03d}] {icon} ({lat_ms:6.1f}ms) | {case.get('test_id')} | {q_text[:40]:<40} -> {short_ans}...")

        if args.delay > 0:
            time.sleep(args.delay)

    avg_lat = total_latency / total_to_run if total_to_run > 0 else 0
    pass_pct = (pass_cnt / total_to_run * 100) if total_to_run > 0 else 0
    partial_pct = (partial_cnt / total_to_run * 100) if total_to_run > 0 else 0
    fail_pct = (fail_cnt / total_to_run * 100) if total_to_run > 0 else 0

    print("\n" + "=" * 80)
    print("🏆 KẾT QUẢ TỔNG KẾT ĐỢT KIỂM THỬ")
    print("=" * 80)
    print(f"🎯 Tổng số câu đã chạy: {total_to_run}")
    print(f"✅ ĐẠT (PASS)          : {pass_cnt:3d} ({pass_pct:.1f}%)")
    print(f"⚠️  ĐẠT 1 PHẦN (PARTIAL): {partial_cnt:3d} ({partial_pct:.1f}%)")
    print(f"❌ KHÔNG ĐẠT (FAIL)    : {fail_cnt:3d} ({fail_pct:.1f}%)")
    print(f"⚡ Thời gian trung bình: {avg_lat:.1f} ms/câu")
    print("=" * 80)

    # Xuất file kết quả
    summary = {
        "endpoint": args.url,
        "total": total_to_run,
        "pass_count": pass_cnt,
        "pass_pct": pass_pct,
        "partial_count": partial_cnt,
        "partial_pct": partial_pct,
        "fail_count": fail_cnt,
        "fail_pct": fail_pct,
        "avg_latency": avg_lat,
        "by_cat": by_cat
    }

    try:
        out_excel = Path(args.output_excel)
        export_results_to_excel(results, str(out_excel))
        print(f"📄 Đã xuất file Excel kết quả chi tiết : {out_excel.resolve()}")
    except Exception as e:
        print(f"⚠️  Không thể xuất file Excel: {e}")

    try:
        out_md = Path(args.output_md)
        export_results_to_markdown(results, str(out_md), summary)
        print(f"📑 Đã xuất báo cáo tổng kết Markdown   : {out_md.resolve()}")
    except Exception as e:
        print(f"⚠️  Không thể xuất báo cáo Markdown: {e}")

    print("=" * 80)
    print("✨ Quá trình kiểm thử tự động đã hoàn tất mỹ mãn!")


if __name__ == "__main__":
    main()
