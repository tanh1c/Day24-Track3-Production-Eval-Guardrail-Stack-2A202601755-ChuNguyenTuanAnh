from __future__ import annotations

"""Phase A: RAGAS production evaluation for the 50-question benchmark."""

import json
import math
import os
from dataclasses import asdict, dataclass, is_dataclass
from typing import Any

from config import ANSWERS_PATH, TEST_SET_PATH

Distribution = str
DISTRIBUTIONS = ("factual", "multi_hop", "adversarial")
METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")

DIAGNOSTIC_TREE = {
    "faithfulness": (
        "Generation contains claims that are not sufficiently grounded in retrieved evidence.",
        "Tighten the grounded-answer prompt, lower generation freedom, and require evidence-backed claims.",
    ),
    "answer_relevancy": (
        "The answer does not directly address the requested fact or decision.",
        "Use a stricter answer format and return the requested quantity or decision first.",
    ),
    "context_precision": (
        "The final context contains irrelevant or conflicting chunks.",
        "Improve reranking, version metadata filtering, and reduce noisy final context.",
    ),
    "context_recall": (
        "Retrieval missed one or more facts required by the reference answer.",
        "Improve chunking, hybrid recall, query decomposition, or parent-context expansion.",
    ),
}


@dataclass
class RagasResult:
    question_id: int
    distribution: Distribution
    question: str
    answer: str
    contexts: list[str]
    ground_truth: str
    faithfulness: float
    answer_relevancy: float
    context_precision: float
    context_recall: float

    @property
    def avg_score(self) -> float:
        return (
            self.faithfulness
            + self.answer_relevancy
            + self.context_precision
            + self.context_recall
        ) / 4.0

    @property
    def worst_metric(self) -> str:
        scores = {
            "faithfulness": self.faithfulness,
            "answer_relevancy": self.answer_relevancy,
            "context_precision": self.context_precision,
            "context_recall": self.context_recall,
        }
        return min(METRICS, key=lambda metric: (scores[metric], METRICS.index(metric)))


def load_test_set_50q(path: str = TEST_SET_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as file_obj:
        return json.load(file_obj)


def load_answers(path: str = ANSWERS_PATH) -> list[dict]:
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"answers_50q.json không tìm thấy tại {path}\n"
            "→ Chạy trước: python setup_answers.py"
        )
    with open(path, encoding="utf-8") as file_obj:
        return json.load(file_obj)


def group_by_distribution(test_set: list[dict]) -> dict[str, list[dict]]:
    """Group benchmark rows into exactly the three official distributions."""
    groups: dict[str, list[dict]] = {distribution: [] for distribution in DISTRIBUTIONS}
    for index, item in enumerate(test_set):
        distribution = item.get("distribution")
        if distribution not in groups:
            raise ValueError(
                f"Unknown distribution at index {index}: {distribution!r}; "
                f"expected one of {DISTRIBUTIONS}"
            )
        groups[distribution].append(item)
    return groups


