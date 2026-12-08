# BÁO CÁO KẾT QUẢ KIỂM THỬ TỰ ĐỘNG CHATBOT THƯ VIỆN QNU

- **Thời gian thực hiện:** 2026-12-07 11:10:58
- **Mục tiêu kiểm thử (Endpoint):** `http://127.0.0.1:8005/chat`
- **Tổng số ca kiểm thử đã chạy:** **500** câu
- **Tỷ lệ ĐẠT (PASS):** **67.0%** (335/500)
- **Tỷ lệ ĐẠT MỘT PHẦN (PARTIAL):** 31.2% (156/500)
- **Tỷ lệ KHÔNG ĐẠT (FAIL):** 1.8% (9/500)
- **Thời gian phản hồi trung bình:** **2699.1 ms**

---

## 1. BẢNG TỔNG HỢP THEO PHÂN HỆ NGHIỆP VỤ

| Phân Hệ Nghiệp Vụ | Tổng Số | Đạt (PASS) | Đạt 1 Phần | Không Đạt | Tỷ Lệ Đạt |
|:---|:---:|:---:|:---:|:---:|:---:|
| Tra cứu Nhan đề & Tên sách | 45 | 37 | 5 | 3 | **82.2%** |
| Tra cứu theo Tác giả | 40 | 24 | 16 | 0 | **60.0%** |
| Lọc theo Ngành học & Khoa | 45 | 44 | 1 | 0 | **97.8%** |
| Lọc theo Loại hình tài liệu | 35 | 31 | 4 | 0 | **88.6%** |
| Tra cứu Đa điều kiện phức hợp | 45 | 35 | 10 | 0 | **77.8%** |
| Lọc theo Thời gian & Năm xuất bản | 35 | 30 | 5 | 0 | **85.7%** |
| Vị trí lưu trữ & Tồn kho | 35 | 26 | 9 | 0 | **74.3%** |
| Tra cứu theo Mã định danh | 25 | 8 | 17 | 0 | **32.0%** |
| Hỏi đáp Nội dung Kho Sách Số Toàn văn | 45 | 0 | 41 | 4 | **0.0%** |
| Gợi ý tài liệu chéo từ đoạn trích | 25 | 19 | 4 | 2 | **76.0%** |
| Nội quy & Chính sách Thư viện | 45 | 24 | 21 | 0 | **53.3%** |
| Ngôn ngữ tự nhiên & Teencode sinh viên | 30 | 19 | 11 | 0 | **63.3%** |
| Hội thoại nhiều lượt giữ ngữ cảnh DST | 30 | 23 | 7 | 0 | **76.7%** |
| Tư vấn học thuật & Lộ trình đọc | 10 | 9 | 1 | 0 | **90.0%** |
| Đối kháng, Ngoài phạm vi & Giới hạn an toàn | 10 | 6 | 4 | 0 | **60.0%** |

---

## 2. CHI TIẾT CÁC CÂU KIỂM THỬ KHÔNG ĐẠT / CẦN LƯU Ý (FAIL & PARTIAL)

