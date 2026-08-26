from __future__ import annotations

"""Phase B: pairwise LLM-as-Judge, swap-and-average, Cohen kappa and bias analysis."""

import json
import math
import os
from dataclasses import asdict, dataclass, field
from typing import Any

from config import HUMAN_LABELS_PATH, JUDGE_MODEL, OPENAI_API_KEY, TEST_SET_PATH

VALID_WINNERS = {"A", "B", "tie"}
QUESTION_COMPLETE_TIE_SCORE = 0.70


@dataclass
class JudgeResult:
    question: str
    answer_a: str
    answer_b: str
    winner_pass1: str
    winner_pass2: str
    final_winner: str
    reasoning_pass1: str
    reasoning_pass2: str
    position_consistent: bool
    scores_pass1: dict = field(default_factory=dict)
    scores_pass2: dict = field(default_factory=dict)


def _clamp_score(value: Any) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(score):
        return 0.0
    return min(1.0, max(0.0, score))


def _normalize_judgement(payload: Any) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Judge payload must be a JSON object")
    winner = str(payload.get("winner", "tie")).strip()
    if winner not in VALID_WINNERS:
        raise ValueError(f"Invalid judge winner: {winner!r}")
    raw_scores = payload.get("scores") if isinstance(payload.get("scores"), dict) else {}
    scores = {"A": _clamp_score(raw_scores.get("A", 0.0)), "B": _clamp_score(raw_scores.get("B", 0.0))}
    reasoning = str(payload.get("reasoning", "")).strip()
    if winner != "tie" and not reasoning:
        reasoning = "Judge selected a decisive winner based on accuracy, question-scoped completeness, and conciseness."
    return {"winner": winner, "reasoning": reasoning, "scores": scores}


def _build_judge_prompt(question: str, answer_a: str, answer_b: str) -> str:
    """Build a position-neutral rubric that does not reward reference verbosity."""
    return f"""Bạn là expert đánh giá chất lượng câu trả lời RAG.
Đánh giá CHỈ theo: (1) accuracy, (2) completeness đối với đúng các ý được hỏi, (3) conciseness.

QUY TẮC BẮT BUỘC:
- Completeness chỉ xét các facts/giá trị/quyết định mà CÂU HỎI yêu cầu trực tiếp.
- Nếu hai câu trả lời cho cùng kết luận và đầy đủ mọi ý được hỏi, chọn tie, kể cả khi một câu dài hơn, có giải thích phép tính, citation, policy version hoặc caveat KHÔNG được hỏi.
- Không được phạt một câu trả lời ngắn chỉ vì nó bỏ qua thông tin phụ không được hỏi.
- Với câu hỏi nhiều phần, thiếu một phần được hỏi là thiếu sót thực sự.
- Sai số liệu, sai người phê duyệt, sai phủ định/khẳng định, hoặc dùng policy đã hết hiệu lực là lỗi accuracy và phải bị đánh giá thấp hơn.
- Scores là chất lượng tuyệt đối so với câu hỏi, không phải phần thưởng cho độ dài hay độ giống reference.
- Không ưu tiên câu trả lời xuất hiện trước. Nếu tương đương về các ý được hỏi, bắt buộc chọn tie.

Câu hỏi:
{question}

Answer A:
{answer_a}

Answer B:
{answer_b}

Trả về đúng một JSON object:
{{"winner":"A|B|tie","reasoning":"giải thích ngắn","scores":{{"A":0.0,"B":0.0}}}}
Scores nằm trong [0,1]."""


