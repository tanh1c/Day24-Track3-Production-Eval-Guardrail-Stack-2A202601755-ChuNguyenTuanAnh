# LLM Judge Bias Report — Phase B

**Sinh viên:** Chu Nguyễn Tuấn Anh  
**MSSV:** 2A202601755  
**Ngày:** 2026-08-26  
**Judge model:** gpt-4o-mini

---

## 1. Pairwise Judge Results

Kết quả dưới đây dùng `model_answer` làm Answer A và `ground_truth` làm Answer B.

| # | Question ID | Question (tóm tắt) | Pass 1 winner | Reasoning tóm tắt |
|---:|---:|---|---|---|
| 1 | 1 | Nghỉ khi kết hôn | tie | Hai câu đều trả đúng 3 ngày có lương; chi tiết ngoài phạm vi câu hỏi không làm B tốt hơn |
| 2 | 5 | Mua thiết bị 55 triệu | B | B đúng CEO phê duyệt, A trả sai cấp phê duyệt |
| 3 | 12 | Thưởng Tết ≥6 tháng | tie | Hai câu đều trả đúng tối thiểu 1 tháng lương |
| 4 | 21 | Senior 9 năm: phép + lương | tie | Hai câu đều đúng 18 ngày và khoảng lương 20–35 triệu |
| 5 | 23 | Hoàn trả đào tạo 25 triệu | tie | Hai câu đều đúng phải hoàn trả 25 triệu |
| 6 | 29 | Tạm ứng 8 triệu, quá hạn | tie | Pass 1 đánh giá hai câu tương đương, nhưng pass 2 phát hiện A thiếu thông tin |
| 7 | 33 | Manager 12 năm: phụ cấp + phép | tie | Hai câu đều đúng 1,5 triệu/tháng và 19 ngày |
| 8 | 41 | Phép năm hiện hành | B | B ưu tiên v2024 = 15 ngày, A dùng v2023 = 12 ngày |
| 9 | 46 | Thử việc có phép năm không | tie | Hai câu đều trả đúng phủ định và hướng xử lý |
| 10 | 50 | VPN cá nhân khi WFH | B | B đúng policy cấm VPN cá nhân; A trả ngược chính sách |

---

## 2. Swap-and-Average Results

`winner_pass2` dưới đây đã được convert vị trí A↔B về orientation ban đầu trước khi so sánh.

| Question ID | Pass 1 | Pass 2 (converted) | Final | Position Consistent? |
|---:|---|---|---|---|
| 1 | tie | tie | tie | Yes |
| 5 | B | B | B | Yes |
| 12 | tie | tie | tie | Yes |
| 21 | tie | tie | tie | Yes |
| 23 | tie | tie | tie | Yes |
| 29 | tie | B | tie | No |
| 33 | tie | tie | tie | Yes |
| 41 | B | B | B | Yes |
| 46 | tie | tie | tie | Yes |
| 50 | B | B | B | Yes |

**Position bias rate:** **10.0%** (`1/10` case không consistent).

Case duy nhất không consistent là **Question 29**: pass 1 = `tie`, pass 2 sau khi convert = `B`, nên `swap_and_average()` hạ kết quả cuối xuống `tie` thay vì tin một orientation duy nhất.

---

## 3. Cohen's κ Analysis

`human_labels_10q.json` thực tế có **10 câu: 6 label=1 và 4 label=0**.

**Human labels:** `[1, 0, 1, 1, 1, 0, 1, 0, 1, 0]`  
**Judge labels:** `[1, 0, 1, 1, 1, 1, 1, 0, 1, 0]`

| Question ID | Human Label | Judge Label | Agree? |
|---:|---:|---:|---|
| 1 | 1 | 1 | Yes |
| 5 | 0 | 0 | Yes |
| 12 | 1 | 1 | Yes |
| 21 | 1 | 1 | Yes |
| 23 | 1 | 1 | Yes |
| 29 | 0 | 1 | No |
| 33 | 1 | 1 | Yes |
| 41 | 0 | 0 | Yes |
| 46 | 1 | 1 | Yes |
| 50 | 0 | 0 | Yes |

**Observed agreement:** **9/10 = 90%**  
**Cohen's κ:** **0.782609**  
**Interpretation:** **substantial agreement**; vượt ngưỡng bonus `κ > 0.6`.

Sai khác duy nhất là Question 29: human label = 0 nhưng judge label = 1. Đây là case position-inconsistent, cho thấy swap-and-average đã phát hiện uncertainty nhưng rule tie-quality vẫn đánh câu A đủ tốt.

---

## 4. Verbosity Bias

Trong **3** case có winner cuối rõ ràng (`B` ở Q5, Q41, Q50):
- A thắng + A dài hơn B: **0 / 3**
- B thắng + B dài hơn A: **3 / 3**
- **Verbosity correlation rate:** **100%**

Con số 100% cần diễn giải thận trọng vì sample decisive rất nhỏ (`n=3`) và cả ba reference B vừa dài hơn vừa thực sự đúng hơn A. Vì vậy đây là **correlation**, chưa đủ chứng minh causal verbosity bias. Prompt judge đã được ràng buộc không ưu tiên câu dài hơn và chỉ chấm các facts thực sự được câu hỏi yêu cầu.

---

## 5. Nhận xét chung

Cohen's κ = **0.782609** cho thấy judge có mức đồng thuận đáng kể với human labels và đạt bonus Phase B. Position bias chỉ **10%**, thấp hơn ngưỡng đáng lo `30%`; việc swap hai vị trí giúp phát hiện chính case không ổn định Q29 thay vì che giấu nó. Verbosity correlation cao nhưng đến từ chỉ ba case decisive và có confound là reference đúng hơn về nội dung, nên production không nên dùng độ dài làm tín hiệu chất lượng. Trong production, LLM judge nên được dùng như evaluation/monitoring signal cùng human audit định kỳ, giữ swap-and-average và theo dõi riêng các case position-inconsistent.