| STT | Mã Ca Test | Câu Hỏi Kiểm Thử | Trạng Thái | Đánh Giá Lỗi / Lưu Ý |
|:---:|:---:|:---|:---:|:---|
| 6 | `TC_TITLE_006` | Có sách Mạng máy tính của Tanenbaum không? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 20 | `TC_TITLE_020` | Tìm giáo trình Lịch sử Đảng Cộng sản Việt Nam | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 28 | `TC_TITLE_028` | Tìm giáo trình Tiếng Anh chuyên ngành CNTT | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 30 | `TC_TITLE_030` | Thư viện có sách Học máy (Machine Learning) không? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 33 | `TC_TITLE_033` | Cho mình cuốn Quản trị nguồn nhân lực | **FAIL** | Lỗi hệ thống hoặc mất kết nối: timed out |
| 35 | `TC_TITLE_035` | Nhan đề chính Chẩn đoán X quang lâm sàng | **FAIL** | Lỗi hệ thống hoặc mất kết nối: timed out |
| 38 | `TC_TITLE_038` | tìm cuốn sách có chữ 'Cánh diều' trong tên | **FAIL** | Lỗi hệ thống hoặc mất kết nối: timed out |
| 42 | `TC_TITLE_042` | sach lap trinh c++ cho nguoi moi | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 46 | `TC_AUTH_046` | Tìm sách của tác giả Nguyễn Nhật Ánh | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 49 | `TC_AUTH_049` | Sách của tác giả Lê Xuân Vinh gồm những cuốn nào? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 56 | `TC_AUTH_056` | Tìm các đầu sách của tác giả Nguyễn Đăng Hưng | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 57 | `TC_AUTH_057` | Sách của tác giả Phạm Văn Đồng có ở thư viện không? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 58 | `TC_AUTH_058` | Tìm tác phẩm của nhà văn Nam Cao | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 67 | `TC_AUTH_067` | Tìm sách của tác giả Philip Kotler về marketing | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 70 | `TC_AUTH_070` | sách của hiển | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 71 | `TC_AUTH_071` | sách của nam | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 72 | `TC_AUTH_072` | sách của bình | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 74 | `TC_AUTH_074` | sách của cô lan | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 77 | `TC_AUTH_077` | Có sách dịch nào của dịch giả Nguyễn Hiến Lê không? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 78 | `TC_AUTH_078` | Tìm sách của tác giả David A. Patterson | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 79 | `TC_AUTH_079` | Sách của tác giả Donald Knuth về nghệ thuật lập trình | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 82 | `TC_AUTH_082` | Tìm sách của tác giả Đặng Vũ Hoạt về Giáo dục học | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 84 | `TC_AUTH_084` | Tìm sách của tác giả John C. Hull về tài chính phái sinh | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 85 | `TC_AUTH_085` | Sách của tác giả Stephen P. Robbins về Hành vi tổ chức | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 88 | `TC_MAJ_088` | Tìm sách ngành Kỹ thuật phần mềm | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 138 | `TC_TYPE_138` | Tìm luận văn về Sư phạm Toán | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 142 | `TC_TYPE_142` | Tìm luận án về Sư phạm Toán | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 162 | `TC_TYPE_162` | Cho tôi xem các luận văn và đề tài nghiên cứu khoa học ngành Môi trường | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 164 | `TC_TYPE_164` | Thư viện có những loại tài liệu nào? Cho tôi xem thống kê tổng quan | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 171 | `TC_CONS_171` | Sách tham khảo Tâm lý học lứa tuổi xuất bản năm 2022 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 172 | `TC_CONS_172` | Đề tài nghiên cứu khoa học ngành Sư phạm Toán năm 2023 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 173 | `TC_CONS_173` | Sách của Nguyễn Nhật Ánh ở Phòng Đọc Mở 3 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 176 | `TC_CONS_176` | Sách của tác giả Hồ Chí Minh xuất bản năm 2025 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 177 | `TC_CONS_177` | Giáo trình của tác giả Hoàng Phê về Từ điển tiếng Việt | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 180 | `TC_CONS_180` | Sách tham khảo Lịch sử Việt Nam trước năm 2010 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 182 | `TC_CONS_182` | Sách lập trình Python bằng tiếng Anh mới nhất | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 204 | `TC_CONS_204` | Giáo trình Xã hội học đại cương xuất bản năm 2021 tại Phòng Đọc Mở 4 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 208 | `TC_CONS_208` | Sách tâm lý học giao tiếp của tác giả Dale Carnegie bản dịch tiếng Việt | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 210 | `TC_CONS_210` | Sách chuyên khảo Lịch sử phong trào Tây Sơn xuất bản trước năm 2000 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 214 | `TC_YEAR_214` | Có sách nào về Lập trình Python xuất bản năm 2024 không? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 221 | `TC_YEAR_221` | Có sách Lịch sử Việt Nam nào xuất bản trước năm 1990 không? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 224 | `TC_YEAR_224` | Sách mới nhất của tác giả Nguyễn Nhật Ánh | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 238 | `TC_YEAR_238` | Các sách Triết học xuất bản từ 2015 đến 2020 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 241 | `TC_YEAR_241` | Tài liệu NCKH năm 2022 | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 251 | `TC_ROOM_251` | Sách 'Đại số tuyến tính' còn bao nhiêu cuốn trên giá? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 252 | `TC_ROOM_252` | Cuốn 'Lập trình Python' của tác giả Đậu Quang Tuấn còn sách không? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 253 | `TC_ROOM_253` | Tôi muốn đọc sách tại chỗ thì vào phòng nào? | **PARTIAL** | Trả lời chung chung, cần đối chiếu quy chế |
| 255 | `TC_ROOM_255` | Phòng Đọc Báo - Tạp chí của thư viện ở đâu? | **PARTIAL** | Không tìm thấy tài liệu nào trong CSDL |
| 261 | `TC_ROOM_261` | Sách giáo trình và sách tham khảo để chung một phòng hay tách riêng? | **PARTIAL** | Trả lời chung chung, cần đối chiếu quy chế |
| 265 | `TC_ROOM_265` | Tủ gửi đồ cá nhân của sinh viên đặt ở vị trí nào? | **PARTIAL** | Trả lời chung chung, cần đối chiếu quy chế |

*(Còn 115 ca khác, vui lòng xem chi tiết trong file Excel)*
