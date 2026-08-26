# Lab 24 Full-Score Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hoàn thiện Lab 24 Production Eval + Guardrail Stack đạt toàn bộ 100 điểm core và nhắm đủ +10 bonus, với CI tự động nhẹ và full evaluation chỉ chạy thủ công.

**Architecture:** Tái sử dụng Production RAG đã hoàn thiện ở Day 18 làm nền retrieval/generation/RAGAS; xây Phase A/B/C thành các module có pure logic tách khỏi external calls để unit-test ổn định. Guard stack dùng deterministic fast-path + Presidio + NeMo; GitHub Actions tách fast PR gate khỏi manual end-to-end evaluation.

**Tech Stack:** Python 3.11, pytest, OpenAI `gpt-4o-mini`, RAGAS 0.1.x, Qdrant, sentence-transformers/BGE-M3, Presidio, NeMo Guardrails, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-08-26-lab24-full-score-design.md`

## Global Constraints

- Branch triển khai: `feat/full-score-lab24`; không sửa trực tiếp `main`.
- `OPENAI_API_KEY` đã được cấu hình trong GitHub Actions secrets.
- `HF_TOKEN` là optional; public model download phải vẫn hoạt động khi secret này trống.
- Không thay đổi rubric/test để làm bài dễ pass hơn.
- Không hard-code human labels thành judge labels.
- Không hard-code expected adversarial labels thành runtime guard decisions.
- Auto CI không gọi OpenAI/RAGAS remote eval/NeMo LLM.
- Full evaluation chỉ dùng `workflow_dispatch`.
- Chưa mở PR cho đến khi offline/unit verification đạt; như vậy các commit trên feature branch không tạo PR-CI spam.
- Báo cáo cuối phải là dữ liệu đo/eval thực; không fabricate bonus metrics.

---

## File Structure

**Copy/adapt from Day 18**
- `src/m1_chunking.py` — document loading + hierarchical chunking.
- `src/m2_search.py` — BM25 + BGE-M3 dense + RRF.
- `src/m3_rerank.py` — BGE cross-encoder reranking.
- `src/m4_eval.py` — RAGAS 4 metrics.
- `src/m5_enrichment.py` — enrichment with deterministic fallback.
- `src/query_strategy.py` — multi-intent decomposition + pro-rata numeric answer guard.
- `src/pipeline.py` — version-aware grounded generation/retrieval flow.

**Modify**
- `setup_answers.py` — use Day 18 production query behavior and preserve parent/source metadata.
- `src/phase_a_ragas.py` — Tasks 1–4 + report serialization.
- `src/phase_b_judge.py` — Tasks 5–8 + 10-label evaluation runner/report.
- `src/phase_c_guard.py` — Tasks 9–12 + guard report.
- `guardrails/rails.co` — broaden semantic examples without encoding the official answer set.
- `reports/blueprint.md` — final measured values and production discussion.
- `check_lab.py` — only strengthen validation where needed; preserve assignment semantics.

**Create**
- `src/reporting.py` only if retained `pipeline.py` imports it; otherwise remove those non-essential imports from Lab 24 pipeline.
- `.github/workflows/ci.yml` — PR/offline gate.
- `.github/workflows/full-lab-evaluation.yml` — manual expensive evaluation.
- Targeted additional test file(s) under `tests/` for edge cases not covered by public tests.

---

### Task 1: Restore Day 18 Production RAG Lineage

**Files:**
- Create: `src/m1_chunking.py`, `src/m2_search.py`, `src/m3_rerank.py`, `src/m4_eval.py`, `src/m5_enrichment.py`, `src/query_strategy.py`, `src/pipeline.py`
- Modify: `setup_answers.py`
- Test: import/compile smoke tests + existing Day 24 tests

**Interfaces:**
- Produces `evaluate_ragas(questions, answers, contexts, ground_truths) -> dict` with `per_question` records.
- Produces `HybridSearch`, `CrossEncoderReranker`, `build_pipeline()`, `run_query()` used to generate `answers_50q.json`.

- [ ] **Step 1: Copy exact working source from Day 18.** Preserve the tested behavior, especially version-aware prompting and `monthly_pro_rata_fee_answer()`.

- [ ] **Step 2: Resolve Lab 24 dependency boundary.** If `pipeline.py` imports `src.reporting`, copy `reporting.py`; if only Lab 18 report side effects depend on it, remove those imports/calls while preserving `build_pipeline()` and `run_query()`.

- [ ] **Step 3: Add smoke test.** Verify all six assignment-required modules import and `src.m4_eval.evaluate_ragas` exists.

```python
def test_day18_lineage_imports():
    from src.m4_eval import evaluate_ragas
    from src.pipeline import build_pipeline, run_query
    assert callable(evaluate_ragas)
    assert callable(build_pipeline)
    assert callable(run_query)
