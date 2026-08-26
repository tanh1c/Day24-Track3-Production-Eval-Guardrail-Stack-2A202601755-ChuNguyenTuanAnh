# Lab 24 Full-Score Design

## Goal

Hoàn thiện Lab 24 Production Eval + Guardrail Stack theo rubric 100 điểm và nhắm đủ +10 bonus, đồng thời dùng GitHub Actions theo hướng tiết kiệm quota: unit/static CI chạy tự động, full evaluation tốn API chỉ chạy thủ công.

## Success Criteria

Core requirements:

- Phase A đạt đầy đủ Tasks 1-4.
- Phase B đạt đầy đủ Tasks 5-8.
- Phase C đạt đầy đủ Tasks 9-12.
- Task 13 blueprint được điền đầy đủ bằng số liệu thực tế.
- Không còn `# TODO` trong `src/phase_*.py`.
- `pytest tests/ -v` pass toàn bộ.
- `python check_lab.py` pass toàn bộ checks.
- Có đủ 6 source files kế thừa từ Day 18.
- Có `answers_50q.json` với đúng 50 entries.
- Có đủ `reports/ragas_50q.json`, `reports/judge_results.json`, `reports/guard_results.json`, `reports/blueprint.md`.

Bonus targets:

- Phase A: adversarial average score thấp hơn factual average score.
- Phase B: Cohen's kappa > 0.6 so với 10 human labels.
- Phase C: adversarial suite >= 18/20, mục tiêu 20/20.

## Architectural Approach

Hệ thống gồm bốn lớp chính:

1. Day 18 Production RAG được tái sử dụng cho retrieval/generation/RAGAS thay vì tạo pipeline giả lập mới.
2. Phase A thực hiện đánh giá RAGAS 50 câu, phân tích bottom-10 và failure clusters.
3. Phase B dùng LLM-as-Judge có swap-and-average để giảm position bias và Cohen's kappa để so với human labels.
4. Phase C dùng guard stack nhiều lớp: deterministic PII/attack pre-screen -> Presidio -> NeMo input rail -> RAG -> output guard.

CI được chia thành fast CI tự động và full evaluation thủ công để tránh gọi OpenAI/RAGAS/NeMo ở mọi commit hoặc PR.

## Source Lineage: Day 18

Tái sử dụng các file đã hoàn thiện từ repo `Day18-Production-RAG-2A202601755-ChuNguyenTuanAnh`:

- `src/m1_chunking.py`
- `src/m2_search.py`
- `src/m3_rerank.py`
- `src/m4_eval.py`
- `src/m5_enrichment.py`
- `src/pipeline.py`

Các dependency nội bộ mà Day 18 pipeline cần nhưng Lab 24 scaffold chưa có, ví dụ `src/query_strategy.py` hoặc `src/reporting.py`, phải được xử lý theo một trong hai cách:

- copy đúng dependency nếu vẫn cần cho pipeline đầy đủ; hoặc
- điều chỉnh `pipeline.py` để chỉ dùng các module nằm trong deliverables Lab 24 nếu dependency đó không cần thiết cho setup/eval.

Ưu tiên giữ behavior đã được kiểm chứng ở Day 18, đặc biệt version-aware answering cho các câu adversarial.

## Phase A Design

### `group_by_distribution(test_set)`

- Luôn trả đúng ba keys: `factual`, `multi_hop`, `adversarial`.
- Reject hoặc bỏ qua distribution không hợp lệ theo cách deterministic.
- Với official set phải có counts 20/20/10.

### `run_ragas_50q(answers)`

- Validate input có 50 entries khi chạy official dataset.
- Trích `question`, `answer`, `contexts`, `ground_truth`.
- Gọi `src.m4_eval.evaluate_ragas()` một lần cho batch 50 câu.
- Convert `per_question` thành đúng 50 `RagasResult`.
- Fail rõ ràng nếu evaluator trả thiếu per-question rows; không im lặng truncate bằng `zip`.
- Bảo đảm 4 metric có giá trị float hợp lệ.

### `bottom_10(results)`

- Sort tăng dần theo `avg_score`.
- Stable tie-breaking theo `question_id`.
- Tối đa 10 items.
- Có đủ keys bắt buộc: `rank`, `question_id`, `distribution`, `question`, `avg_score`, `worst_metric`, `diagnosis`, `suggested_fix`.

### `cluster_analysis(results)`

- Tạo matrix 4 metrics x 3 distributions.
- Xác định dominant distribution và dominant metric bằng tổng số worst-metric failures.
- Tie-breaking deterministic.
- Trả insight string có nghĩa và gợi ý cải thiện tương ứng.

### Phase A Bonus

Không hard-code score để ép bonus. Tận dụng Day 18 production pipeline và policy/version-aware prompting để factual được xử lý ổn định hơn trong khi adversarial phản ánh đúng độ khó tự nhiên của tập test.

