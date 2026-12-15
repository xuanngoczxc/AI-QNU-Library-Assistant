# BÁO CÁO TỔNG QUAN HỆ THỐNG CHATBOT THƯ VIỆN QNU

## 1. Bài toán và Dữ liệu nguồn
Hệ thống hỗ trợ sinh viên, giảng viên Trường Đại học Quy Nhơn (QNU) tra cứu tài liệu và hỏi đáp quy chế thư viện bằng tiếng Việt tự nhiên (hỗ trợ teencode, thiếu dấu, đa điều kiện, hội thoại nhiều lượt và đính kèm bài báo).

Dữ liệu của hệ thống gồm 3 nguồn chính:
1. Danh mục thư mục (Catalog): 37.559 tài liệu thuộc 12 Khoa (nạp từ file Excel/CSV trong thư mục `Data/`).
2. Quy chế Thư viện: 6 Chương, 16 Điều khoản (lưu dạng Markdown, nạp qua `PolicyEngine`).
3. Kho Tài liệu Số Toàn văn: 5 tài liệu PDF (~1.002 đoạn trích/chunks) lưu tại `Data/digital_library/`, hỗ trợ trích dẫn số trang và xem trực tuyến chỉ đọc.

---

## 2. Mô hình và Cơ chế Lập chỉ mục (Không Fine-tune LLM)
Hệ thống **không huấn luyện lại (fine-tune) trọng số LLM** vì dữ liệu sách thư viện thay đổi thường xuyên (thêm/xóa file Excel, PDF mới) và fine-tune dễ gây ảo giác bịa tên sách. Thay vào đó, hệ thống dùng kiến trúc **Hybrid Retrieval + Grounded RAG**:

- **Mô hình ngôn ngữ lớn (LLM):** `qnu/qwen3.8-27b-q4` gọi qua gateway OpenAI-compatible (`https://qnu-9router.duckdns.org/v1`).
  - Vai trò: Tổng hợp câu trả lời có trích dẫn `[Trang X]` từ trích đoạn PDF/bài báo đính kèm, tóm tắt bài báo dài và mở rộng từ khóa thư mục chuẩn + ngành học mục tiêu.
  - Bảo vệ ổn định (`lib/llm_client.py`): Áp dụng Circuit Breaker (tạm ngắt 60 giây sau 5 lỗi liên tiếp) và Extractive Fallback (trả trực tiếp đoạn trích sạch khi LLM quá tải/502).
- **Lập chỉ mục Tìm kiếm Catalog (chạy tự động khi khởi động hoặc cập nhật Excel):**
  - Okapi BM25 (`k1 = 1.5`, `b = 0.75`, 230.551 từ khóa duy nhất trên 37.559 tài liệu), lưu cache `_documents_cache.pkl` để khởi động nhanh và chạy thuần CPU (~50 MB RAM).
  - Chỉ mục Tác giả (`AuthorIndex`) lập bảng băm O(1) theo tên tác giả, đồng tác giả và tên nước ngoài đảo họ/tên (như `Alexander, L.G.`).
  - Chỉ mục Chủ đề (`Topic cache`) gồm 387.314 từ khóa và 193.657 chủ đề chuẩn.
- **Lập chỉ mục Ngữ nghĩa & Kho Tài liệu Số:**
  - Vector Embedding (`fastembed` ONNX) kết hợp Qdrant Embedded (`storage/qdrant_db`) và BM25 2 tầng (Tầng 1 lọc cấp sách, Tầng 2 tìm đoạn trích theo trang).

---

## 3. Phân công nhiệm vụ theo từng File / Module

### 3.1. Điều phối trung tâm
- `app.py`: Điểm tiếp nhận truy vấn `/chat` và `/chat/stream`; điều phối thứ tự ưu tiên từ cổng chặn câu hỏi mơ hồ, bài báo đính kèm, các nhánh Fast-Path, đến tra cứu Catalog/DST và trả kết quả.