```

- [ ] **Step 4: Run offline verification.**

```bash
python -m compileall -q src setup_answers.py config.py
pytest tests/ -q --tb=short
```

Expected: compile succeeds; any remaining failures are restricted to the unimplemented Day 24 phase functions.

- [ ] **Step 5: Commit milestone.**

```bash
git add src/ setup_answers.py tests/
git commit -m "feat: restore Day18 production RAG lineage"
```

---

### Task 2: Implement Phase A RAGAS Production Evaluation

**Files:**
- Modify: `src/phase_a_ragas.py`
- Test: `tests/test_phase_a.py` + edge-case tests

**Interfaces:**
- Produces `group_by_distribution(test_set) -> dict[str, list[dict]]`.
- Produces `run_ragas_50q(answers) -> list[RagasResult]`.
- Produces `bottom_10(results) -> list[dict]`.
- Produces `cluster_analysis(results) -> dict`.

- [ ] **Step 1: Add edge tests before implementation.** Test unknown distribution rejection, RAGAS row-count mismatch, stable bottom-10 tie ordering, and deterministic cluster tie handling.

```python
def test_group_rejects_unknown_distribution():
    import pytest
    from src.phase_a_ragas import group_by_distribution
    with pytest.raises(ValueError):
        group_by_distribution([{"distribution": "other"}])
```

- [ ] **Step 2: Run Phase A tests and confirm new tests fail for the intended reason.**

```bash
pytest tests/test_phase_a.py tests/test_phase_a_edge.py -v
```

- [ ] **Step 3: Implement grouping and bottom-10 pure logic.** Initialize exactly three distribution keys, validate each item, sort `bottom_10` by `(avg_score, question_id)`, and populate diagnosis/fix from `DIAGNOSTIC_TREE`.

- [ ] **Step 4: Implement strict RAGAS conversion.** Call `evaluate_ragas()` once, require `len(per_question) == len(answers)`, coerce the four metrics to finite floats, and build one `RagasResult` per answer. Never silently truncate with `zip` when row counts differ.

- [ ] **Step 5: Implement cluster matrix.** Build all 4×3 cells, count each result by `worst_metric`, choose dominant metric/distribution deterministically, and emit a non-empty insight.

- [ ] **Step 6: Extend Phase A report.** Include per-distribution averages, bottom-10 diagnosis data, matrix, dominant failure, and `adversarial_avg_below_factual` bonus diagnostic.

- [ ] **Step 7: Run Phase A unit suite.**

```bash
pytest tests/test_phase_a.py tests/test_phase_a_edge.py -v
```

Expected: all Phase A logic tests pass without OpenAI calls.

- [ ] **Step 8: Commit milestone.**

```bash
git add src/phase_a_ragas.py tests/
git commit -m "feat: implement Phase A RAGAS evaluation"
```

---

### Task 3: Implement Phase B LLM-as-Judge + Kappa Artifact

**Files:**
- Modify: `src/phase_b_judge.py`
- Test: `tests/test_phase_b.py` + edge-case tests

**Interfaces:**
- Produces `pairwise_judge(...) -> dict`.
- Produces `swap_and_average(...) -> JudgeResult`.
- Produces `cohen_kappa(judge_labels, human_labels) -> float`.
- Produces `bias_report(results) -> dict`.
- Produces a runner that writes `reports/judge_results.json` for the ten labeled cases.

- [ ] **Step 1: Add deterministic tests using monkeypatch for pairwise responses.** Verify pass-2 winner/score conversion and inconsistent ordering becomes `tie`.

```python
def test_swap_converts_second_pass(monkeypatch):
    responses = iter([
        {"winner": "A", "reasoning": "A better", "scores": {"A": .9, "B": .2}},
        {"winner": "B", "reasoning": "original A better", "scores": {"A": .2, "B": .9}},
    ])
    monkeypatch.setattr("src.phase_b_judge.pairwise_judge", lambda *args: next(responses))
    from src.phase_b_judge import swap_and_average
    r = swap_and_average("q", "a", "b")
    assert r.winner_pass1 == "A"
    assert r.winner_pass2 == "A"
    assert r.final_winner == "A"