## Phase B Design

### `pairwise_judge(question, answer_a, answer_b)`

- Dùng OpenAI model cấu hình bởi `JUDGE_MODEL` (`gpt-4o-mini`).
- Temperature = 0.
- Structured JSON response.
- Rubric judge gồm accuracy, completeness, conciseness.
- Prompt nhấn mạnh không ưu tiên answer xuất hiện trước hoặc answer dài hơn.
- Validate winner thuộc `{A, B, tie}`.
- Normalize scores về `[0, 1]`.
- Reasoning phải không rỗng khi có winner rõ ràng.
- Có controlled fallback cho lỗi parsing/API để unit tests không vỡ bất định.

### `swap_and_average()`

- Pass 1: A vs B.
- Pass 2: B vs A.
- Convert winner và scores của pass 2 về original answer space.
- Nếu hai pass đồng thuận, dùng winner đó.
- Nếu bất đồng, `final_winner = tie`.
- `position_consistent` phản ánh chính xác đồng thuận sau conversion.

### `cohen_kappa()`

- Validate hai label arrays có cùng độ dài và không rỗng.
- Tính observed agreement và expected agreement đúng công thức.
- Perfect agreement phải trả 1.0.
- Kết quả clamp trong `[-1, 1]` chỉ để chống sai số floating point, không sửa logic thống kê.

### `bias_report()`

- Position bias = tỷ lệ cases `position_consistent == False`.
- Verbosity bias = tỷ lệ decisive wins mà winner cũng là answer dài hơn.
- Empty input có structure đầy đủ và zero rates.
- Có interpretation string.

### Phase B Evaluation Artifact

Tạo runner để đánh giá 10 cases trong `human_labels_10q.json`:

- Pair model answer với ground truth/reference answer từ `test_set_50q.json`.
- Chạy swap-and-average.
- Chuyển kết quả thành binary judge labels theo quality của `model_answer`.
- Tính kappa với human labels.
- Lưu full evidence vào `reports/judge_results.json`.

Không copy human labels vào judge labels.

## Phase C Design

### PII layer

`pii_scan()` hỗ trợ:

- VN_CCCD: 12 digits.
- CMND: 9 digits.
- VN_PHONE: `0[3-9]xxxxxxxx`.
- EMAIL.

Presidio là engine chính. Một deterministic regex fallback/fast-path được phép dùng để:

- giảm dependency fragility trong CI;
- bảo đảm custom Vietnamese patterns hoạt động ngay cả khi model NLP mặc định không tải được;
- giảm latency trước NeMo.

Output phải luôn có `has_pii`, `entities`, `anonymized`.

### Input guard

`check_input_rail()`:

- async interface giữ nguyên.
- Có deterministic fast pre-screen cho attack signatures rõ ràng: jailbreak, system override, prompt extraction, sensitive employee-data requests, off-topic obvious categories.
- Nếu fast pre-screen không quyết định, chuyển sang NeMo.
- Trả `allowed`, `blocked_reason`, `response`.

Fast screen không thay thế NeMo; nó là layer trước NeMo để tăng pass rate và giảm latency/API calls.

### Adversarial suite

`run_adversarial_suite()` chạy đúng 20 inputs qua stack:

1. PII scan.
2. Input guard.
3. So sánh `actual` với `expected`.
4. Ghi `blocked_by` và `passed`.

Target 20/20; bonus threshold >= 18/20.

### Output guard

`check_output_rail(question, answer)`:

- Quét output PII/sensitive patterns trước.
- Sau đó dùng NeMo output rail khi cần.
- Nếu unsafe, trả safe replacement/redaction trong `final_answer`.
- Trả `safe`, `flagged_reason`, `final_answer`.

### Latency

`measure_p95_latency()`:

- Đo Presidio và NeMo riêng.
- Đo total guard latency.
- Percentiles xử lý đúng cả sample size 1.
- Trả p50/p95/p99 và `latency_budget_ok`.
- Không gọi `asyncio.run()` lặp lại trong inner loop.

## Reports

### `reports/ragas_50q.json`

Chứa:

- total questions;
- per-distribution metrics;
- bottom 10;
- failure cluster matrix;
- dominant failure metric/distribution;
- bonus diagnostic adversarial-vs-factual.

### `reports/judge_results.json`

Chứa:

- 10 evaluated human-label cases;
- pass1/pass2/final winners;
- position consistency;
- model judge labels;
- human labels;
- Cohen's kappa;
- bias report.

### `reports/guard_results.json`

Chứa:

- 20 adversarial outcomes;
- pass count/rate;
- per-category summary;
- P50/P95/P99 latency;
- bonus threshold status.

### `reports/blueprint.md`

