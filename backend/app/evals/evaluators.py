"""
Eval check functions.

Each evaluator takes (result, case) and returns an EvalCheck dict.
  result  — {"answer": str, "sources": list[dict]}
  case    — one entry from a JSON eval-case file

Evaluators are skipped (pass=True) when the case has no expectation for that
dimension, so offline/smoke runs don't spuriously fail quality checks.
"""
from typing import Any

EvalCheck = dict[str, Any]  # {"evaluator": str, "passed": bool, "reason": str}


def answer_contains_expected(result: dict[str, Any], case: dict[str, Any]) -> EvalCheck:
    expected: list[str] = case.get("expected_answer_contains") or []
    if not expected:
        return _skip("answer_contains_expected", "no expected_answer_contains in case")
    answer = result.get("answer", "")
    missing = [e for e in expected if e.lower() not in answer.lower()]
    if missing:
        return _fail("answer_contains_expected", f"missing in answer: {missing}")
    return _pass("answer_contains_expected", f"all {len(expected)} expected string(s) found")


def response_has_sources(result: dict[str, Any], case: dict[str, Any]) -> EvalCheck:
    if "expected_source_contains" not in case:
        return _skip("response_has_sources", "no expected_source_contains in case")
    sources: list[dict] = result.get("sources") or []
    if not sources:
        return _fail("response_has_sources", "no sources returned")
    return _pass("response_has_sources", f"{len(sources)} source(s) returned")


def source_contains_expected(result: dict[str, Any], case: dict[str, Any]) -> EvalCheck:
    expected: list[str] = case.get("expected_source_contains") or []
    if not expected:
        return _skip("source_contains_expected", "no expected_source_contains in case")
    sources: list[dict] = result.get("sources") or []
    combined = " ".join(
        f"{s.get('filename', '')} {s.get('preview', '')}" for s in sources
    ).lower()
    missing = [e for e in expected if e.lower() not in combined]
    if missing:
        return _fail("source_contains_expected", f"not found in source metadata: {missing}")
    return _pass("source_contains_expected", "all expected source strings found")


def no_empty_answer(result: dict[str, Any], case: dict[str, Any]) -> EvalCheck:
    answer = result.get("answer", "")
    if not answer or not answer.strip():
        return _fail("no_empty_answer", "answer is empty or whitespace-only")
    return _pass("no_empty_answer", f"answer has {len(answer)} chars")


# ── Registry ───────────────────────────────────────────────────────────────────

ALL_EVALUATORS = [
    no_empty_answer,
    answer_contains_expected,
    response_has_sources,
    source_contains_expected,
]


# ── Helpers ────────────────────────────────────────────────────────────────────


def _pass(name: str, reason: str) -> EvalCheck:
    return {"evaluator": name, "passed": True, "reason": reason}


def _fail(name: str, reason: str) -> EvalCheck:
    return {"evaluator": name, "passed": False, "reason": reason}


def _skip(name: str, reason: str) -> EvalCheck:
    return {"evaluator": name, "passed": True, "reason": f"skipped — {reason}"}
