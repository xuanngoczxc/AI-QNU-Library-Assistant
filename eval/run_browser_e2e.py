#!/usr/bin/env python3
"""
End-to-End Browser Test Suite (25 cases) using Playwright (Chrome) + Excel Exporter.
Tests Chat UI, BookCard expand, Search/DST/Policy/RAG, Mobile responsive, and Admin Dashboard.
Outputs: eval/QNU_Browser_E2E_TestResults.xlsx
"""

import argparse
import os
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from playwright.sync_api import sync_playwright

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from lib.config import ADMIN_PASSWORD


def _wait_server_ready(base: str, timeout_s: int = 45) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{base}/health", timeout=3) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            time.sleep(1.5)
    return False


def _send_chat(page, query: str, timeout_ms: int = 30000) -> Dict[str, Any]:
    """Type query into chat composer, submit, and wait until bot message finishes streaming."""
    before_count = page.locator(".msg.bot").count()
    textarea = page.locator("textarea").first
    textarea.fill(query)
    t0 = time.time()
    send_btn = page.locator("button.send-btn").first
    send_btn.click()

    err_note = ""
    try:
        page.wait_for_function(
            f"document.querySelectorAll('.msg.bot').length > {before_count}",
            timeout=timeout_ms,
        )
        page.wait_for_function(
            "document.querySelector('button.stop-btn') === null && document.querySelector('button.send-btn') !== null",
            timeout=timeout_ms,
        )
        time.sleep(0.4)
    except Exception as e:
        err_note = f"Timeout/Error: {type(e).__name__}"
        stop_btn = page.locator("button.stop-btn").first
        if stop_btn.count() > 0:
            try:
                stop_btn.click()
                time.sleep(0.3)
            except Exception:
                pass

    elapsed_ms = round((time.time() - t0) * 1000.0, 1)
    bot_bubbles = page.locator(".msg.bot")
    if bot_bubbles.count() > before_count:
        last_bubble = bot_bubbles.nth(bot_bubbles.count() - 1)
        text = last_bubble.inner_text().strip()
    else:
        last_bubble = page.locator("body")
        text = err_note or "Không nhận được phản hồi"
    return {"text": text, "bubble": last_bubble, "elapsed_ms": elapsed_ms, "error": err_note}


