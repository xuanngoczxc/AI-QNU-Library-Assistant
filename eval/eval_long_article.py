"""
eval/eval_long_article.py — Benchmark riêng cho tính năng gợi ý tài liệu từ bài báo dài (>= 450 ký tự).
Đo Trigger Rate, Hit Rate@K, Precision@5 (on-topic ratio) và độ trễ trung bình trên 37.559 tài liệu QNU.
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import (
    retriever,
    _is_long_article_recommendation_query,
)
from lib.cross_recommender import extract_article_search_profile, recommend_qnu_library_materials
from lib.text_utils import normalize_text


BENCHMARK_CASES = [
    {
        "id": "LA_01_KY_NANG_SONG",
        "domain": "Sư phạm / Giáo dục kỹ năng sống",
        "target_majors": ["Sư phạm", "Giáo dục học"],
        "expected_any": ["ky nang song", "gia tri song", "ky nang mem", "giao tiep", "day hoc tich cuc"],
        "forbidden_any": ["giao tiep tieng anh", "ngon ngu anh"],
        "query": (
            "ĐỔI MỚI PHƯƠNG PHÁP DẠY HỌC TÍCH CỰC GẮN VỚI GIÁO DỤC KỸ NĂNG SỐNG VÀ KỸ NĂNG MỀM\n\n"
            "Tóm tắt:\n"
            "Trong bối cảnh đổi mới giáo dục hiện nay, nhà trường không chỉ truyền thụ kiến thức chuyên môn mà cần "
            "phát triển năng lực thích ứng, giáo dục kỹ năng sống, giá trị sống và kỹ năng mềm cho học sinh, sinh viên. "
            "Bài viết phân tích vai trò của giao tiếp sư phạm, kỹ năng thuyết trình, làm việc nhóm và các phương pháp dạy học tích cực "
            "như dạy học nêu vấn đề, thảo luận nhóm nhằm phát huy tính chủ động của người học.\n"
            "Từ khóa: kỹ năng sống, giá trị sống, kỹ năng mềm, phương pháp dạy học tích cực, giao tiếp sư phạm.\n"
            "Hãy gợi ý các sách, giáo trình và luận văn liên quan trong thư viện."
        ),
    },
    {
        "id": "LA_02_MACHINE_LEARNING",
        "domain": "Công nghệ thông tin / Học máy",
        "target_majors": ["Công nghệ thông tin"],
        "expected_any": ["hoc may", "tri tue nhan tao", "machine learning", "du lieu", "python", "mang no ron"],
        "forbidden_any": [],
        "query": (
            "ỨNG DỤNG HỌC MÁY VÀ TRÍ TUỆ NHÂN TẠO TRONG PHÂN TÍCH DỮ LIỆU LỚN\n\n"
            "Tóm tắt:\n"
            "Sự phát triển mạnh mẽ của trí tuệ nhân tạo và học máy (Machine Learning) đã mở ra nhiều hướng tiếp cận mới "
            "trong khai phá dữ liệu lớn và nhận dạng mẫu. Nghiên cứu này khảo sát các thuật toán học có giám sát, mạng nơ-ron sâu "
            "và xử lý ngôn ngữ tự nhiên bằng ngôn ngữ lập trình Python nhằm nâng cao độ chính xác của hệ thống dự báo và phân loại văn bản.\n"
            "Từ khóa: trí tuệ nhân tạo, học máy, khai phá dữ liệu, mạng nơ-ron, lập trình Python.\n"
            "Hãy gợi ý các tài liệu và giáo trình liên quan trong thư viện."
        ),
    },
    {
        "id": "LA_03_KINH_TE_VI_MO",
        "domain": "Kinh tế học",
        "target_majors": ["Kinh tế"],
        "expected_any": ["kinh te", "vi mo", "thi truong", "lam phat", "tai chinh"],
        "forbidden_any": [],
        "query": (
            "TÁC ĐỘNG CỦA CHÍNH SÁCH TIỀN TỆ VÀ LẠM PHÁT ĐẾN TĂNG TRƯỞNG KINH TẾ VĨ MÔ\n\n"
            "Tóm tắt:\n"
            "Chính sách tiền tệ và kiểm soát lạm phát giữ vai trò then chốt trong ổn định kinh tế vĩ mô và thúc đẩy tăng trưởng bền vững. "
            "Bài viết phân tích mối quan hệ giữa lãi suất, cung tiền, tỷ giá hối đoái và cán cân thương mại thông qua mô hình kinh tế lượng, "
            "từ đó đề xuất giải pháp điều hành chính sách tài khóa và tiền tệ phù hợp với bối cảnh thị trường tài chính hiện nay.\n"
            "Từ khóa: kinh tế vĩ mô, chính sách tiền tệ, lạm phát, kinh tế lượng, thị trường tài chính.\n"
            "Hãy tìm giúp tôi các sách và tài liệu tham khảo liên quan."
        ),
    },
    {
        "id": "LA_04_LUAT_DAN_SU",
        "domain": "Luật học",
        "target_majors": ["Luật"],
        "expected_any": ["luat", "phap luat", "dan su", "hop dong", "kinh doanh"],
        "forbidden_any": [],
        "query": (
            "HOÀN THIỆN PHÁP LUẬT VỀ HỢP ĐỒNG DÂN SỰ VÀ THƯƠNG MẠI ĐIỆN TỬ TẠI VIỆT NAM\n\n"
            "Tóm tắt:\n"
            "Cùng với sự bùng nổ của thương mại điện tử, việc giao kết và thực hiện hợp đồng dân sự trên môi trường số đặt ra nhiều "
            "vấn đề pháp lý mới về chữ ký số, bảo vệ quyền lợi người tiêu dùng và giải quyết tranh chấp hợp đồng. Nghiên cứu phân tích "
            "quy định của Bộ luật Dân sự và Luật Giao dịch điện tử nhằm đề xuất kiến nghị hoàn thiện hệ thống pháp luật hiện hành.\n"
            "Từ khóa: luật dân sự, hợp đồng, thương mại điện tử, pháp luật.\n"
            "Gợi ý cho tôi các tài liệu, giáo trình và luận văn liên quan."
        ),
    },
    {
        "id": "LA_05_TAM_LY_HOC",
        "domain": "Tâm lý học",
        "target_majors": ["Tâm lý học"],
        "expected_any": ["tam ly", "stress", "cam xuc", "sinh vien", "suc khoe tam than"],
        "forbidden_any": [],
        "query": (
            "NGHIÊN CỨU HIỆN TRẠNG STRESS HỌC TẬP VÀ SỨC KHỎE TÂM LÝ CỦA SINH VIÊN ĐẠI HỌC\n\n"
            "Tóm tắt:\n"
            "Áp lực học tập, định hướng nghề nghiệp và thích nghi môi trường đại học là những nguyên nhân phổ biến dẫn đến căng thẳng tâm lý "
            "và lo âu ở sinh viên. Bài báo sử dụng thang đo tâm lý học lâm sàng để đánh giá mức độ stress, khả năng điều chỉnh cảm xúc "
            "và vai trò của tham vấn tâm lý học đường trong việc hỗ trợ sinh viên vượt qua khó khăn.\n"
            "Từ khóa: tâm lý học, stress, cảm xúc, tham vấn tâm lý, sinh viên.\n"
            "Hãy đề xuất các sách và luận văn liên quan trong thư viện."
        ),
    },
    {
        "id": "LA_06_KE_TOAN_KIEM_TOAN",
        "domain": "Kế toán - Kiểm toán",
        "target_majors": ["Kế toán"],
        "expected_any": ["ke toan", "kiem toan", "bao cao tai chinh", "doanh nghiep"],
        "forbidden_any": [],
        "query": (
            "NÂNG CAO CHẤT LƯỢNG KIỂM TOÁN BÁO CÁO TÀI CHÍNH TRONG CÁC DOANH NGHIỆP NIÊM YẾT\n\n"
            "Tóm tắt:\n"
            "Minh bạch thông tin trên báo cáo tài chính là yêu cầu cốt lõi đối với thị trường chứng khoán và quản trị doanh nghiệp. "
            "Bài viết phân tích các nhân tố ảnh hưởng đến chất lượng kiểm toán độc lập, hệ thống kiểm soát nội bộ và chuẩn mực kế toán Việt Nam "
            "trong quá trình hội nhập chuẩn mực báo cáo tài chính quốc tế.\n"
            "Từ khóa: kế toán tài chính, kiểm toán, báo cáo tài chính, kiểm soát nội bộ.\n"
            "Hãy gợi ý các giáo trình và sách tham khảo liên quan."
        ),
    },
    {
        "id": "LA_07_DU_LICH_BEN_VUNG",
        "domain": "Du lịch",
        "target_majors": ["Du lịch"],
        "expected_any": ["du lich", "sinh thai", "van hoa", "binh dinh", "quy nhon"],
        "forbidden_any": [],
        "query": (
            "PHÁT TRIỂN DU LỊCH SINH THÁI VÀ DU LỊCH CỘNG ĐỒNG BỀN VỮNG TẠI DUYÊN HẢI MIỀN TRUNG\n\n"
            "Tóm tắt:\n"
            "Vùng duyên hải Nam Trung Bộ, đặc biệt là Bình Định và Quy Nhơn, sở hữu tiềm năng lớn về tài nguyên biển đảo và di sản văn hóa. "
            "Nghiên cứu đánh giá thực trạng khai thác sản phẩm du lịch sinh thái gắn với bảo tồn văn hóa địa phương, đồng thời đề xuất mô hình "
            "quản trị điểm đến và phát triển du lịch bền vững.\n"
            "Từ khóa: du lịch sinh thái, du lịch bền vững, văn hóa địa phương, quản trị du lịch.\n"
            "Tìm giúp tôi các sách và tài liệu liên quan trong thư viện."
        ),
    },
    {
        "id": "LA_08_VAN_HOC_VIET_NAM",
        "domain": "Văn học",
        "target_majors": ["Văn học"],
        "expected_any": ["van hoc", "tho", "truyen", "nghe thuat", "hien dai"],
        "forbidden_any": [],
        "query": (
            "ĐẶC ĐIỂM NGHỆ THUẬT TỰ SỰ TRONG VĂN HỌC VIỆT NAM HIỆN ĐẠI ĐẦU THẾ KỶ XX\n\n"
            "Tóm tắt:\n"
            "Giai đoạn đầu thế kỷ XX đánh dấu bước chuyển mình mạnh mẽ của văn xuôi và thơ ca Việt Nam hiện đại theo hướng cá thể hóa và cách tân "
            "thi pháp. Bài viết khảo sát kết cấu cốt truyện, điểm nhìn trần thuật và ngôn ngữ nghệ thuật trong tiểu thuyết và truyện ngắn hiện đại Việt Nam.\n"
            "Từ khóa: văn học Việt Nam, nghệ thuật tự sự, truyện ngắn, tiểu thuyết hiện đại.\n"
            "Hãy gợi ý các tài liệu nghiên cứu và giáo trình liên quan."
        ),
    },
    {
        "id": "LA_09_TOAN_GIAI_TICH",
        "domain": "Toán học",
        "target_majors": ["Toán học"],
        "expected_any": ["giai tich", "toan", "phuong trinh", "vi phan", "ham"],
        "forbidden_any": [],
        "query": (
            "NGHIÊN CỨU NGHIỆM CỦA PHƯƠNG TRÌNH VI PHÂN ĐẠO HÀM RIÊNG VÀ ỨNG DỤNG GIẢI TÍCH HÀM\n\n"
            "Tóm tắt:\n"
            "Lý thuyết phương trình vi phân đạo hàm riêng và giải tích hàm đóng vai trò nền tảng trong toán học ứng dụng và vật lý toán. "
            "Bài viết trình bày các phương pháp chứng minh sự tồn tại và tính duy nhất nghiệm yếu trong không gian Sobolev cùng một số thuật toán "
            "xấp xỉ số hiện đại.\n"
            "Từ khóa: giải tích hàm, phương trình vi phân, không gian Sobolev, toán học ứng dụng.\n"
            "Gợi ý các giáo trình và tài liệu tham khảo liên quan."
        ),
    },
    {
        "id": "LA_10_SINH_HOC_MOI_TRUONG",
        "domain": "Sinh học / Môi trường",
        "target_majors": ["Sinh học", "Môi trường"],
        "expected_any": ["sinh hoc", "moi truong", "sinh thai", "da dang sinh hoc", "vi sinh"],
        "forbidden_any": [],
        "query": (
            "ĐÁNH GIÁ ĐA DẠNG SINH HỌC VÀ BẢO TỒN HỆ SINH THÁI RỪNG NGẬP MẶN VEN BIỂN\n\n"
            "Tóm tắt:\n"
            "Hệ sinh thái rừng ngập mặn ven biển có vai trò quan trọng trong điều hòa khí hậu, bảo vệ đa dạng sinh học và giảm nhẹ thiên tai. "
            "Nghiên cứu phân tích thành phần loài thực vật, vi sinh vật đất và các yếu tố môi trường ảnh hưởng đến quá trình phục hồi hệ sinh thái rừng ngập mặn.\n"
            "Từ khóa: đa dạng sinh học, hệ sinh thái, môi trường ven biển, vi sinh vật.\n"
            "Hãy tìm giúp tôi các sách và tài liệu liên quan."
        ),
    },
]


def run_benchmark():
    trigger_ok = 0
    hit_ok = 0
    total_top5 = 0
    on_topic_top5 = 0
    forbidden_hits = 0
    latencies = []

    print(f"{'ID':<25} | {'Trig':<4} | {'Docs':<4} | {'Hit':<3} | {'P@5':<6} | {'ms':<6} | Top 2 matched titles")
    print("-" * 110)

    for case in BENCHMARK_CASES:
        t0 = time.perf_counter()
        triggered = _is_long_article_recommendation_query(case["query"])
        profile = extract_article_search_profile(case["query"])
        recs = recommend_qnu_library_materials(
            profile["concepts"],
            retriever=retriever,
            top_k_per_type=4,
            target_majors=case["target_majors"],
        )
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(dt_ms)

        all_docs = recs.get("all_sources", [])
        if triggered:
            trigger_ok += 1

        exp_terms = case["expected_any"]
        forb_terms = case["forbidden_any"]

        def _is_relevant(d):
            blob = normalize_text(f"{d.get('title', '')} {d.get('subject', '')} {d.get('major', '')}")
            return any(t in blob for t in exp_terms)

        def _is_forbidden(d):
            blob = normalize_text(f"{d.get('title', '')} {d.get('subject', '')}")
            return any(t in blob for t in forb_terms)

        has_hit = any(_is_relevant(d) for d in all_docs)
        if has_hit:
            hit_ok += 1

        top5 = all_docs[:5]
        rel5 = sum(1 for d in top5 if _is_relevant(d))
        forb5 = sum(1 for d in all_docs if _is_forbidden(d))
        total_top5 += len(top5)
        on_topic_top5 += rel5
        forbidden_hits += forb5

        p5_str = f"{rel5}/{len(top5)}" if top5 else "0/0"
        sample_titles = " ; ".join(d.get("title", "")[:35] for d in all_docs[:2])
        print(f"{case['id']:<25} | {str(triggered):<4} | {len(all_docs):<4} | {str(has_hit):<3} | {p5_str:<6} | {dt_ms:6.1f} | {sample_titles}")

    n = len(BENCHMARK_CASES)
    p5_pct = (on_topic_top5 / total_top5 * 100.0) if total_top5 else 0.0
    print("-" * 110)
    print(f"Trigger Accuracy : {trigger_ok}/{n} ({trigger_ok/n*100:.1f}%)")
    print(f"Hit Rate@K       : {hit_ok}/{n} ({hit_ok/n*100:.1f}%)")
    print(f"Precision@5      : {on_topic_top5}/{total_top5} ({p5_pct:.1f}%)")
    print(f"Forbidden/Noise  : {forbidden_hits}")
    print(f"Avg Latency      : {sum(latencies)/n:.1f} ms")


if __name__ == "__main__":
    run_benchmark()
