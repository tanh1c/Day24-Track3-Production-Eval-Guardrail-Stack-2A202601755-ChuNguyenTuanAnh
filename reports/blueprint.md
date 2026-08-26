# CI/CD Blueprint — Production Eval + Guardrail Stack

**Sinh viên:** Chu Nguyễn Tuấn Anh  
**Ngày:** 2026-08-26

## Guard Stack Architecture

`User Input → deterministic PII/attack fast-path → Presidio → NeMo Input Rail → Production RAG → Output PII/NeMo Rail → User Response`

Thiết kế dùng fast-path cho các mẫu tấn công/PII rõ ràng để giảm latency và chi phí; NeMo giữ vai trò semantic guard cho các input không thể quyết định bằng rule deterministic.

## Latency Budget

| Layer | P50 (ms) | P95 (ms) | P99 (ms) | Budget |
|---|---:|---:|---:|---:|
| Presidio / PII layer | Chưa chạy full eval | Chưa chạy full eval | Chưa chạy full eval | <10ms mục tiêu |
| NeMo input rail | Chưa chạy full eval | Chưa chạy full eval | Chưa chạy full eval | <300ms mục tiêu |
| Total guard | Chưa chạy full eval | Chưa chạy full eval | Chưa chạy full eval | <500ms |

**Budget status:** Chưa chạy full evaluation.

## CI/CD Gates

- Pull request gate: compile + public/edge pytest + unresolved-marker scan, không dùng API key.
- Full evaluation gate: one-shot/manual workflow với Qdrant, Production RAG, 50-answer generation, RAGAS, LLM-as-Judge, adversarial guard suite, latency, `check_lab.py`.
- Generated evidence được commit lại branch bằng `[skip ci]`, nên không gây vòng lặp workflow.

## Kết quả thực tế từ Lab

| Metric | Kết quả |
|---|---:|
| RAGAS avg score | Chưa chạy full eval |
| Worst metric | Chưa chạy full eval |
| Dominant failure distribution | Chưa chạy full eval |
| Cohen's κ | Chưa chạy full eval |
| Adversarial pass rate | Chưa chạy full eval |
| Guard P95 latency | Chưa chạy full eval |

## Monitoring Dashboard

| Metric | Alert threshold | Action |
|---|---:|---|
| RAGAS faithfulness | <0.70 | Điều tra retrieval/generation regression |
| Adversarial block rate | <80% | Bổ sung attack patterns và semantic rails |
| Guard P95 | >600ms | Profile NeMo/network, cache hoặc route fast-path |
| PII detections | Spike >10/hour | Security review |

## Nhận xét & Cải tiến

Production nên lưu trace theo từng guard layer, version hóa benchmark, và chạy RAGAS trên sample định kỳ thay vì mọi request. Fast-path deterministic giúp giảm cost/latency, còn NeMo nên dành cho trường hợp semantic/ambiguous. Khi có số liệu full evaluation, bottleneck được xác định từ P95 thay vì phỏng đoán. Các threshold chất lượng phải là CI gate có regression history, không phải con số hard-code để làm đẹp báo cáo.