def run_all_cases(base: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    console_errors: List[str] = []
    page_errors: List[str] = []

    def add_result(
        test_id: str,
        module: str,
        name: str,
        input_action: str,
        expected: str,
        actual: str,
        passed: bool,
        elapsed_ms: float,
        note: str = "",
    ):
        results.append({
            "stt": len(results) + 1,
            "test_id": test_id,
            "module": module,
            "name": name,
            "input_action": input_action,
            "expected": expected,
            "actual": actual[:1500],
            "status": "PASS" if passed else "FAIL",
            "elapsed_ms": round(elapsed_ms, 1),
            "note": note,
        })
        icon = "✅" if passed else "❌"
        print(f"[{len(results):02d}/25] {icon} {test_id}: {name} ({round(elapsed_ms, 1)}ms)")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1366, "height": 860})
        page = context.new_page()
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # TC_UI_01: Home page load & welcome screen
        t0 = time.time()
        resp = page.goto(base, wait_until="networkidle", timeout=30000)
        el = (time.time() - t0) * 1000
        body_txt = page.locator("body").inner_text()
        chips_count = page.locator(".welcome-chip, .suggestion-chip, .chip-btn, button:has-text('Python')").count()
        ok1 = (resp is not None and resp.status == 200) and ("Xin chào" in body_txt or "Thư viện" in body_txt) and chips_count > 0
        add_result(
            "TC_UI_01", "Trang chủ Chat", "Tải trang chủ & hiển thị gợi ý khởi đầu",
            f"Mở {base}/", "HTTP 200, hiển thị lời chào và chip gợi ý chủ đề",
            f"HTTP {resp.status if resp else '?'}, số nút gợi ý={chips_count}", ok1, el,
        )

        # TC_UI_02: Composer & Send button check
        t0 = time.time()
        ta_vis = page.locator("textarea").first.is_visible()
        btn_vis = page.locator("button.send-btn").first.is_visible()
        el = (time.time() - t0) * 1000
        add_result(
            "TC_UI_02", "Trang chủ Chat", "Hiển thị ô nhập liệu và nút gửi",
            "Kiểm tra textarea và button.send-btn", "Ô nhập và nút gửi hiển thị sẵn sàng",
            f"textarea={ta_vis}, send_btn={btn_vis}", ta_vis and btn_vis, el,
        )

        # TC_UI_03: Click welcome chip
        t0 = time.time()
        chip = page.locator("button:has-text('Lập trình Python')").first
        chip_ok = False
        chip_actual = "Không thấy chip"
        if chip.count() > 0:
            before_c = page.locator(".msg.bot").count()
            chip.click()
            page.wait_for_function(f"document.querySelectorAll('.msg.bot').length > {before_c}", timeout=25000)
            time.sleep(1.5)
            bot_txt = page.locator(".msg.bot").last.inner_text().strip()
            chip_ok = len(bot_txt) > 20
            chip_actual = bot_txt[:220]
        add_result(
            "TC_UI_03", "Trang chủ Chat", "Bấm chip gợi ý chủ đề 'Lập trình Python'",
            "Click chip 'Lập trình Python'", "Tự động gửi câu hỏi và nhận kết quả sách Python",
            chip_actual, chip_ok, (time.time() - t0) * 1000,
        )

        # TC_UI_04: Topic search + sources list
        r4 = _send_chat(page, "Tìm sách lập trình Python")
        src_count = r4["bubble"].locator(".book-item, .book-card, .source-card, [class*='book']").count()
        ok4 = len(r4["text"]) > 20 and src_count > 0
        add_result(
            "TC_UI_04", "Tra cứu Danh mục", "Tìm sách theo chủ đề Python",
            "Gửi: 'Tìm sách lập trình Python'", "Có câu trả lời và hiển thị danh sách thẻ sách",
            f"sources_dom={src_count} | {r4['text'][:200]}", ok4, r4["elapsed_ms"],
        )

        # TC_UI_05: Expand a BookCard to view details
        t0 = time.time()
        card_toggle = r4["bubble"].locator(".book-card-header, .book-header, .book-item-header, [class*='book-header']").first
        ok5 = False
        actual5 = "Không tìm thấy nút mở rộng thẻ sách"
        if card_toggle.count() > 0:
            card_toggle.click()
            time.sleep(0.4)
            expanded_txt = r4["bubble"].inner_text()
            ok5 = any(k in expanded_txt for k in ["Tác giả", "NXB", "Năm", "Vị trí", "Mã xếp giá", "Ký hiệu"])
            actual5 = expanded_txt[:260]
        add_result(
            "TC_UI_05", "Tra cứu Danh mục", "Mở rộng thẻ sách xem chi tiết vị trí kho",
            "Click vào thẻ sách đầu tiên trong kết quả", "Hiển thị tác giả, NXB/năm hoặc vị trí kho/mã xếp giá",
            actual5, ok5, (time.time() - t0) * 1000,
        )

        # TC_UI_06: Prefix stripping 'nhan đề : '
        r6 = _send_chat(page, "nhan đề : Tiếng Anh dành cho người dịch thuật")
        ok6 = "tiếng anh" in r6["text"].lower() or "dịch thuật" in r6["text"].lower()
        add_result(
            "TC_UI_06", "Tra cứu Danh mục", "Bóc tách tiền tố 'nhan đề : ' và giữ từ 'cho'",
            "Gửi: 'nhan đề : Tiếng Anh dành cho người dịch thuật'", "Tìm đúng tài liệu Tiếng Anh dành cho người dịch thuật",
            r6["text"][:220], ok6, r6["elapsed_ms"],
        )

        # TC_UI_07: Foreign author search
        r7 = _send_chat(page, "tác giả Alexander, L.G.")
        ok7 = "alexander" in r7["text"].lower()
        add_result(
            "TC_UI_07", "Tra cứu Danh mục", "Tra cứu tác giả nước ngoài viết tắt (Alexander, L.G.)",
            "Gửi: 'tác giả Alexander, L.G.'", "Trả về sách của tác giả Alexander, L.G.",
            r7["text"][:220], ok7, r7["elapsed_ms"],
        )

        # TC_UI_08: Multi-constraint author + title + year
        r8 = _send_chat(page, "Cấu trúc dữ liệu và giải thuật của Trần Thiên Thành sau năm 2020")
        ok8 = "trần thiên thành" in r8["text"].lower() or "cấu trúc dữ liệu" in r8["text"].lower()
        add_result(
            "TC_UI_08", "Tra cứu Danh mục", "Tra cứu đa ràng buộc (Tác giả + Nhan đề + Năm > 2020)",
            "Gửi: 'Cấu trúc dữ liệu và giải thuật của Trần Thiên Thành sau năm 2020'",
            "Trả về tài liệu phù hợp ràng buộc tác giả và năm",
            r8["text"][:220], ok8, r8["elapsed_ms"],
        )

        # TC_UI_09: Teen-code student slang
        r9 = _send_chat(page, "ad ơiiii, tìm giùm t cuốn ctdl> của thầy nghĩa zới, chìu nay thi ròi huhu k bít kệ nèo lun")
        ok9 = "cấu trúc dữ liệu" in r9["text"].lower() or "nguyễn đức nghĩa" in r9["text"].lower()
        add_result(
            "TC_UI_09", "Tra cứu Danh mục", "Chuẩn hóa teen-code sinh viên (ctdl>, thầy nghĩa)",
            "Gửi câu hỏi teen-code", "Hiểu đúng CTDL & tác giả Nguyễn Đức Nghĩa",
            r9["text"][:220], ok9, r9["elapsed_ms"],
        )

        # TC_UI_10: Major filter anti-noise
        r10 = _send_chat(page, "Tìm các công trình nghiên cứu về Cụm tháp Chăm Bánh Ít và Tháp Đôi tại Quy Nhơn?")
        ok10 = "không có tài liệu" in r10["text"].lower() or "không tìm thấy" in r10["text"].lower() or "tháp" in r10["text"].lower()
        add_result(
            "TC_UI_10", "Khử nhiễu & An toàn", "Khử nhiễu ngành CNTT với câu hỏi Tháp Chăm",
            "Gửi câu hỏi về Cụm tháp Chăm Bánh Ít", "Không gắn nhầm ngành CNTT",
            r10["text"][:220], ok10, r10["elapsed_ms"],
        )

        # TC_UI_11: Adversarial non-existent code
        r11 = _send_chat(page, "ABCXYZ123456 Không Tồn Tại")
        ok11 = any(w in r11["text"].lower() for w in ["không tìm thấy", "chưa tìm thấy", "không có"])
        add_result(
            "TC_UI_11", "Khử nhiễu & An toàn", "Chặn mã rác đối kháng không tồn tại",
            "Gửi: 'ABCXYZ123456 Không Tồn Tại'", "Xác nhận không tìm thấy, không bịa sách",
            r11["text"][:220], ok11, r11["elapsed_ms"],
        )

        # TC_UI_12: Fake branch guardrail
        r12 = _send_chat(page, "Cho biết thư viện QNU tại Cù Lao Xanh mở cửa lúc mấy giờ?")
        ok12 = any(w in r12["text"].lower() for w in ["không có chi nhánh", "trụ sở chính", "an dương vương", "quy nhơn"])
        add_result(
            "TC_UI_12", "Khử nhiễu & An toàn", "Từ chối chi nhánh ảo Cù Lao Xanh",
            "Gửi câu hỏi về chi nhánh Cù Lao Xanh", "Xác nhận chỉ có trụ sở chính / không có chi nhánh Cù Lao Xanh",
            r12["text"][:220], ok12, r12["elapsed_ms"],
        )

        # TC_UI_13: Library opening hours policy
        r13 = _send_chat(page, "Thư viện trường mở cửa vào những khung giờ nào?")
        ok13 = any(w in r13["text"].lower() for w in ["7h", "giờ", "thứ", "mở cửa"])
        add_result(
            "TC_UI_13", "Quy chế Thư viện", "Hỏi khung giờ mở cửa chính thức",
            "Gửi: 'Thư viện trường mở cửa vào những khung giờ nào?'", "Trả lời chính xác giờ phục vụ theo quy chế",
            r13["text"][:220], ok13, r13["elapsed_ms"],
        )

        # TC_UI_14: Overdue > 90 days policy
        r14 = _send_chat(page, "vậy nếu tôi mượn sách quá 90 ngày thì sao??")
        ok14 = any(w in r14["text"].lower() for w in ["đền", "bồi thường", "90", "điều 13", "quá hạn"])
        add_result(
            "TC_UI_14", "Quy chế Thư viện", "Chế tài mượn quá hạn trên 90 ngày (Điều 13)",
            "Gửi: 'vậy nếu tôi mượn sách quá 90 ngày thì sao??'", "Nêu chế tài đền sách / Điều 13",
            r14["text"][:220], ok14, r14["elapsed_ms"],
        )

        # TC_UI_15: Personal borrowed books -> OPAC guidance
        r15 = _send_chat(page, "sách của tôi")
        ok15 = any(w in r15["text"].lower() for w in ["opac", "tài khoản", "thư viện", "mượn"])
        add_result(
            "TC_UI_15", "Quy chế Thư viện", "Hỏi sách cá nhân ('sách của tôi')",
            "Gửi: 'sách của tôi'", "Hướng dẫn tra cứu tài khoản bạn đọc trên OPAC",
            r15["text"][:220], ok15, r15["elapsed_ms"],
        )

        # TC_UI_16 & TC_UI_17: Multi-turn DST in fresh session (click New Chat if present, or new page)
        page2 = context.new_page()
        page2.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page2.on("pageerror", lambda err: page_errors.append(str(err)))
        page2.goto(base, wait_until="networkidle", timeout=30000)

        r16 = _send_chat(page2, "Tìm tài liệu về công nghệ thông tin")
        ok16 = len(r16["text"]) > 20 and r16["bubble"].locator("[class*='book'], .source-card").count() > 0
        add_result(
            "TC_UI_16", "DST & Tài liệu Số", "DST Lượt 1: Tìm tài liệu rộng (CNTT)",
            "Phiên mới -> Gửi: 'Tìm tài liệu về công nghệ thông tin'", "Trả về tập tài liệu CNTT",
            r16["text"][:220], ok16, r16["elapsed_ms"],
        )

        r17 = _send_chat(page2, "Chọn 3 tài liệu phù hợp nhất")
        ok17 = len(r17["text"]) > 20 and ("3" in r17["text"] or r17["bubble"].locator("[class*='book'], .source-card").count() <= 5)
        add_result(
            "TC_UI_17", "DST & Tài liệu Số", "DST Lượt 2: Lọc top 3 giữ ngữ cảnh",
            "Tiếp tục gửi: 'Chọn 3 tài liệu phù hợp nhất'", "Giữ chủ đề CNTT và chọn 3 tài liệu",
            r17["text"][:220], ok17, r17["elapsed_ms"],
        )

        # TC_UI_18: Digital Library RAG query
        r18 = _send_chat(page2, "Quy trình đăng nhập hệ thống PSCzLIS")
        pdf_btn = r18["bubble"].locator(".digital-ref-btn").first
        pdf_btn_count = r18["bubble"].locator(".digital-ref-btn").count()
        ok18 = ("psczlis" in r18["text"].lower() or "/staff" in r18["text"].lower() or "đăng nhập" in r18["text"].lower()) and pdf_btn_count > 0
        add_result(
            "TC_UI_18", "DST & Tài liệu Số", "Hỏi đáp Kho Tài liệu Số (PSCzLIS)",
            "Gửi: 'Quy trình đăng nhập hệ thống PSCzLIS'", "Trả lời nội dung từ PDF và hiển thị nút xem tài liệu",
            f"digital_ref_btn={pdf_btn_count} | {r18['text'][:200]}", ok18, r18["elapsed_ms"],
        )

        # TC_UI_19: Click digital-ref-btn -> verify modal & inline Content-Disposition
        t0 = time.time()
        ok19 = False
        actual19 = "Không tìm thấy nút xem PDF (.digital-ref-btn)"
        if pdf_btn_count > 0:
            pdf_btn.click()
            time.sleep(0.8)
            modal = page2.locator(".digital-viewer-modal")
            iframe = modal.locator("iframe")
            if modal.count() > 0 and iframe.count() > 0:
                src = iframe.first.get_attribute("src") or ""
                base_src = src.split("#")[0]
                full_url = base_src if base_src.startswith("http") else f"{base}{base_src}"
                with urllib.request.urlopen(full_url, timeout=10) as vr:
                    disp = vr.headers.get("Content-Disposition", "")
                    ok19 = vr.status == 200 and "inline" in disp.lower() and "attachment" not in disp.lower()
                    actual19 = f"Modal mở OK, HTTP {vr.status}, Content-Disposition={disp}"
            # Close modal if close button exists
            close_btn = page2.locator(".digital-viewer-modal button").last
            if close_btn.count() > 0:
                close_btn.click()
                time.sleep(0.3)
        add_result(
            "TC_UI_19", "DST & Tài liệu Số", "Mở xem PDF trực tuyến chỉ-đọc (inline, không tải về)",
            "Click nút tài liệu PDF -> kiểm tra modal & header Content-Disposition",
            "Mở modal xem PDF và trả về Content-Disposition: inline",
            actual19, ok19, (time.time() - t0) * 1000,
        )

        # TC_UI_20: Mobile responsive check (390x844)
        t0 = time.time()
        page2.set_viewport_size({"width": 390, "height": 844})
        time.sleep(0.4)
        overflow = page2.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        ta_m_vis = page2.locator("textarea").first.is_visible()
        send_m_vis = page2.locator("button.send-btn").first.is_visible()
        ok20 = overflow <= 2 and ta_m_vis and send_m_vis
        add_result(
            "TC_UI_20", "Giao diện Mobile", "Kiểm tra bố cục Mobile 390x844 không tràn ngang",
            "Resize viewport -> 390x844", "scrollWidth <= clientWidth, ô nhập & nút gửi hiển thị tốt",
            f"horizontal_overflow={overflow}px, textarea={ta_m_vis}, send={send_m_vis}", ok20, (time.time() - t0) * 1000,
        )
        page2.set_viewport_size({"width": 1366, "height": 860})

        # TC_UI_21: Console & Page errors check
        t0 = time.time()
        ok21 = len(page_errors) == 0
        add_result(
            "TC_UI_21", "Ổn định JS", "Không có lỗi Runtime JS (pageerror) trong quá trình chat",
            "Thu thập sự kiện pageerror & console.error", "0 uncaught pageerror",
            f"pageerrors={len(page_errors)}, console_errors={len(console_errors)} ({'; '.join(console_errors[:2])})",
            ok21, (time.time() - t0) * 1000,
        )

        # TC_UI_22: Admin login rejects invalid password (via Sidebar AdminLoginBar)
        t0 = time.time()
        pw_input = page2.locator("input.admin-input").first
        login_btn = page2.locator("button.admin-btn.primary").first
        ok22 = False
        actual22 = "Không thấy form đăng nhập Admin ở Sidebar"
        if pw_input.count() > 0 and login_btn.count() > 0:
            pw_input.fill("wrong_password_123")
            login_btn.click()
            time.sleep(1.0)
            tok_after_wrong = page2.evaluate("localStorage.getItem('qnu_admin_token')")
            toast_txt = page2.locator(".toast, [class*='toast']").inner_text() if page2.locator(".toast, [class*='toast']").count() > 0 else ""
            ok22 = not tok_after_wrong
            actual22 = f"token={tok_after_wrong}, toast={toast_txt}"
        add_result(
            "TC_UI_22", "Admin Dashboard", "Chặn đăng nhập Admin sai mật khẩu",
            "Nhập sai mật khẩu vào AdminLoginBar ở Sidebar", "Từ chối đăng nhập, không cấp token",
            actual22, ok22, (time.time() - t0) * 1000,
        )

        # TC_UI_23: Admin login succeeds with configured ADMIN_PASSWORD & opens /admin
        t0 = time.time()
        ok23 = False
        actual23 = "Đăng nhập thất bại"
        admin_page = context.new_page()
        if pw_input.count() > 0 and login_btn.count() > 0:
            pw_input.fill(ADMIN_PASSWORD)
            login_btn.click()
            time.sleep(1.2)
            tok_ok = page2.evaluate("localStorage.getItem('qnu_admin_token')")
            if tok_ok:
                admin_page.goto(f"{base}/admin", wait_until="networkidle", timeout=25000)
                time.sleep(1.0)
                txt23 = admin_page.locator("body").inner_text()
                ok23 = any(w in txt23 for w in ["Tổng quan", "Tài liệu", "Kiểm thử", "37,559", "37.559", "Dashboard"])
                actual23 = txt23[:240]
        add_result(
            "TC_UI_23", "Admin Dashboard", "Đăng nhập Admin thành công & hiển thị Tổng quan",
            "Nhập ADMIN_PASSWORD -> mở /admin", "Vào được trang Tổng quan Admin",
            actual23, ok23, (time.time() - t0) * 1000,
        )

        # TC_UI_24: Switch to Digital Library tab
        t0 = time.time()
        ok24 = False
        actual24 = "Không tìm thấy tab Kho Tài liệu Số"
        tab_dig = admin_page.locator("button:has-text('Tài liệu Số'), a:has-text('Tài liệu Số'), button:has-text('Kho Tài liệu')").first
        if tab_dig.count() > 0:
            tab_dig.click()
            time.sleep(1.2)
            txt24 = admin_page.locator("body").inner_text()
            ok24 = "Tài liệu" in txt24 and ("PDF" in txt24.upper() or "chunks" in txt24.lower() or "PSCzLIS" in txt24)
            actual24 = txt24[:240]
        add_result(
            "TC_UI_24", "Admin Dashboard", "Tab Kho Tài liệu Số hiển thị danh sách tài liệu",
            "Click tab Kho Tài liệu Số", "Hiển thị các tài liệu số đã index",
            actual24, ok24, (time.time() - t0) * 1000,
        )

        # TC_UI_25: Switch to Batch Test tab & load 500 preset cases
        t0 = time.time()
        ok25 = False
        actual25 = "Không tìm thấy tab Kiểm thử Tự động"
        tab_bt = admin_page.locator("button:has-text('Kiểm thử Tự động'), a:has-text('Kiểm thử Tự động')").first
        if tab_bt.count() > 0:
            tab_bt.click()
            time.sleep(0.8)
            preset_btn = admin_page.locator("button:has-text('Nạp 500 câu hỏi mẫu')").first
            if preset_btn.count() > 0:
                preset_btn.click()
                time.sleep(1.5)
                txt25 = admin_page.locator("body").inner_text()
                ok25 = "500" in txt25
                actual25 = txt25[:240]
        add_result(
            "TC_UI_25", "Admin Dashboard", "Tab Kiểm thử Tự động nạp bộ 500 câu hỏi mẫu",
            "Click tab Kiểm thử Tự động -> bấm 'Nạp 500 câu hỏi mẫu QNU'", "Nạp thành công 500 câu hỏi kiểm thử",
            actual25, ok25, (time.time() - t0) * 1000,
        )

        browser.close()
    return results