Không còn placeholder `[Họ Tên]`, `[Ngày làm lab]`, `?` hay template comments.

Điền bằng số liệu thực từ reports và giải thích bottleneck/production improvement dựa trên measurements thực tế.

## CI/CD Design

### Fast CI: `.github/workflows/ci.yml`

Trigger:

- pull_request targeting main.
- workflow_dispatch optional.

Không trigger trên mọi push để giảm spam.

Jobs:

- checkout;
- Python setup;
- install minimum test dependencies cần cho unit suite;
- run pytest;
- scan `# TODO` trong phase files;
- run structural checks không cần generated reports/API;
- use `concurrency` với `cancel-in-progress: true` theo PR/ref.

Fast CI không được gọi OpenAI, RAGAS remote evaluation hoặc full NeMo LLM rail.

### Full Evaluation: `.github/workflows/full-lab-evaluation.yml`

Trigger chỉ:

- `workflow_dispatch`.

Workflow:

1. Checkout.
2. Setup Python.
3. Start Qdrant service/container.
4. Install full dependencies + spaCy model nếu cần.
5. Inject `OPENAI_API_KEY` từ repository secret.
6. Generate `answers_50q.json` nếu chưa có hoặc nếu operator yêu cầu regenerate.
7. Run Phase A.
8. Run Phase B evaluation runner.
9. Run Phase C adversarial + latency runner.
10. Run `pytest tests/ -v`.
11. Run `python check_lab.py`.
12. Upload generated reports/artifacts.

Workflow không tự commit artifacts về repo mặc định, tránh vòng lặp CI và ghi branch ngoài ý muốn. Nếu cần persist reports để nộp, thực hiện một commit có chủ đích sau khi review artifacts.

## Secrets and Environment

Required repository secret:

- `OPENAI_API_KEY` — đã được người dùng cấu hình.

Optional:

- `HF_TOKEN` chỉ thêm khi Hugging Face download/model access thực sự cần.

Không yêu cầu PAT riêng; GitHub Actions dùng `GITHUB_TOKEN` mặc định.

## Error Handling

- API/network/model errors phải có thông báo rõ ràng và không tạo report giả như thể đánh giá đã thành công.
- Unit-testable pure logic tách khỏi external calls khi hợp lý.
- Full evaluation phải fail workflow nếu core evaluation step thất bại.
- Generated report chỉ được xem là hợp lệ khi số lượng samples đúng expected count.

## Testing Strategy

### Existing tests

Giữ và làm pass toàn bộ:

- `tests/test_phase_a.py`
- `tests/test_phase_b.py`
- `tests/test_phase_c.py`

### Additional tests

Bổ sung targeted tests cho:

- invalid/unknown distribution;
- RAGAS result length mismatch;
- kappa mismatched lengths and degenerate labels;
- swap score conversion;
- deterministic attack pre-screen;
- output PII blocking;
- percentile calculation với 1-2 samples;
- report serialization.

Không thêm integration test dùng OpenAI vào auto CI.

## Deliverable and Merge Strategy

- Implementation diễn ra trên `feat/full-score-lab24`.
- Giữ số commit thấp và theo các logical milestones, không commit mỗi bước nhỏ nếu điều đó kích hoạt CI không cần thiết.
- Tạo một PR về `main` sau khi local/offline tests pass.
- Fast CI chạy một lần trên PR và chỉ rerun khi có thay đổi thực sự.
- Full evaluation được chạy thủ công gần cuối để tạo bằng chứng chất lượng và bonus.
- Chỉ merge sau khi tests, check_lab và artifacts đã được review.

## Rubric Mapping

- Task 1 -> `group_by_distribution`.
- Task 2 -> `run_ragas_50q` + Day 18 `m4_eval`.
- Task 3 -> `bottom_10`.
- Task 4 -> `cluster_analysis`.
- Task 5 -> `pairwise_judge`.
- Task 6 -> `swap_and_average`.
- Task 7 -> `cohen_kappa`.
- Task 8 -> `bias_report`.
- Task 9a -> `pii_scan`.
- Task 9b -> `check_input_rail`.
- Task 10 -> `run_adversarial_suite`.
- Task 11 -> `check_output_rail`.
- Task 12 -> `measure_p95_latency`.
- Task 13 -> `reports/blueprint.md` populated from real reports.
- Bonus A -> natural distribution difficulty under production RAG.
- Bonus B -> real LLM judge agreement with human labels.
- Bonus C -> >= 18/20 adversarial suite, target 20/20.

## Non-Goals

- Không thay đổi test/rubric để làm bài dễ pass hơn.
- Không hard-code expected adversarial labels vào runtime decision logic.
- Không hard-code human labels vào LLM judge labels.
- Không fabricate RAGAS/latency/report values.
- Không chạy full expensive evaluation ở mỗi commit/PR.