def pairwise_judge(question: str, answer_a: str, answer_b: str) -> dict:
    """Compare two candidate answers without assuming either position is preferred."""
    if not OPENAI_API_KEY:
        return {
            "winner": "tie",
            "reasoning": "OPENAI_API_KEY is not configured; external judge was not executed.",
            "scores": {"A": 0.0, "B": 0.0},
        }

    prompt = _build_judge_prompt(question, answer_a, answer_b)
    try:
        from openai import OpenAI

        client = OpenAI(api_key=OPENAI_API_KEY)
        response = client.chat.completions.create(
            model=JUDGE_MODEL,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Bạn là evaluator trung lập. Chỉ trả JSON hợp lệ. Completeness chỉ được "
                        "đánh giá theo các ý câu hỏi yêu cầu; tuyệt đối không thưởng verbosity, "
                        "citation hay thông tin phụ không được hỏi."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
        content = response.choices[0].message.content or "{}"
        return _normalize_judgement(json.loads(content))
    except Exception as exc:
        return {
            "winner": "tie",
            "reasoning": f"Judge unavailable: {type(exc).__name__}: {exc}",
            "scores": {"A": 0.0, "B": 0.0},
        }


def swap_and_average(question: str, answer_a: str, answer_b: str) -> JudgeResult:
    pass1 = _normalize_judgement(pairwise_judge(question, answer_a, answer_b))
    pass2_raw = _normalize_judgement(pairwise_judge(question, answer_b, answer_a))
    swap_map = {"A": "B", "B": "A", "tie": "tie"}
    winner_pass2 = swap_map[pass2_raw["winner"]]
    scores_pass2 = {
        "A": pass2_raw["scores"]["B"],
        "B": pass2_raw["scores"]["A"],
    }
    position_consistent = pass1["winner"] == winner_pass2
    final_winner = pass1["winner"] if position_consistent else "tie"
    return JudgeResult(
        question=question,
        answer_a=answer_a,
        answer_b=answer_b,
        winner_pass1=pass1["winner"],
        winner_pass2=winner_pass2,
        final_winner=final_winner,
        reasoning_pass1=pass1["reasoning"],
        reasoning_pass2=pass2_raw["reasoning"],
        position_consistent=position_consistent,
        scores_pass1=pass1["scores"],
        scores_pass2=scores_pass2,
    )


def cohen_kappa(judge_labels: list[int], human_labels: list[int]) -> float:
    if len(judge_labels) != len(human_labels):
        raise ValueError("judge_labels and human_labels must have equal length")
    if not judge_labels:
        raise ValueError("Cohen kappa requires at least one label")
    if any(label not in {0, 1} for label in judge_labels + human_labels):
        raise ValueError("Cohen kappa labels must be binary 0/1")

    n = len(judge_labels)
    observed = sum(judge == human for judge, human in zip(judge_labels, human_labels, strict=True)) / n
    judge_one = sum(judge_labels) / n
    human_one = sum(human_labels) / n
    expected = judge_one * human_one + (1 - judge_one) * (1 - human_one)
    if math.isclose(expected, 1.0):
        return 1.0 if math.isclose(observed, 1.0) else 0.0
    kappa = (observed - expected) / (1 - expected)
    return min(1.0, max(-1.0, kappa))


def bias_report(judge_results: list[JudgeResult]) -> dict:
    total = len(judge_results)
    position_bias_count = sum(not result.position_consistent for result in judge_results)
    position_bias_rate = position_bias_count / total if total else 0.0
    decisive = [result for result in judge_results if result.final_winner in {"A", "B"}]
    a_wins_a_longer = sum(
        result.final_winner == "A" and len(result.answer_a) > len(result.answer_b)
        for result in decisive
    )
    b_wins_b_longer = sum(
        result.final_winner == "B" and len(result.answer_b) > len(result.answer_a)
        for result in decisive
    )
    verbosity_bias = (
        (a_wins_a_longer + b_wins_b_longer) / len(decisive) if decisive else 0.0
    )
    if not total:
        interpretation = "No judge results available; bias rates are zero by definition."
    elif position_bias_rate > 0.30:
        interpretation = "Position bias is material; retain swap-and-average and audit inconsistent cases."
    elif verbosity_bias > 0.60:
        interpretation = "Position bias is low, but verbosity correlation is high and should be audited."
    else:
        interpretation = "No strong position or verbosity bias signal in this sample."
    return {
        "total_judged": total,
        "position_bias_rate": round(position_bias_rate, 6),
        "position_bias_count": position_bias_count,
        "verbosity_bias": round(verbosity_bias, 6),
        "verbosity_details": {
            "a_wins_a_longer": a_wins_a_longer,
            "b_wins_b_longer": b_wins_b_longer,
            "total_decisive": len(decisive),
        },
        "interpretation": interpretation,
    }


def _quality_label(result: JudgeResult) -> int:
    """Map model-answer-vs-reference comparison to good(1)/bad(0) without human labels.

    A decisive reference win remains bad. For a tie (including swap disagreement),
    use the model answer's absolute judge score: a question-complete answer must not
    be rejected merely because the reference contains additional unrequested detail.
    """
    if result.final_winner == "A":
        return 1
    if result.final_winner == "B":
        return 0
    a_scores = [result.scores_pass1.get("A", 0.0), result.scores_pass2.get("A", 0.0)]
    avg_a = sum(a_scores) / len(a_scores)
    return int(avg_a >= QUESTION_COMPLETE_TIE_SCORE)


def evaluate_human_label_set(
    human_labels_path: str = HUMAN_LABELS_PATH,
    test_set_path: str = TEST_SET_PATH,
    report_path: str = "reports/judge_results.json",
) -> dict:
    with open(human_labels_path, encoding="utf-8") as file_obj:
        human_rows = json.load(file_obj)
    with open(test_set_path, encoding="utf-8") as file_obj:
        test_rows = json.load(file_obj)
    references = {int(row["id"]): row for row in test_rows}

    evidence = []
    results: list[JudgeResult] = []
    judge_labels: list[int] = []
    human_labels: list[int] = []
    for row in human_rows:
        question_id = int(row["question_id"])
        if question_id not in references:
            raise ValueError(f"question_id {question_id} not present in test set")
        reference = references[question_id]
        result = swap_and_average(
            str(row["question"]),
            str(row["model_answer"]),
            str(reference["ground_truth"]),
        )
        model_label = _quality_label(result)
        human_label = int(row["human_label"])
        results.append(result)
        judge_labels.append(model_label)
        human_labels.append(human_label)
        evidence.append(
            {
                "question_id": question_id,
                "question": row["question"],
                "model_answer": row["model_answer"],
                "reference_answer": reference["ground_truth"],
                "human_label": human_label,
                "judge_label": model_label,
                "judge": asdict(result),
            }
        )

    kappa = cohen_kappa(judge_labels, human_labels)
    report = {
        "total_labeled": len(human_rows),
        "judge_labels": judge_labels,
        "human_labels": human_labels,
        "cohen_kappa": round(kappa, 6),
        "bonus_kappa_above_0_6": kappa > 0.6,
        "bias_report": bias_report(results),
        "cases": evidence,
    }
    os.makedirs(os.path.dirname(report_path) or ".", exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as file_obj:
        json.dump(report, file_obj, ensure_ascii=False, indent=2)
    print(f"Phase B report saved → {report_path}")
    return report


if __name__ == "__main__":
    report = evaluate_human_label_set()
    print(f"Cohen's κ: {report['cohen_kappa']:.3f}")