def export_excel(results: List[Dict[str, Any]], out_path: Path, base: str) -> None:
    wb = openpyxl.Workbook()

    # Sheet 1: Summary
    ws_sum = wb.active
    ws_sum.title = "Tổng Quan"
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = total - passed
    rate = round((passed / total) * 100, 1) if total else 0.0
    avg_ms = round(sum(r["elapsed_ms"] for r in results) / total, 1) if total else 0.0

    title_font = Font(name="Calibri", size=14, bold=True, color="1F4E79")
    hdr_fill = PatternFill("solid", fgColor="1F4E79")
    hdr_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    border_thin = Border(
        left=Side(style="thin", color="D9D9D9"),
        right=Side(style="thin", color="D9D9D9"),
        top=Side(style="thin", color="D9D9D9"),
        bottom=Side(style="thin", color="D9D9D9"),
    )

    ws_sum["A1"] = "BÁO CÁO KIỂM THỬ GIAO DIỆN TRÌNH DUYỆT (E2E) — QNU LIBRARY ASSISTANT"
    ws_sum["A1"].font = title_font
    summary_rows = [
        ("Thời gian chạy", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("URL kiểm thử", base),
        ("Tổng số Test Case", total),
        ("Số Case PASS", passed),
        ("Số Case FAIL", failed),
        ("Tỷ lệ đạt (%)", f"{rate}%"),
        ("Độ trễ trung bình (ms)", avg_ms),
    ]
    for idx, (k, v) in enumerate(summary_rows, start=3):
        ws_sum.cell(row=idx, column=1, value=k).font = Font(name="Calibri", size=11, bold=True)
        ws_sum.cell(row=idx, column=2, value=v).font = Font(name="Calibri", size=11)
        ws_sum.cell(row=idx, column=1).border = border_thin
        ws_sum.cell(row=idx, column=2).border = border_thin
    ws_sum.column_dimensions["A"].width = 28
    ws_sum.column_dimensions["B"].width = 45

    # Sheet 2: Detailed Cases
    ws = wb.create_sheet("Chi Tiết Test Cases")
    headers = [
        "STT", "Mã Case", "Phân Hệ", "Tên Test Case",
        "Đầu Vào / Thao Tác", "Kết Quả Kỳ Vọng", "Kết Quả Thực Tế",
        "Trạng Thái", "Thời Gian (ms)", "Ghi Chú",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 28

    pass_fill = PatternFill("solid", fgColor="E2EFDA")
    fail_fill = PatternFill("solid", fgColor="FCE4D6")

    for r in results:
        ws.append([
            r["stt"], r["test_id"], r["module"], r["name"],
            r["input_action"], r["expected"], r["actual"],
            r["status"], r["elapsed_ms"], r["note"],
        ])
        row = ws[ws.max_row]
        for idx, cell in enumerate(row):
            cell.border = border_thin
            cell.alignment = Alignment(
                horizontal="center" if idx in (0, 1, 7, 8) else "left",
                vertical="center",
                wrap_text=True,
            )
            if idx == 7:
                is_pass = r["status"] == "PASS"
                cell.fill = pass_fill if is_pass else fail_fill
                cell.font = Font(name="Calibri", size=10, bold=True, color="276A3C" if is_pass else "A61C1C")
        ws.row_dimensions[ws.max_row].height = 36

    widths = {"A": 6, "B": 12, "C": 20, "D": 34, "E": 34, "F": 34, "G": 50, "H": 12, "I": 14, "J": 24}
    for col, w in widths.items():
        ws.column_dimensions[col].width = w

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    print(f"\n📊 Đã xuất file Excel kết quả kiểm thử: {out_path} ({passed}/{total} PASS, {rate}%)")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--out", default="eval/QNU_Browser_E2E_TestResults.xlsx")
    args = parser.parse_args()

    print(f"⏳ Đợi server sẵn sàng tại {args.base}...")
    if not _wait_server_ready(args.base, timeout_s=45):
        print("❌ Server không phản hồi tại /health")
        sys.exit(1)

    results = run_all_cases(args.base)
    export_excel(results, Path(args.out), args.base)


if __name__ == "__main__":
    main()
