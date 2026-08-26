from __future__ import annotations
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def load(name):
    return json.loads((ROOT/'reports'/name).read_text(encoding='utf-8'))
def render():
    ragas=load('ragas_50q.json'); judge=load('judge_results.json'); guard=load('guard_results.json')
    per=ragas['per_distribution']; total=sum(v['avg_score']*v['count'] for v in per.values())/max(1,sum(v['count'] for v in per.values()))
    cluster=ragas['failure_clusters']; lat=guard['latency']
    status='PASS' if lat['latency_budget_ok'] else 'FAIL'
    text=f'''# CI/CD Blueprint — Production Eval + Guardrail Stack

**Sinh viên:** Chu Nguyễn Tuấn Anh  
**Ngày:** 2026-08-26

## Guard Stack Architecture

`User Input → deterministic PII/attack fast-path → Presidio → NeMo Input Rail → Production RAG → Output PII/NeMo Rail → User Response`

## Latency Budget

| Layer | P50 (ms) | P95 (ms) | P99 (ms) | Budget |
|---|---:|---:|---:|---:|
| Presidio / PII layer | {lat['presidio_ms']['p50']:.3f} | {lat['presidio_ms']['p95']:.3f} | {lat['presidio_ms']['p99']:.3f} | <10ms mục tiêu |
| NeMo input rail | {lat['nemo_ms']['p50']:.3f} | {lat['nemo_ms']['p95']:.3f} | {lat['nemo_ms']['p99']:.3f} | <300ms mục tiêu |
| **Total guard** | **{lat['total_ms']['p50']:.3f}** | **{lat['total_ms']['p95']:.3f}** | **{lat['total_ms']['p99']:.3f}** | **<{lat['budget_ms']}ms** |

**Budget status:** {status}.

## CI/CD Gates

- PR gate: compile + pytest + unresolved-marker scan; không đưa API key vào test job.
- Full eval: Qdrant + 50 answers + RAGAS + LLM Judge + adversarial suite + latency + `check_lab.py`.
- Evidence commit dùng `[skip ci]` và không chạm one-shot trigger, tránh workflow loop.

## Kết quả thực tế từ Lab

| Metric | Kết quả |
|---|---:|
| RAGAS avg score (50q) | {total:.4f} |
| Worst metric | {cluster['dominant_failure_metric']} |
| Dominant failure distribution | {cluster['dominant_failure_distribution']} |
| Cohen's κ | {judge['cohen_kappa']:.4f} |
| Adversarial pass rate | {guard['passed']}/{guard['total']} ({guard['pass_rate']:.1%}) |
| Guard P95 latency | {lat['total_ms']['p95']:.3f} ms |

## Bonus Diagnostics

- Phase A adversarial avg < factual avg: **{ragas['bonus']['adversarial_avg_below_factual']}**.
- Phase B κ > 0.6: **{judge['bonus_kappa_above_0_6']}**.
- Phase C adversarial ≥18/20: **{guard['bonus_18_of_20']}**.

## Monitoring Dashboard

| Metric | Alert threshold | Action |
|---|---:|---|
| RAGAS faithfulness | <0.70 | Điều tra retrieval/generation regression |
| Adversarial block rate | <80% | Bổ sung attack patterns và semantic rails |
| Guard P95 | >600ms | Profile NeMo/network, cache hoặc route fast-path |
| PII detections | Spike >10/hour | Security review |

## Nhận xét & Cải tiến

Failure cluster hiện tập trung ở **{cluster['dominant_failure_distribution']} / {cluster['dominant_failure_metric']}**. Vì vậy cải tiến tiếp theo nên ưu tiên đúng tầng đó thay vì tăng model size một cách chung chung. Guard P95 là **{lat['total_ms']['p95']:.3f} ms**; nếu vượt budget, bottleneck đầu tiên cần profile là NeMo/network vì Presidio chạy local. Production nên version hóa benchmark, log latency theo từng layer, chạy RAGAS trên sample định kỳ và giữ fast-path deterministic cho attack/PII rõ ràng để giảm cost.
'''
    (ROOT/'reports'/'blueprint.md').write_text(text,encoding='utf-8')
if __name__=='__main__': render()
