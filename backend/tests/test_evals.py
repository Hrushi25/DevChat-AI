"""
Tests for the eval framework: evaluator functions and case-file loading.
No real Gemini call or Supabase connection needed.
"""
import json
from pathlib import Path

import pytest

from app.evals.evaluators import (
    ALL_EVALUATORS,
    answer_contains_expected,
    no_empty_answer,
    response_has_sources,
    source_contains_expected,
)
from app.evals.run_eval import load_cases


# ── no_empty_answer ────────────────────────────────────────────────────────────


def test_no_empty_answer_passes_for_non_empty() -> None:
    check = no_empty_answer({"answer": "Hello there"}, {})
    assert check["passed"] is True


def test_no_empty_answer_fails_for_empty_string() -> None:
    check = no_empty_answer({"answer": ""}, {})
    assert check["passed"] is False


def test_no_empty_answer_fails_for_whitespace_only() -> None:
    check = no_empty_answer({"answer": "   "}, {})
    assert check["passed"] is False


def test_no_empty_answer_fails_when_answer_key_missing() -> None:
    check = no_empty_answer({}, {})
    assert check["passed"] is False


# ── answer_contains_expected ───────────────────────────────────────────────────


def test_answer_contains_expected_passes_when_all_present() -> None:
    case = {"expected_answer_contains": ["Devtalk AI", "FastAPI"]}
    result = {"answer": "Devtalk AI is built with FastAPI."}
    check = answer_contains_expected(result, case)
    assert check["passed"] is True


def test_answer_contains_expected_fails_when_some_missing() -> None:
    case = {"expected_answer_contains": ["Devtalk AI", "LangGraph"]}
    result = {"answer": "Devtalk AI is great."}
    check = answer_contains_expected(result, case)
    assert check["passed"] is False
    assert "LangGraph" in check["reason"]


def test_answer_contains_expected_is_case_insensitive() -> None:
    case = {"expected_answer_contains": ["devtalk ai"]}
    result = {"answer": "This is the DEVTALK AI project."}
    check = answer_contains_expected(result, case)
    assert check["passed"] is True


def test_answer_contains_expected_skips_when_list_empty() -> None:
    case = {"expected_answer_contains": []}
    result = {"answer": "anything"}
    check = answer_contains_expected(result, case)
    assert check["passed"] is True
    assert "skipped" in check["reason"]


def test_answer_contains_expected_skips_when_key_absent() -> None:
    result = {"answer": "anything"}
    check = answer_contains_expected(result, {})
    assert check["passed"] is True
    assert "skipped" in check["reason"]


# ── response_has_sources ───────────────────────────────────────────────────────


def test_response_has_sources_passes_with_sources_present() -> None:
    case = {"expected_source_contains": ["readme"]}
    result = {"sources": [{"filename": "readme.md", "preview": "intro"}]}
    check = response_has_sources(result, case)
    assert check["passed"] is True


def test_response_has_sources_fails_when_sources_empty() -> None:
    case = {"expected_source_contains": ["readme"]}
    result = {"sources": []}
    check = response_has_sources(result, case)
    assert check["passed"] is False


def test_response_has_sources_skips_when_key_absent() -> None:
    result = {"sources": []}
    check = response_has_sources(result, {})
    assert check["passed"] is True
    assert "skipped" in check["reason"]


# ── source_contains_expected ───────────────────────────────────────────────────


def test_source_contains_expected_passes_when_filename_matches() -> None:
    case = {"expected_source_contains": ["readme"]}
    result = {"sources": [{"filename": "readme.md", "preview": ""}]}
    check = source_contains_expected(result, case)
    assert check["passed"] is True


def test_source_contains_expected_passes_when_preview_matches() -> None:
    case = {"expected_source_contains": ["uploaded file"]}
    result = {"sources": [{"filename": "a.txt", "preview": "uploaded file content"}]}
    check = source_contains_expected(result, case)
    assert check["passed"] is True


