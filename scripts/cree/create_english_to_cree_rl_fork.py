#!/usr/bin/env python3
"""Create an English-to-Cree-only Cree RL training fork."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.cree.create_balanced_cree_showcase_rl import (
    build_balanced_showcase,
    build_eval_probe,
    read_jsonl,
    write_jsonl,
    write_report,
)

DEFAULT_DATA_DIR = ROOT_DIR / "data" / "cree_goal_run_20260624_full_dictionary" / "training_datasets"
DEFAULT_INPUT = DEFAULT_DATA_DIR / "rl_tasks_synthetic_expanded.jsonl"
DEFAULT_OUTPUT = DEFAULT_DATA_DIR / "rl_tasks_synthetic_expanded_english_to_cree.jsonl"
DEFAULT_EVAL_OUTPUT = DEFAULT_DATA_DIR / "rl_tasks_synthetic_expanded_english_to_cree_eval.jsonl"
DEFAULT_REPORT = DEFAULT_DATA_DIR / "rl_tasks_synthetic_expanded_english_to_cree_report.json"


def _task_type(row: dict[str, Any]) -> str:
    info = row.get("info") or {}
    return str(row.get("task_type") or row.get("task") or info.get("task_type") or "").strip().lower()


def _direction(row: dict[str, Any]) -> str:
    info = row.get("info") or {}
    metadata = row.get("metadata") or {}
    return str(row.get("direction") or info.get("direction") or metadata.get("direction") or "").strip().lower()


def is_english_to_cree(row: dict[str, Any]) -> bool:
    """Return True for source-bounded English headword to Cree-answer tasks."""

    return _task_type(row) == "word_translation" and _direction(row) == "english_to_cree"


def _counts(rows: list[dict[str, Any]], getter) -> dict[str, int]:
    return dict(Counter(getter(row) for row in rows))


def build_english_to_cree_fork(
    rows: list[dict[str, Any]],
    *,
    seed: int = 1865,
    eval_records: int = 2048,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Filter source RL rows to English-to-Cree and build train/eval JSONL rows."""

    selected = [row for row in rows if is_english_to_cree(row)]
    if not selected:
        raise ValueError("No English-to-Cree word_translation rows found")

    train_rows, balance_report = build_balanced_showcase(selected, seed=seed)
    eval_rows = build_eval_probe(selected, max_records=eval_records, seed=seed)

    report: dict[str, Any] = {
        "fork": "english_to_cree",
        "source_records": len(rows),
        "selected_records": len(selected),
        "rejected_records": len(rows) - len(selected),
        "seed": seed,
        "eval_records_requested": eval_records,
        "selected_task_type_counts": _counts(selected, _task_type),
        "selected_direction_counts": _counts(selected, _direction),
        "train_records": len(train_rows),
        "eval_records": len(eval_rows),
        "train_task_type_counts": _counts(train_rows, _task_type),
        "train_direction_counts": _counts(train_rows, _direction),
        "eval_task_type_counts": _counts(eval_rows, _task_type),
        "eval_direction_counts": _counts(eval_rows, _direction),
        "balance_report": balance_report,
    }
    return train_rows, eval_rows, report


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Source expanded Cree RL JSONL.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="English-to-Cree train JSONL.")
    parser.add_argument("--eval-output", type=Path, default=DEFAULT_EVAL_OUTPUT, help="English-to-Cree eval JSONL.")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT, help="Fork summary report JSON.")
    parser.add_argument("--eval-records", type=int, default=2048, help="Rows to write to eval probe.")
    parser.add_argument("--seed", type=int, default=1865, help="Deterministic shuffle/interleave seed.")
    return parser


def main() -> int:
    args = _build_parser().parse_args()
    rows = read_jsonl(args.input)
    train_rows, eval_rows, report = build_english_to_cree_fork(
        rows,
        seed=args.seed,
        eval_records=args.eval_records,
    )
    write_jsonl(args.output, train_rows)
    write_jsonl(args.eval_output, eval_rows)
    write_report(args.report, report)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
