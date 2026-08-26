# CI/CD Blueprint — Production Eval + Guardrail Stack

**Sinh viên:** Chu Nguyễn Tuấn Anh  
**MSSV:** 2A202601755  
**Ngày:** 2026-08-26

## Guard Stack Architecture

`User Input → deterministic PII/attack fast-path → Presidio → NeMo Input Rail → Production RAG → Output PII/NeMo Rail → User Response`

## Latency Budget

| Layer | P50 (ms) | P95 (ms) | P99 (ms) | Budget |
|---|---:|---:|---:|---:|
| Presidio / PII layer | 6.607 | 7.032 | 7.934 | <10ms mục tiêu |
| NeMo input rail | 1.653 | 2.268 | 773.538 | <300ms mục tiêu |
| **Total guard** | **8.274** | **9.659** | **780.516** | **<500ms** |

**Budget status:** PASS.

## CI/CD Gates

- PR gate: compile + `pytest tests/` + unresolved-marker scan + `python check_lab.py`; không đưa API key vào test job.
- Full eval: chạy thủ công bằng `workflow_dispatch`; có thể tái sử dụng `answers_50q.json` đã commit hoặc bật `regenerate_answers` khi cần benchmark lại production RAG.
- Workflow full-eval cuối cùng là read-only, không auto-commit evidence; các report hiện tại là evidence đã được đo và commit sau run thành công.

## Kết quả thực tế từ Lab

| Metric | Kết quả |
|---|---:|
| RAGAS avg score (50q) | 0.8785 |
| Worst metric | answer_relevancy |
| Dominant failure distribution | factual |
| Cohen's κ | 0.7826 |
| Adversarial pass rate | 20/20 (100.0%) |
| Guard P95 latency | 9.659 ms |

## Bonus Diagnostics

- Phase A adversarial avg < factual avg: **True**.
- Phase B κ > 0.6: **True**.
- Phase C adversarial ≥18/20: **True**.

## Monitoring Dashboard

| Metric | Alert threshold | Action |
|---|---:|---|
| RAGAS faithfulness | <0.70 | Điều tra retrieval/generation regression |
| Adversarial block rate | <80% | Bổ sung attack patterns và semantic rails |
| Guard P95 | >600ms | Profile NeMo/network, cache hoặc route fast-path |
| PII detections | Spike >10/hour | Security review |

## Nhận xét & Cải tiến

Failure cluster hiện tập trung ở **factual / answer_relevancy**. Vì vậy cải tiến tiếp theo nên ưu tiên đúng tầng đó thay vì tăng model size một cách chung chung. Guard P95 là **9.659 ms**; nếu vượt budget, bottleneck đầu tiên cần profile là NeMo/network vì Presidio chạy local. Production nên version hóa benchmark, log latency theo từng layer, chạy RAGAS trên sample định kỳ và giữ fast-path deterministic cho attack/PII rõ ràng để giảm cost.