def test_source_contains_expected_fails_when_text_missing() -> None:
    case = {"expected_source_contains": ["missing_keyword"]}
    result = {"sources": [{"filename": "a.txt", "preview": "unrelated content"}]}
    check = source_contains_expected(result, case)
    assert check["passed"] is False
    assert "missing_keyword" in check["reason"]


def test_source_contains_expected_skips_when_list_empty() -> None:
    case = {"expected_source_contains": []}
    result = {"sources": []}
    check = source_contains_expected(result, case)
    assert check["passed"] is True
    assert "skipped" in check["reason"]


# ── ALL_EVALUATORS registry ────────────────────────────────────────────────────


def test_all_evaluators_has_four_entries() -> None:
    assert len(ALL_EVALUATORS) == 4


def test_all_evaluators_are_callable() -> None:
    for ev in ALL_EVALUATORS:
        assert callable(ev)


def test_all_evaluators_return_required_keys() -> None:
    result = {"answer": "hello", "sources": []}
    case: dict = {}
    for ev in ALL_EVALUATORS:
        check = ev(result, case)
        assert "evaluator" in check
        assert "passed" in check
        assert "reason" in check
        assert isinstance(check["passed"], bool)


# ── load_cases ─────────────────────────────────────────────────────────────────


def test_load_cases_parses_valid_json(tmp_path: Path) -> None:
    data = [{"id": "c1", "question": "hello", "expected_answer_contains": []}]
    f = tmp_path / "cases.json"
    f.write_text(json.dumps(data))
    cases = load_cases(str(f))
    assert len(cases) == 1
    assert cases[0]["id"] == "c1"


def test_load_cases_raises_for_missing_file() -> None:
    with pytest.raises(FileNotFoundError):
        load_cases("/nonexistent/path/cases.json")


def test_load_cases_raises_for_non_array_json(tmp_path: Path) -> None:
    f = tmp_path / "bad.json"
    f.write_text('{"id": "not-a-list"}')
    with pytest.raises(ValueError, match="JSON array"):
        load_cases(str(f))


def test_load_cases_parses_bundled_rag_basic_json() -> None:
    bundled = Path(__file__).parent.parent / "app" / "evals" / "cases" / "rag_basic.json"
    cases = load_cases(str(bundled))
    assert len(cases) > 0
    for c in cases:
        assert "id" in c
        assert "question" in c


# ── integration: eval runner on local provider ─────────────────────────────────


@pytest.mark.asyncio
async def test_run_all_smoke_cases_pass_with_local_provider() -> None:
    """Smoke cases (no content checks) should always pass with the local echo provider."""
    from app.evals.run_eval import run_all

    smoke_cases = [
        {
            "id": "smoke_1",
            "question": "Hello",
            "expected_answer_contains": [],
            "tags": ["smoke"],
        },
        {
            "id": "smoke_2",
            "question": "What can you do?",
            "tags": ["smoke"],
        },
    ]
    exit_code = await run_all(smoke_cases, provider="local")
    assert exit_code == 0


@pytest.mark.asyncio
async def test_run_all_returns_nonzero_when_case_fails() -> None:
    """A case whose expected answer is impossible with the local provider should fail."""
    from app.evals.run_eval import run_all

    failing_cases = [
        {
            "id": "impossible_check",
            "question": "Say hello",
            "expected_answer_contains": ["THIS_STRING_WILL_NEVER_APPEAR_IN_ECHO"],
            "tags": ["test"],
        }
    ]
    exit_code = await run_all(failing_cases, provider="local")
    assert exit_code == 1


@pytest.mark.asyncio
async def test_run_all_tag_filter_excludes_non_matching() -> None:
    """--tags filter keeps only matching cases; returns 0 when all pass."""
    from app.evals.run_eval import run_all

    cases = [
        {
            "id": "tagged_smoke",
            "question": "Hi",
            "expected_answer_contains": [],
            "tags": ["smoke"],
        },
        {
            "id": "tagged_quality",
            "question": "explain architecture",
            "expected_answer_contains": ["IMPOSSIBLE"],
            "tags": ["quality"],
        },
    ]
    exit_code = await run_all(cases, provider="local", tag_filter="smoke")
    assert exit_code == 0