### 3.2. Tiền xử lý, Phân tích câu hỏi và Ý định
- `lib/text_utils.py`: Chuẩn hóa tiếng Việt, bỏ dấu, sửa lỗi gõ Telex/chính tả, chuẩn hóa teencode sinh viên (`ctdl>`, `zới`, `k bít`...).
- `lib/query_parser.py` & `lib/unified_query_parser.py`: Bóc tách tiền tố Excel (`nhan đề:`, `tác giả:`), tách các điều kiện lọc (năm xuất bản, số lượng top K, ngôn ngữ, loại hình).
- `lib/intent_classifier.py`: Phân loại ý định truy vấn theo điểm số (`catalog_search`, `library_policy`, `chitchat`, `content_qa`...).

### 3.3. Quản lý Ngữ cảnh và Hội thoại nhiều lượt (DST)
- `lib/dialogue_state.py`: Theo dõi trạng thái hội thoại (`ConversationState`) gồm `working_set` (tập kết quả hiện tại), chủ đề, tác giả, ngành, năm đang lọc qua nhiều lượt hỏi.
- `lib/semantic_router.py`: Định tuyến hành động trên ngữ cảnh cũ (11 action như thu hẹp chủ đề, lọc thêm năm, nới lỏng điều kiện, chọn top K, hỏi chi tiết sách trong `working_set`).
- `lib/conversation_resolver.py`: Giải quyết các đại từ nối tiếp (*cuốn đầu tiên, tài liệu này, chọn 3 cuốn phù hợp nhất*...).
- `lib/sqlite_store.py`: Lưu bền vững lịch sử phiên chat và trạng thái DST trong `storage/app_state.db` (chế độ WAL).
- `lib/followup.py`: Sinh gợi ý câu hỏi tiếp theo dựa trên kết quả vừa trả về.

### 3.4. Bộ phân giải thuộc tính tài liệu (Resolvers)
- `lib/author_resolver.py`: Nhận diện và khớp chính xác tên tác giả Việt Nam và nước ngoài, xử lý trường hợp trùng tên ngắn (ví dụ `"sách của hiển"` → hỏi làm rõ danh sách tác giả).
- `lib/major_resolver.py`: Ánh xạ câu hỏi vào các ngành đào tạo thuộc 12 Khoa của QNU.
- `lib/doc_type_resolver.py`: Phân loại tài liệu (`Sách`, `Giáo trình`, `Luận văn`, `Khóa luận`, `Đề tài NCKH`, `Tài liệu tham khảo`).
- `lib/price_resolver.py`, `lib/room_resolver.py`, `lib/facets.py`: Lọc theo giá tiền, phòng đọc/phòng mượn và tổng hợp bộ lọc ngang.

### 3.5. Tìm kiếm, Xếp hạng và Kiểm soát độ liên quan
- `lib/search_engine.py` & `lib/catalog.py`: Thực thi Okapi BM25, tìm kiếm theo mã định danh/chỉ số phân loại (ISBN, ĐKCB, DDC, Cutter, UDC), và kiểm tra ràng buộc chủ đề (`is_topic_grounded_in_results`, `check_relevance_gate`) để chặn mã rác đối kháng.
- `lib/semantic_search.py` & `lib/reranking.py`: Kết hợp điểm BM25 và vector ngữ nghĩa bằng Reciprocal Rank Fusion (RRF).

### 3.6. Quy chế Thư viện & Kho Tài liệu Số
- `lib/policy_engine.py`: Nạp và truy xuất 16 Điều khoản Quy chế Thư viện QNU (giờ mở cửa, làm thẻ, hạn mức mượn, phạt quá hạn trên 90 ngày...).
- `lib/digital_library_manager.py` & `lib/doc_rag_engine.py`: Cổng lọc `should_search_digital_library`, chỉ mục BM25 2 tầng cho Kho Tài liệu Số, tách đoạn trích kèm số trang và sinh câu trả lời trích xuất dự phòng (`build_extractive_digital_answer`).

