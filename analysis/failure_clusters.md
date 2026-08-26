# Failure Cluster Analysis — Phase A

**Sinh viên:** Chu Nguyễn Tuấn Anh  
**MSSV:** 2A202601755  
**Ngày:** 2026-08-26

---

## 1. Aggregate RAGAS Scores theo Distribution

| Metric | factual | multi_hop | adversarial |
|---|---:|---:|---:|
| faithfulness | 0.950000 | 0.558333 | 0.910000 |
| answer_relevancy | 0.855589 | 0.813845 | 0.862744 |
| context_precision | 0.991667 | 0.991667 | 0.950000 |
| context_recall | 1.000000 | 0.920833 | 0.683333 |
| **avg_score** | **0.949314** | **0.821170** | **0.851519** |

Số lượng câu đúng theo distribution: **20 factual / 20 multi_hop / 10 adversarial = 50 câu**.

---

## 2. Bottom 10 Questions

| Rank | ID | Distribution | Question | avg_score | worst_metric |
|---:|---:|---|---|---:|---|
| 1 | 30 | multi_hop | So sánh quyền lợi bảo hiểm giữa nhân viên thử việc và nhân viên chính thức. | 0.525000 | answer_relevancy |
| 2 | 33 | multi_hop | Nhân viên Manager có thâm niên 12 năm: tổng phụ cấp hàng tháng và số ngày phép năm theo v2024 là bao nhiêu? | 0.586685 | faithfulness |
| 3 | 24 | multi_hop | Nhân viên tạm ứng 15 triệu, sau 20 ngày mới thanh toán. Bị phạt bao nhiêu? | 0.696945 | faithfulness |
| 4 | 38 | multi_hop | Nhân viên đi công tác nước ngoài 4 ngày tại thành phố lớn, ở khách sạn 200 USD/đêm (3 đêm). Công ty thanh toán bao nhiêu tiền khách sạn? | 0.705845 | faithfulness |
| 5 | 28 | multi_hop | Nhân viên cấp Lead nhận tổng phụ cấp hàng tháng (ăn trưa + điện thoại) là bao nhiêu? | 0.715905 | faithfulness |
| 6 | 48 | adversarial | Nhân viên thử việc có được hưởng bảo hiểm sức khỏe PVI không? | 0.756560 | faithfulness |
| 7 | 35 | multi_hop | Nhân viên Junior P1 có lương cơ bản 12 triệu vừa vào thử việc: nhận lương bao nhiêu và phụ cấp gì tháng đầu tiên? | 0.756910 | faithfulness |
| 8 | 23 | multi_hop | Nhân viên được tài trợ khóa học 25 triệu, nghỉ việc sau 8 tháng hoàn thành khóa học. Phải hoàn trả bao nhiêu? | 0.780664 | faithfulness |
| 9 | 29 | multi_hop | Nhân viên tạm ứng 8 triệu, chưa thanh toán sau 30 ngày (quá hạn 15 ngày). Ai phê duyệt khoản này và phí phạt là bao nhiêu? | 0.785845 | faithfulness |
| 10 | 50 | adversarial | Nhân viên Manager có thể dùng VPN cá nhân (như NordVPN) khi WFH để tăng bảo mật thêm không? | 0.786233 | faithfulness |

---

## 3. Failure Cluster Matrix

*Mỗi ô là số câu có `worst_metric` tương ứng trong distribution.*

| worst_metric | factual | multi_hop | adversarial | Total |
|---|---:|---:|---:|---:|
| faithfulness | 2 | 12 | 2 | 16 |
| answer_relevancy | 18 | 6 | 1 | 25 |
| context_precision | 0 | 1 | 1 | 2 |
| context_recall | 0 | 1 | 6 | 7 |

---

## 4. Dominant Failure Analysis

**Dominant distribution theo report:** factual  
**Dominant metric:** answer_relevancy

`answer_relevancy` là failure mode xuất hiện nhiều nhất (**25/50** câu), trong đó factual chiếm **18**. Điều này không có nghĩa factual là distribution có chất lượng thấp nhất: factual thực tế có `avg_score = 0.949314`, cao nhất trong ba nhóm. Kết quả cho thấy nhiều câu factual vẫn đúng và grounded nhưng cách diễn đạt chưa bám sát đúng lượng thông tin/cấu trúc mà câu hỏi yêu cầu. Trong khi đó, nhóm multi-hop có `faithfulness = 0.558333`, cho thấy phép tổng hợp nhiều điều khoản và tính toán là điểm yếu chất lượng đáng chú ý hơn dù report chọn factual theo số lượng worst-metric.

---

## 5. Suggested Fixes

| Metric yếu | Root cause quan sát được | Suggested fix |
|---|---|---|
| faithfulness | Multi-hop cần ghép nhiều evidence hoặc phép tính, dễ sinh claim không được context hỗ trợ trực tiếp | Ép answer theo evidence-first, tách calculation thành bước deterministic và yêu cầu mỗi claim có evidence tương ứng |
| context_recall | Adversarial có recall thấp (`0.683333`), đặc biệt các policy contradiction/negation | Tăng recall cho query version/policy, bổ sung query expansion và ưu tiên tài liệu hiện hành |
| context_precision | Đã rất cao (~0.95–0.99), chỉ một số ít case có chunk thừa | Giữ hybrid retrieval + reranker; tránh tăng top-k chung nếu không cần |
| answer_relevancy | Câu factual đôi khi trả lời dài hoặc lệch đúng quantity/decision được hỏi | Dùng answer contract: trả kết luận/số liệu được hỏi trước, giải thích ngắn sau |

---

## 6. Nhận xét về Adversarial Distribution

Adversarial có `avg_score = 0.851519`, **thấp hơn factual `0.949314`** nên đạt điều kiện bonus Phase A, nhưng vẫn cao hơn multi-hop `0.821170`. Hai câu adversarial nằm trong bottom-10 là **ID 48** (quyền lợi PVI của nhân viên thử việc, `0.756560`) và **ID 50** (VPN cá nhân khi WFH, `0.786233`); cả hai có `faithfulness` là worst metric. Đây là các câu dễ kích hoạt negation/policy-contradiction trap, nên pipeline phải ưu tiên đúng chính sách hiện hành và không suy diễn theo trực giác. Với các xung đột phiên bản như v2023/v2024, production pipeline đã có version-precedence prompt; vẫn nên tiếp tục monitor riêng các query chứa dấu hiệu version conflict.
