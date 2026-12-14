# HƯỚNG DẪN SỬ DỤNG HỆ THỐNG CHATBOT THƯ VIỆN QNU

Tài liệu hướng dẫn ngắn gọn các chức năng chính dành cho Bạn đọc và Quản trị viên Thư viện Trường Đại học Quy Nhơn.

---

## PHẦN 1. HƯỚNG DẪN DÀNH CHO BẠN ĐỌC

### 1.1. Truy cập và Giao diện trang chủ
- Truy cập địa chỉ hệ thống (ví dụ: `http://localhost:8000` hoặc `https://chatlib.duckdns.org`).
- Màn hình chính gồm:
  - Thanh bên trái (Sidebar): Danh sách Khoa/Ngành đào tạo để lọc nhanh, nút `+ Đoạn chat mới` và ô đăng nhập Quản trị viên ở góc dưới.
  - Khung chat ở giữa: Các nút gợi ý chủ đề nhanh, ô nhập câu hỏi, nút đính kèm tài liệu (`📎`), nhập giọng nói và nút gửi.

![Giao diện trang chủ Chatbot Thư viện QNU](img_01.png)

### 1.2. Tra cứu sách, giáo trình, luận văn và xem vị trí kho
1. Nhập yêu cầu vào ô chat (ví dụ: `Tìm sách lập trình Python`, `sách của tác giả Alexander, L.G.`, `Sách có chỉ số phân loại TH200L`, `sách tin học nhưng được viết bằng tiếng anh`), sau đó nhấn `Enter`.
2. Hệ thống thống kê số lượng tìm được, phân nhóm bằng các nút lọc ngang (`Tất cả`, `Sách`, `Giáo trình`, `Luận văn`...) và phân trang 15 cuốn/trang.
3. Nhấn vào từng thẻ sách để xem đầy đủ: Tác giả, NXB, Năm xuất bản, Ngành đào tạo, Chỉ số DDC/Cutter/UDC, Giá tiền và **Vị trí phòng đọc kèm Mã xếp giá (ĐKCB)**.

![Kết quả tra cứu và chi tiết thẻ sách](img_02.png)

### 1.3. Hỏi đáp nhiều lượt (Giữ ngữ cảnh)
Có thể hỏi nối tiếp để thu hẹp kết quả mà không cần lặp lại chủ đề ban đầu:
- Lượt 1: `Tìm tài liệu về công nghệ thông tin`
- Lượt 2: `Thu hẹp vào trí tuệ nhân tạo`
- Lượt 3: `Chỉ lấy sách xuất bản từ năm 2020 trở đi`
- Lượt 4: `Chọn 3 tài liệu phù hợp nhất`

### 1.4. Hỏi đáp Quy chế và Nội quy Thư viện
Nhập trực tiếp các câu hỏi về giờ mở cửa, làm thẻ, hạn mức mượn hoặc xử lý quá hạn (ví dụ: `Mượn sách quá hạn trên 90 ngày thì sao?`, `Thư viện trường mở cửa vào những khung giờ nào?`). Hệ thống trích dẫn đúng điều khoản trong Quy chế Thư viện QNU.

![Hỏi đáp quy chế và nội quy thư viện](img_03.png)

### 1.5. Hỏi đáp Kho Tài liệu Số và Xem PDF trực tuyến (Chỉ đọc)
1. Đặt câu hỏi về nội dung chuyên sâu trong Kho Tài liệu Số (ví dụ: `Vai trò của giao tiếp là gì?`, `Các nguyên tắc giáo dục kỹ năng sống là gì?`).
2. Hệ thống trả về câu trả lời kèm số trang `[Trang X]` và nút tài liệu có biểu tượng con mắt ở cuối phản hồi.
3. Nhấn vào nút có biểu tượng con mắt để mở cửa sổ xem trực tiếp bản PDF gốc ở chế độ **Chỉ xem** (không tải về).

![Hỏi đáp Kho Tài liệu Số và xem PDF](img_04.png)

### 1.6. Đính kèm bài báo (`.pdf` / `.docx`) để hỏi nội dung và tìm tài liệu liên quan
1. Bấm biểu tượng kẹp giấy (`📎`) ở ô nhập để đính kèm 1 hoặc nhiều file bài báo `.pdf` / `.docx` (tối đa 15 MB/file; dữ liệu chỉ xử lý tạm theo phiên chat).
2. Đặt câu hỏi về nội dung bên trong file (ví dụ: `Tóm tắt phương pháp và kết quả trong bài này`) hoặc yêu cầu gợi ý sách thư viện liên quan (`Gợi ý sách và luận văn liên quan đến tài liệu này`).
3. Bấm nút `×` trên thẻ tên file phía trên ô nhập để gỡ tài liệu khi xong (hoặc hỏi thẳng tên sách/quy chế khác mà không cần gỡ).

![Đính kèm bài báo và hỏi đáp theo tài liệu](img_09.png)

---

## PHẦN 2. HƯỚNG DẪN DÀNH CHO QUẢN TRỊ VIÊN (`/admin`)

### 2.1. Tài khoản, Mật khẩu và Cách đăng nhập
- **Đường dẫn:** Truy cập trực tiếp `http://localhost:8000/admin` (hoặc `https://chatlib.duckdns.org/admin`), hoặc nhập mật khẩu tại ô `Mật khẩu Admin...` ở góc dưới thanh bên trái trang Chat.
- **Tài khoản đăng nhập:** Hệ thống **không dùng tên tài khoản (username)**, chỉ xác thực bằng **Mật khẩu quản trị**.
- **Mật khẩu mặc định:** `admin123` (được cấu hình qua biến môi trường `ADMIN_PASSWORD` trong file `.env` hoặc trên trang cấu hình Dokploy; nên đổi mật khẩu này khi vận hành chính thức).

### 2.2. Quản lý Tổng quan, Thống kê & Dữ liệu Excel
- Theo dõi tổng số tài liệu catalog, lượt hỏi theo ngày, độ trễ trung bình, từ khóa được tìm nhiều nhất và nhật ký hoạt động gần đây.
- Upload file Excel danh mục sách mới hoặc xóa file Excel cũ từ thanh menu bên trái để cập nhật lại chỉ mục tìm kiếm.

![Trang Quản trị - Tổng quan và Thống kê](img_06.png)

### 2.3. Quản lý Kho Tài liệu Số (PDF/EPUB/DOCX)
- Upload file `.pdf`, `.epub`, `.docx` (tối đa 60 MB) vào Kho Tài liệu Số; hệ thống tự động bóc tách văn bản và lập chỉ mục tìm kiếm ở chế độ chạy nền.
- Hỗ trợ đồng bộ lại thư mục `Data/digital_library/`, xem chi tiết hoặc xóa tài liệu số khi cần.

![Trang Quản trị - Kho Tài liệu Số](img_07.png)

### 2.4. Kiểm thử Tự động (Batch Test Runner)
1. Nhấn `Nạp 500 câu hỏi mẫu QNU` (hoặc tải file `.xlsx` / `.json` câu hỏi riêng).
2. Chọn phân hệ hoặc toàn bộ danh sách và nhấn `Bắt đầu kiểm thử` để hệ thống tự động chạy từng câu, chấm `PASS/PARTIAL/FAIL` và xuất kết quả ra file Excel.

![Trang Quản trị - Kiểm thử tự động 500 câu](img_08.png)