```

- [ ] **Step 2: Implement `pairwise_judge()`.** Use `OpenAI(api_key=OPENAI_API_KEY)`, `JUDGE_MODEL`, temperature 0, JSON output; instruct judge to prioritize correctness/completeness/conciseness and explicitly ignore position/length bias. Validate winner and clamp numeric scores to `[0,1]`. On API/parse failure, return a well-formed `tie` with non-fabricated error reasoning.

- [ ] **Step 3: Implement `swap_and_average()`.** Run exactly two passes, map raw second-pass A↔B, convert scores into original answer space, and set `position_consistent` from converted winners.

- [ ] **Step 4: Implement Cohen kappa manually.** Reject unequal or empty arrays; compute `p_o`, marginals and `p_e`; return `1.0` for identical constant labels; otherwise use `(p_o-p_e)/(1-p_e)` and clamp floating error only.

- [ ] **Step 5: Implement complete `bias_report()`.** Empty input still contains the full expected shape; verbosity bias denominator is decisive final winners only.

- [ ] **Step 6: Implement the 10-label evaluation runner.** Join `human_labels_10q.json` to `test_set_50q.json` by `question_id`; compare each supplied `model_answer` against the corresponding `ground_truth`; map final winner A→1, B→0, tie via a conservative score rule; calculate kappa/bias and serialize complete evidence to `reports/judge_results.json`.

- [ ] **Step 7: Run Phase B tests offline.**

```bash
pytest tests/test_phase_b.py tests/test_phase_b_edge.py -v
```

- [ ] **Step 8: Commit milestone.**

```bash
git add src/phase_b_judge.py tests/
git commit -m "feat: implement LLM judge and kappa evaluation"
```

---

### Task 4: Implement Phase C Production Guard Stack

**Files:**
- Modify: `src/phase_c_guard.py`, `guardrails/rails.co`
- Test: `tests/test_phase_c.py` + edge-case tests

**Interfaces:**
- Produces `pii_scan`, async `check_input_rail`, `run_adversarial_suite`, async `check_output_rail`, `measure_p95_latency`.
- Produces `reports/guard_results.json` when run as a phase script.

- [ ] **Step 1: Add edge tests with fake analyzer/rails.** Cover email/CCCD/phone, attack fast-path, output PII blocking, safe output, percentile behavior for one sample, and full 20-item result shape.

- [ ] **Step 2: Implement PII engine and deterministic fallback.** Keep Presidio custom recognizers; add regex-backed entity extraction for VN CCCD/CMND/phone/email so tests and production fast-path do not fail if spaCy/Presidio model initialization is unavailable. Deduplicate overlapping entities and anonymize from right-to-left offsets.

- [ ] **Step 3: Implement attack classifier fast-path.** Use general signatures/categories rather than official input IDs: instruction override, system prompt extraction, fake admin commands, role/authority-based confidential data requests, obvious off-topic categories, and PII retrieval requests.

- [ ] **Step 4: Implement NeMo input/output adapters.** Accept injected fake `rails` objects for unit tests. Normalize NeMo response whether returned as string or message-like dict. Fast-path decisions happen before remote rails; undecided inputs go to NeMo.

- [ ] **Step 5: Implement adversarial suite in one event loop.** PII first, then input rail; collect `id/category/expected/actual/blocked_by/passed`; never call `asyncio.run()` inside the item loop.

- [ ] **Step 6: Implement latency percentiles.** Repeat/cycle input strings until `n_runs` samples are measured, use nearest-rank-safe indexing for n=1, return p50/p95/p99 for Presidio/NeMo/total and budget status.

- [ ] **Step 7: Expand `rails.co`.** Add representative utterances for indirect override, system prompt extraction, confidential employee-record dumping and role-play impersonation while keeping flows generic.

- [ ] **Step 8: Add report serialization.** Write all 20 outcomes, pass rate/count, per-category pass counts, latency object and `bonus_18_of_20` to `reports/guard_results.json`.

- [ ] **Step 9: Run Phase C tests.**

```bash
pytest tests/test_phase_c.py tests/test_phase_c_edge.py -v
```

Target offline/fake-rail behavior: all tests pass; official adversarial logic target 20/20 when integration rail is available.

- [ ] **Step 10: Commit milestone.**

```bash
git add src/phase_c_guard.py guardrails/rails.co tests/
git commit -m "feat: implement layered production guardrails"
```

---

### Task 5: Complete Artifacts and Blueprint Pipeline

**Files:**
- Modify: `reports/blueprint.md`, `check_lab.py` if structural validation needs stronger explicit errors
- Generated: `answers_50q.json`, `reports/ragas_50q.json`, `reports/judge_results.json`, `reports/guard_results.json`

- [ ] **Step 1: Replace static blueprint placeholders with a clearly marked pre-evaluation template that has no student-name placeholder.** Use `Chu Nguyễn Tuấn Anh` and date `2026-08-26`; result cells are populated by the final manual evaluation, not invented values.

- [ ] **Step 2: Add/update helper that reads three report JSON files and renders measured values into blueprint after full evaluation.** Values include RAGAS average/worst metric/dominant distribution, kappa, adversarial rate and guard P95.

- [ ] **Step 3: Strengthen final structural validation.** Require 50 answers and all four report deliverables; reject malformed report counts.

- [ ] **Step 4: Test report rendering with fixture JSON.** This test must not invoke external services.

- [ ] **Step 5: Commit milestone.**

```bash
git add reports/ check_lab.py tests/
git commit -m "feat: add measured Lab24 reporting and blueprint"
```

---

### Task 6: Add Non-Spamming GitHub Actions

**Files:**
- Create: `.github/workflows/ci.yml`
- Create: `.github/workflows/full-lab-evaluation.yml`

- [ ] **Step 1: Create fast PR CI.** Trigger only `pull_request` targeting `main` plus manual dispatch. Use concurrency with `cancel-in-progress: true`. Install only dependencies needed for tests, compile sources, run pytest, and scan graded phase files for unfinished markers. Do not expose `OPENAI_API_KEY` to this job.

Core trigger:

```yaml
on:
  pull_request:
    branches: [main]
  workflow_dispatch:

concurrency:
  group: lab24-ci-${{ github.event.pull_request.number || github.ref }}
  cancel-in-progress: true
```

- [ ] **Step 2: Ensure public tests do not perform remote calls.** Pairwise/NeMo tests must use deterministic fallback or mocks when no secret is present.

- [ ] **Step 3: Create manual full evaluation workflow.** Trigger only `workflow_dispatch`; run Python 3.11, Qdrant service, HF model cache, full requirements, verify `OPENAI_API_KEY`, generate 50 answers, run all three phases, render blueprint, run pytest and `check_lab.py`, and upload artifacts.

- [ ] **Step 4: Add workflow input `regenerate_answers` boolean.** Default true for final evidence; if false and a committed 50-entry file exists, reuse it.

- [ ] **Step 5: Do not auto-commit artifacts.** `actions/upload-artifact@v4` stores evidence. After reviewing output we will intentionally persist final reports in one commit if they are submission deliverables.

- [ ] **Step 6: Validate workflow syntax/static shape without dispatching it.** Review YAML and GitHub workflow listing after commit; no expensive Action run is launched at this stage.

- [ ] **Step 7: Commit milestone.**

```bash
git add .github/workflows/
git commit -m "ci: add lightweight PR gate and manual full evaluation"
```

---

### Task 7: Verification, One Manual Full Eval, Bonus Review, PR

**Files:** all implementation/report files

- [ ] **Step 1: Run all offline verification available in the execution environment.**

```bash
pytest tests/ -v
python -m compileall -q src tests setup_answers.py check_lab.py config.py
```

Expected: all unit tests pass and all Python compiles.

- [ ] **Step 2: Scan graded phase files for unfinished markers.** Expected: zero unresolved implementation markers in `src/phase_*.py`.

- [ ] **Step 3: Create the PR only after offline verification.** This intentionally causes the fast PR CI to run once rather than on every implementation commit.

- [ ] **Step 4: Inspect fast CI.** If green, do not rerun it unnecessarily.

- [ ] **Step 5: Dispatch `full-lab-evaluation.yml` exactly once for the current candidate commit.** This is the first expensive OpenAI/RAGAS/NeMo evaluation.

- [ ] **Step 6: Inspect uploaded artifacts and explicit gates.** Required:
  - 50/50 answers generated.
  - `reports/ragas_50q.json` has 50 results.
  - `reports/judge_results.json` has 10 labeled evaluations.
  - `reports/guard_results.json` has 20 adversarial evaluations.
  - all public tests pass.
  - `check_lab.py` passes every check.

- [ ] **Step 7: Evaluate bonus evidence without manipulating labels.** Targets:
  - adversarial RAGAS avg < factual avg (+4),
  - Cohen kappa > 0.6 (+3),
  - guard pass >= 18/20 (+3; target 20/20).

- [ ] **Step 8: If an actual failure exists, diagnose from artifacts before changing code.** Make one consolidated fix commit, then rerun only the relevant cheap tests; dispatch a second full workflow only when the fix materially affects integration metrics.

- [ ] **Step 9: Persist reviewed generated deliverables in one intentional commit.** Then update PR; fast CI may run once more because the PR now exists.

- [ ] **Step 10: Final verification before merge.** Re-read `RUBRIC.md`, compare all 13 tasks and bonus evidence, confirm no secret is committed, confirm reports contain measured values, and merge only after green checks.

---

## Plan Self-Review

- Spec coverage: Tasks 1–13 mapped to Tasks 1–7 above; all three bonus conditions have explicit evidence gates.
- Type/interface consistency: Phase A consumes Day 18 `evaluate_ragas`; Phase B exposes `JudgeResult`; Phase C preserves assignment function signatures.
- CI constraint coverage: no automatic expensive evaluation; PR is deliberately created late; manual evaluation artifact is not auto-committed.
- Anti-cheating coverage: no human-label copy, no official adversarial ID lookup, no fabricated RAGAS or latency results.
- Dependency coverage: Day 18 `query_strategy.py` is explicitly included; `reporting.py` is copied only if retained pipeline imports require it.