### 3.7. Đính kèm bài báo theo phiên & Gợi ý chéo
- `lib/session_article.py`: Lưu tạm tối đa 5 bài báo (`.pdf`/`.docx`, <= 15 MB) trong RAM theo `session_id` (TTL 30 phút, hủy file nhị phân ngay sau khi bóc text); xây dựng `_MiniBM25` theo từng trang và bộ phân loại `classify_session_article_query` để tự động bypass khi người dùng hỏi sách/quy chế khác.
- `lib/cross_recommender.py`: Cắt tỉa cấu trúc bài báo (`_prune_article_structure`), tách bộ `(tác giả, năm, nhan đề)` từ mục Tài liệu tham khảo (`extract_referenced_entries`), gợi ý chéo bằng Multi-Query RRF + `target_majors` boost + `_doc_passes_topic_grounding` (lọc lạc đề).

### 3.8. Giao tiếp LLM & Đánh giá
- `lib/llm_client.py` & `lib/llm_prompts.py`: Quản lý gọi LLM đồng bộ/bất đồng bộ/streaming, Circuit Breaker và template prompt ràng buộc nguồn trích dẫn.
- `eval/eval_benchmark.py` & `eval/eval_long_article.py`: Chấm điểm tự động bộ chuẩn QNU-LAB 20 ca và bộ 10 bài báo dài theo 10 ngành.

---

## 4. Sơ đồ và Luồng xử lý chính của một câu hỏi (`/chat`)

![Sơ đồ kiến trúc và luồng xử lý hệ thống Chatbot Thư viện QNU](so_do_he_thong.png)

```mermaid
flowchart TD
    U["Người dùng (/chat, /chat/stream, /api/documents/upload)"] --> P["Tiền xử lý & Cổng câu hỏi mơ hồ (text_utils.py, app.py)"]
    P -->|"Mơ hồ, rỗng từ khóa"| M["Nhắc nêu rõ chủ đề hoặc đính kèm file"]
    P -->|"Có file đính kèm trong session"| A["Bài báo đính kèm (session_article.py)"]
    A -->|"Hỏi nội dung"| A1["_MiniBM25 theo trang + LLM [File, Trang X]"]
    A -->|"Gợi ý sách"| C["Bài báo dài & Gợi ý chéo (cross_recommender.py)"]
    A -->|"Hỏi sách/quy chế khác (Bypass)"| B
    P -->|"Không đính kèm file"| B["Fast-Path: Chào hỏi / Mã ĐKCB-DDC-ISBN / Quy chế 16 Điều"]
    B -->|"Bài báo >= 450 ký tự"| C
    B -->|"Hỏi nội dung PDF số"| D["Kho Tài liệu Số (digital_library_manager.py, Qdrant)"]
    B -->|"Tìm sách / Hội thoại nhiều lượt"| E["Catalog BM25 + DST (dialogue_state.py, semantic_router.py)"]
    C & D & E --> R["Trả kết quả + Thẻ sách / Nút xem PDF chỉ đọc"]
```

1. **Cổng kiểm tra câu hỏi mơ hồ (`app.py`):** Nếu không có file đính kèm, không có lịch sử hội thoại `working_set` và sau khi loại stopwords/đại từ chỉ định (*file kia, cái đó, phần này...*) không còn từ khóa thực nghĩa → yêu cầu người dùng nêu rõ chủ đề hoặc đính kèm file.
2. **Định tuyến Bài báo đính kèm (`lib/session_article.py`):** Nếu `session_id` đang gắn file bài báo:
   - Câu hỏi nội dung bài báo → truy xuất `_MiniBM25` theo trang + LLM tổng hợp kèm `[Tên tài liệu, Trang X]`.
   - Câu hỏi gợi ý sách liên quan → chuyển sang luồng gợi ý chéo (`save_history=False` để không làm lẫn DST tìm sách).
   - Câu hỏi tìm sách/quy chế khác → tự động bypass xuống bước 3.
3. **Phân luồng nhanh (Fast-Path):**
   - Chào hỏi (`chitchat`) → phản hồi ngay.
   - Mã định danh / Chỉ số phân loại (`TH200L`, ISBN, ĐKCB, DDC, UDC) → gọi `search_by_identifier`.
   - Quy chế / Giờ mở cửa → xử lý qua `PolicyEngine`.