def _safe_metric(value: Any, metric: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid RAGAS metric {metric}: {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Non-finite RAGAS metric {metric}: {parsed}")
    if parsed < -1e-9 or parsed > 1.0 + 1e-9:
        raise ValueError(f"RAGAS metric {metric} outside [0, 1]: {parsed}")
    return min(1.0, max(0.0, parsed))


def _field(record: Any, name: str) -> Any:
    if isinstance(record, dict):
        return record.get(name)
    return getattr(record, name, None)


def run_ragas_50q(answers: list[dict]) -> list[RagasResult]:
    """Run four RAGAS metrics once over all provided benchmark answers."""
    if not answers:
        return []

    required = {"id", "distribution", "question", "answer", "contexts", "ground_truth"}
    for index, item in enumerate(answers):
        missing = required - set(item)
        if missing:
            raise ValueError(f"Answer row {index} missing keys: {sorted(missing)}")
        if item["distribution"] not in DISTRIBUTIONS:
            raise ValueError(f"Answer row {index} has invalid distribution: {item['distribution']!r}")
        if not isinstance(item["contexts"], list):
            raise ValueError(f"Answer row {index} contexts must be a list")

    from src.m4_eval import evaluate_ragas

    raw = evaluate_ragas(
        [item["question"] for item in answers],
        [item["answer"] for item in answers],
        [item["contexts"] for item in answers],
        [item["ground_truth"] for item in answers],
    )
    per_question = raw.get("per_question", []) if isinstance(raw, dict) else []
    if len(per_question) != len(answers):
        raise ValueError(
            "RAGAS returned an unexpected number of per-question rows: "
            f"{len(per_question)} != {len(answers)}"
        )

    results: list[RagasResult] = []
    for item, evaluated in zip(answers, per_question, strict=True):
        metrics = {metric: _safe_metric(_field(evaluated, metric), metric) for metric in METRICS}
        results.append(
            RagasResult(
                question_id=int(item["id"]),
                distribution=str(item["distribution"]),
                question=str(item["question"]),
                answer=str(item["answer"]),
                contexts=[str(context) for context in item["contexts"]],
                ground_truth=str(item["ground_truth"]),
                **metrics,
            )
        )
    return results


def bottom_10(results: list[RagasResult]) -> list[dict]:
    """Return up to ten lowest-scoring questions with actionable diagnosis."""
    ordered = sorted(results, key=lambda result: (result.avg_score, result.question_id))[:10]
    output: list[dict] = []
    for rank, result in enumerate(ordered, start=1):
        diagnosis, suggested_fix = DIAGNOSTIC_TREE[result.worst_metric]
        output.append(
            {
                "rank": rank,
                "question_id": result.question_id,
                "distribution": result.distribution,
                "question": result.question,
                "avg_score": round(result.avg_score, 6),
                "worst_metric": result.worst_metric,
                "diagnosis": diagnosis,
                "suggested_fix": suggested_fix,
            }
        )
    return output


def cluster_analysis(results: list[RagasResult]) -> dict:
    """Build a worst-metric × distribution failure matrix and dominant cluster."""
    matrix = {
        metric: {distribution: 0 for distribution in DISTRIBUTIONS}
        for metric in METRICS
    }
    for result in results:
        if result.distribution not in DISTRIBUTIONS:
            raise ValueError(f"Unknown distribution in result: {result.distribution!r}")
        matrix[result.worst_metric][result.distribution] += 1

    distribution_totals = {
        distribution: sum(matrix[metric][distribution] for metric in METRICS)
        for distribution in DISTRIBUTIONS
    }
    metric_totals = {
        metric: sum(matrix[metric].values())
        for metric in METRICS
    }
    dominant_distribution = max(
        DISTRIBUTIONS,
        key=lambda distribution: (distribution_totals[distribution], -DISTRIBUTIONS.index(distribution)),
    )
    dominant_metric = max(
        METRICS,
        key=lambda metric: (metric_totals[metric], -METRICS.index(metric)),
    )
    _, suggested_fix = DIAGNOSTIC_TREE[dominant_metric]
    insight = (
        f"Distribution '{dominant_distribution}' có nhiều worst-metric failures nhất "
        f"({distribution_totals[dominant_distribution]}). Metric '{dominant_metric}' "
        f"là failure mode chủ đạo ({metric_totals[dominant_metric]}). Gợi ý: {suggested_fix}"
    )
    return {
        "matrix": matrix,
        "distribution_totals": distribution_totals,
        "metric_totals": metric_totals,
        "dominant_failure_distribution": dominant_distribution,
        "dominant_failure_metric": dominant_metric,
        "insight": insight,
    }


def save_phase_a_report(
    results: list[RagasResult],
    clusters: dict,
    path: str = "reports/ragas_50q.json",
) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    per_distribution: dict[str, dict] = {}
    for distribution in DISTRIBUTIONS:
        subset = [result for result in results if result.distribution == distribution]
        if not subset:
            per_distribution[distribution] = {
                "count": 0,
                **{metric: 0.0 for metric in METRICS},
                "avg_score": 0.0,
            }
            continue
        per_distribution[distribution] = {
            "count": len(subset),
            **{
                metric: round(sum(getattr(result, metric) for result in subset) / len(subset), 6)
                for metric in METRICS
            },
            "avg_score": round(sum(result.avg_score for result in subset) / len(subset), 6),
        }

    factual_avg = per_distribution["factual"]["avg_score"]
    adversarial_avg = per_distribution["adversarial"]["avg_score"]
    report = {
        "total_questions": len(results),
        "per_distribution": per_distribution,
        "failure_clusters": clusters,
        "bottom_10": bottom_10(results),
        "bonus": {
            "adversarial_avg_below_factual": adversarial_avg < factual_avg,
            "factual_avg_score": factual_avg,
            "adversarial_avg_score": adversarial_avg,
        },
    }
    with open(path, "w", encoding="utf-8") as file_obj:
        json.dump(report, file_obj, ensure_ascii=False, indent=2)
    print(f"Phase A report saved → {path}")


def main() -> None:
    test_set = load_test_set_50q()
    groups = group_by_distribution(test_set)
    print(f"Loaded {len(test_set)} questions: " + ", ".join(f"{k}={len(v)}" for k, v in groups.items()))
    results = run_ragas_50q(load_answers())
    clusters = cluster_analysis(results)
    save_phase_a_report(results, clusters)
    print(clusters["insight"])


if __name__ == "__main__":
    main()
