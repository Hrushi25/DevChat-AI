"""
Eval runner — runs JSON eval cases through the chat graph and reports pass/fail.

Usage:
    cd backend
    python -m app.evals.run_eval --case-file app/evals/cases/rag_basic.json
    python -m app.evals.run_eval --case-file app/evals/cases/rag_basic.json --provider gemini
    python -m app.evals.run_eval --case-file app/evals/cases/rag_basic.json --tags smoke

LangSmith logging is automatic when LANGSMITH_TRACING=true and LANGSMITH_API_KEY is set.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.evals.evaluators import ALL_EVALUATORS


def load_cases(path: str) -> list[dict[str, Any]]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"case file not found: {path}")
    with p.open() as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError("case file must be a JSON array")
    return data


async def _run_case(case: dict[str, Any], provider: str) -> dict[str, Any]:
    from app.services.graphs.chat_graph import chat_graph

    return await chat_graph.ainvoke({
        "message": case["question"],
        "messages": None,
        "file_context": case.get("file_context"),
        "file_id": None,
        "user_id": settings.DEV_USER_ID,
        "chat_id_for_rag": None,
        "rag_top_k": 4,
        "provider": provider,
        "reply": None,
        "usage": None,
        "error": None,
        "error_status": None,
        "tool_calls": [],
        "tool_results": [],
        "retrieved_context": None,
        "sources": [],
        "rag_metadata": None,
        "github_context": None,
        "model_tool_calls": [],
        "model_tool_results": [],
        "tools_called_by_model": [],
        "native_tool_calling_used": False,
    })


def _build_eval_result(graph_result: dict[str, Any]) -> dict[str, Any]:
    return {
        "answer": graph_result.get("reply") or "",
        "sources": graph_result.get("sources") or [],
        "error": graph_result.get("error"),
    }


def _run_evaluators(eval_result: dict[str, Any], case: dict[str, Any]) -> list[dict[str, Any]]:
    return [ev(eval_result, case) for ev in ALL_EVALUATORS]


def _try_log_langsmith(
    client: Any,
    case: dict[str, Any],
    eval_result: dict[str, Any],
    checks: list[dict[str, Any]],
    case_passed: bool,
) -> None:
    try:
        client.create_run(
            name=f"eval-{case.get('id', 'unknown')}",
            inputs={
                "question": case["question"],
                "file_context": case.get("file_context"),
            },
            outputs={
                "answer": eval_result["answer"],
                "sources": eval_result["sources"],
            },
            run_type="chain",
            project_name=settings.LANGSMITH_PROJECT,
            tags=case.get("tags", []),
            extra={"checks": checks, "passed": case_passed},
        )
    except Exception:
        pass


async def run_all(
    cases: list[dict[str, Any]],
    provider: str,
    tag_filter: str | None = None,
) -> int:
    """Run all eval cases. Returns 0 when all pass, 1 when any fail."""
    from app.services.observability.langsmith import is_langsmith_enabled

    if tag_filter:
        cases = [c for c in cases if tag_filter in (c.get("tags") or [])]
        if not cases:
            print(f"No cases matched tag filter '{tag_filter}'")
            return 0

    langsmith_client = None
    if is_langsmith_enabled():
        try:
            from langsmith import Client  # type: ignore[import]
            langsmith_client = Client()
        except ImportError:
            pass

    total = 0
    passed = 0

    for case in cases:
        total += 1
        case_id = case.get("id", f"case-{total}")
        print(f"\n── {case_id} {'─' * max(0, 44 - len(case_id))}")
        print(f"  Q: {case['question']}")

        graph_result = await _run_case(case, provider)
        eval_result = _build_eval_result(graph_result)

        if eval_result["error"]:
            print(f"  ERROR: {eval_result['error']}")
            checks: list[dict[str, Any]] = [
                {"evaluator": "graph_error", "passed": False, "reason": eval_result["error"]}
            ]
        else:
            answer = eval_result["answer"]
            print(f"  A: {answer[:120]}{'...' if len(answer) > 120 else ''}")
            checks = _run_evaluators(eval_result, case)

        case_passed = all(c["passed"] for c in checks)
        if case_passed:
            passed += 1

        for c in checks:
            icon = "✓" if c["passed"] else "✗"
            print(f"  {icon} {c['evaluator']}: {c['reason']}")

        if langsmith_client:
            _try_log_langsmith(langsmith_client, case, eval_result, checks, case_passed)

    failed = total - passed
    print(f"\n{'─' * 48}")
    print(f"Results: {passed}/{total} passed", end="")
    if failed:
        print(f"  ({failed} failed)")
    else:
        print()

    return 0 if failed == 0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run eval cases against the chat graph",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Example:\n  python -m app.evals.run_eval --case-file app/evals/cases/rag_basic.json",
    )
    parser.add_argument("--case-file", required=True, help="Path to JSON eval case file")
    parser.add_argument(
        "--provider",
        default=settings.DEFAULT_AI_PROVIDER,
        help=f"AI provider (default: {settings.DEFAULT_AI_PROVIDER})",
    )
    parser.add_argument(
        "--tags",
        default=None,
        help="Only run cases that include this tag (e.g. --tags smoke)",
    )
    args = parser.parse_args()

    cases = load_cases(args.case_file)
    print(f"Loaded {len(cases)} case(s) from {args.case_file}")
    print(f"Provider: {args.provider}")
    if args.tags:
        print(f"Tag filter: {args.tags}")

    exit_code = asyncio.run(run_all(cases, args.provider, tag_filter=args.tags))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