4. **Dán bài báo dài (`>= 450` ký tự kèm yêu cầu gợi ý):** Gọi song song tóm tắt nội dung + LLM mở rộng từ khóa/ngành mục tiêu → chạy `cross_recommender` đối chiếu 37.559 sách và Kho Tài liệu Số.
5. **Hỏi đáp Kho Tài liệu Số PDF:** Qua cổng `should_search_digital_library` → tìm đoạn trích phù hợp (ngưỡng `score >= 6.0`) → gọi LLM kèm `[Trang X]` (hoặc Extractive Fallback) và trả nút xem PDF chỉ đọc.
6. **Tra cứu Catalog & Hội thoại nhiều lượt (DST):** Phân giải qua `semantic_router` + `dialogue_state` → tìm kiếm BM25 + lọc tác giả/ngành/năm/giá/phòng → kiểm tra `check_relevance_gate` → lưu SQLite WAL và trả kết quả.

---

## 5. Độ chính xác và Hiệu năng đo thực tế
- **Bộ chuẩn QNU-LAB (`eval/eval_benchmark.py`, 20 ca đại diện 10 nhóm nghiệp vụ):**
  - Tổng điểm: **113,00 / 115,00 (98,3%)** — Xếp loại: Xuất sắc.
  - 8/10 nhóm đạt 100% (`AUTHOR_SEARCH`, `MULTI_CONSTRAINT`, `TEEN_CODE_SLANG`, `LIBRARY_POLICY`, `ADVERSARIAL_GATE`, `FAST_PATH_SUGGEST`, `MULTI_TURN_DST`, `CONTENT_TOC_QA`); `TITLE_SEARCH` đạt 95,0%; `MAJOR_FILTER` đạt 90,0% (chỉ trừ điểm SLA khi gateway LLM ngoài phản hồi chậm).
- **Bộ chuẩn Gợi ý từ bài báo dài (`eval/eval_long_article.py`, 10 bài báo / 10 ngành):**
  - Trigger Accuracy: **10/10 (100%)** | Hit Rate@K: **10/10 (100%)** | Precision@5: **47/50 (94,0%)** | Nhiễu ngoại ngữ: **0**.
- **Bộ kiểm thử mở rộng 500 câu (`eval/bo_500_cau_hoi_kiem_thu_chatbot_thu_vien_QNU.json`):**
  - Chạy khi gateway LLM ngoài gặp lỗi 502: 335 PASS (67,0%), 156 PARTIAL (31,2%), 9 FAIL (1,8%). Đã trích lọc bộ **100 câu tra cứu tài nguyên** xác thực 100% trả đúng dữ liệu tại `BO_100_CAU_TEST_DEMO.xlsx`.

---

## 6. Kịch bản Demo đề xuất (3–5 phút)
1. **Tra cứu tự nhiên & Teencode:** `"ad ơi tìm giùm cuốn ctdl> của thầy nghĩa"` → mở thẻ sách xem vị trí phòng đọc & ĐKCB.
2. **Lọc đa điều kiện & Hội thoại nhiều lượt (DST):** `"sách tin học nhưng được viết bằng tiếng anh"` → `"chỉ lấy sách từ năm 2020"` → `"chọn 3 tài liệu phù hợp nhất"`.
3. **Tìm theo chỉ số phân loại:** `"Sách có chỉ số phân loại TH200L"` → trả đủ 42 cuốn khớp mã Cutter `TH200L`.
4. **Hỏi Quy chế Thư viện:** `"Mượn sách quá hạn trên 90 ngày thì xử lý sao?"` → trích đúng Điều 13.
5. **Hỏi đáp Kho Tài liệu Số & Xem PDF chỉ đọc:** `"Vai trò của giao tiếp là gì?"` → bấm nút con mắt xem bản PDF gốc chỉ đọc.
6. **Đính kèm bài báo `.pdf` / `.docx`:** Bấm `📎` đính kèm file trong `sample_articles/` → hỏi nội dung bài báo → hỏi gợi ý sách QNU liên quan → hỏi thử `"Sách có chỉ số phân loại TH200L"` khi chưa bấm `×` để chứng minh không bị kẹt luồng.
