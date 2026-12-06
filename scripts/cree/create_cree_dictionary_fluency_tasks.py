#!/usr/bin/env python3
"""Create dictionary-grounded Cree fluency RL tasks."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any, Iterable

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DATA_DIR = ROOT_DIR / "data" / "cree_goal_run_20260624_full_dictionary" / "training_datasets"
DEFAULT_QA_INPUT = DEFAULT_DATA_DIR / "qa_pairs_all.jsonl"
DEFAULT_RULES = ROOT_DIR / "data" / "cree_grammar_frontmatter_full_20260626" / "rl_training_rules" / "all_rl_rules.json"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "dakota_rl_training" / "datasets"

FLUENCY_TASK_TYPE = "dictionary_grounded_fluency"
DEFAULT_FORBIDDEN_TERMS = [
    "I do not know",
    "not in the source",
    "unsupported",
    "cannot determine",
    "no dictionary entry",
]


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: invalid JSONL record") from exc
    return rows


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True))
            handle.write("\n")


def build_cree_fluency_tasks(
    qa_rows: Iterable[dict[str, Any]],
    *,
    rules_path: Path | None = None,
    max_source_rows: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build source-bounded fluency tasks from English-to-Cree Q&A anchors."""
    anchors = [_anchor_from_qa_row(row) for row in qa_rows if _is_english_to_cree(row)]
    if max_source_rows is not None:
        if max_source_rows < 0:
            raise ValueError("max_source_rows must be >= 0")
        anchors = anchors[:max_source_rows]
    if len(anchors) < 2:
        raise ValueError("At least two English-to-Cree Q&A rows are required for fluency composition.")

    rules = _load_rules(rules_path)
    tasks: list[dict[str, Any]] = []
    for index in range(len(anchors) - 1):
        first = anchors[index]
        second = anchors[index + 1]
        rule = rules[index % len(rules)] if rules else {}
        tasks.extend(_tasks_for_anchor_pair(index, first, second, rule))

    report = _build_report(anchors, tasks, rules)
    return tasks, report


def write_task_files(
    tasks: list[dict[str, Any]],
    report: dict[str, Any],
    output_dir: Path,
    *,
    eval_fraction: float = 0.10,
    seed: int = 1865,
) -> dict[str, Path]:
    if not tasks:
        raise ValueError("No fluency tasks to write.")
    if eval_fraction < 0 or eval_fraction >= 1:
        raise ValueError("eval_fraction must be >= 0 and < 1.")

    shuffled = list(tasks)
    random.Random(seed).shuffle(shuffled)
    eval_count = 0
    if eval_fraction > 0 and len(shuffled) > 1:
        eval_count = max(1, int(round(len(shuffled) * eval_fraction)))
    eval_rows = shuffled[:eval_count]
    train_rows = shuffled[eval_count:] or shuffled

    paths = {
        "complete": output_dir / "cree_fluency_tasks_complete.jsonl",
        "train": output_dir / "cree_fluency_tasks_train.jsonl",
        "eval": output_dir / "cree_fluency_tasks_eval.jsonl",
        "sample": output_dir / "cree_fluency_tasks_sample.json",
        "report": output_dir / "cree_fluency_tasks_report.json",
    }
    write_jsonl(paths["complete"], tasks)
    write_jsonl(paths["train"], train_rows)
    write_jsonl(paths["eval"], eval_rows)
    paths["sample"].write_text(json.dumps(tasks[:25], ensure_ascii=False, indent=2), encoding="utf-8")
    paths["report"].write_text(json.dumps(report | {"outputs": {k: str(v) for k, v in paths.items()}}, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths


def _is_english_to_cree(row: dict[str, Any]) -> bool:
    metadata = row.get("metadata") or {}
    return str(row.get("direction") or metadata.get("direction") or "").strip() == "english_to_cree"


def _anchor_from_qa_row(row: dict[str, Any]) -> dict[str, Any]:
    metadata = dict(row.get("metadata") or {})
    answer = str(row.get("answer") or "").strip()
    if not answer:
        raise ValueError(f"{row.get('id', '<missing id>')}: answer is required")
    return {
        "id": str(row.get("id") or metadata.get("entry_id") or ""),
        "entry_id": str(metadata.get("entry_id") or row.get("id") or ""),
        "english": _source_term(row),
        "cree": answer,
        "page": metadata.get("page"),
        "difficulty": str(row.get("difficulty") or metadata.get("difficulty") or "medium"),
    }


def _source_term(row: dict[str, Any]) -> str:
    metadata = row.get("metadata") or {}
    for key in ("source_term", "english_headword"):
        value = str(metadata.get(key) or "").strip()
        if value:
            return value
    question = str(row.get("question") or row.get("prompt") or "")
    quoted = re.search(r"'([^']+)'|\"([^\"]+)\"", question)
    if quoted:
        return next(group for group in quoted.groups() if group)
    labelled = re.search(r"English\s*:\s*([^\n]+)", question, flags=re.IGNORECASE)
    if labelled:
        return labelled.group(1).strip()
    raise ValueError(f"{row.get('id', '<missing id>')}: could not infer English source term")


def _load_rules(rules_path: Path | None) -> list[dict[str, Any]]:
    if rules_path is None or not rules_path.exists():
        return []
    payload = json.loads(rules_path.read_text(encoding="utf-8"))
    rules = payload.get("rules") if isinstance(payload, dict) else payload
    return [rule for rule in rules or [] if isinstance(rule, dict) and rule.get("rule_id")]


def _tasks_for_anchor_pair(
    index: int,
    first: dict[str, Any],
    second: dict[str, Any],
    rule: dict[str, Any],
) -> list[dict[str, Any]]:
    target = f"{first['cree']} {second['cree']}".strip()
    required_lexical_items = [str(first["cree"]), str(second["cree"])]
    source_glosses = [str(first["english"]), str(second["english"])]
    base_id = f"cree_fluency_{index + 1:06d}_{first['entry_id']}_{second['entry_id']}"
    rule_id = str(rule.get("rule_id") or "source_bounded_composition")
    rule_pattern = str(rule.get("verification_pattern") or rule.get("dakota_pattern") or target)
    difficulty = _combined_difficulty(str(first["difficulty"]), str(second["difficulty"]))

    compose_prompt = (
        "Using only the Cree dictionary forms below, write a short Cree phrase or utterance. "
        "Do not answer as a lookup list and do not add unsupported Cree words.\n"
        f"English intent: {first['english']} + {second['english']}\n"
        f"Required Cree forms: {first['cree']} ; {second['cree']}\n"
        f"Grammar constraint ({rule_id}): {rule_pattern}\n"
        "Answer with the Cree utterance only.\n"
    )
    repair_prompt = (
        "Repair this source-bounded synthetic Cree utterance so it preserves the intended dictionary word choices.\n"
        f"Intended English context: {first['english']} + {second['english']}\n"
        f"Required Cree forms: {first['cree']} ; {second['cree']}\n"
        f"Draft to repair: {second['cree']} / {first['cree']}\n"
        "Answer with one corrected Cree utterance only.\n"
    )

    return [
        _task_row(
            task_id=f"{base_id}_compose",
            prompt=compose_prompt,
            answer=target,
            fluency_task="compose_phrase",
            difficulty=difficulty,
            required_lexical_items=required_lexical_items,
            source_glosses=source_glosses,
            rule_id=rule_id,
            rule_pattern=rule_pattern,
            source_entries=[first["entry_id"], second["entry_id"]],
            pages=[first.get("page"), second.get("page")],
        ),
        _task_row(
            task_id=f"{base_id}_repair",
            prompt=repair_prompt,
            answer=target,
            fluency_task="repair_phrase",
            difficulty=difficulty,
            required_lexical_items=required_lexical_items,
            source_glosses=source_glosses,
            rule_id=rule_id,
            rule_pattern=target,
            source_entries=[first["entry_id"], second["entry_id"]],
            pages=[first.get("page"), second.get("page")],
        ),
    ]


def _task_row(
    *,
    task_id: str,
    prompt: str,
    answer: str,
    fluency_task: str,
    difficulty: str,
    required_lexical_items: list[str],
    source_glosses: list[str],
    rule_id: str,
    rule_pattern: str,
    source_entries: list[Any],
    pages: list[Any],
) -> dict[str, Any]:
    info = {
        "task_type": FLUENCY_TASK_TYPE,
        "fluency_task": fluency_task,
        "difficulty": difficulty,
        "required_lexical_items": required_lexical_items,
        "source_glosses": source_glosses,
        "required_rules": [rule_id],
        "required_patterns": [rule_pattern, answer],
        "verification_pattern": answer,
        "forbidden_terms": DEFAULT_FORBIDDEN_TERMS,
        "min_response_tokens": max(2, len(answer.split())),
        "max_response_tokens": 18,
        "hints": [answer],
    }
    return {
        "id": task_id,
        "task_id": task_id,
        "prompt": prompt,
        "question": prompt,
        "answer": answer,
        "task_type": FLUENCY_TASK_TYPE,
        "difficulty": difficulty,
        "info": info,
        "metadata": {
            "source": "cree_dictionary_grounded_fluency_v1",
            "source_entries": source_entries,
            "source_pages": [page for page in pages if page is not None],
            "grammar_rule_id": rule_id,
            "grammar_only": False,
        },
    }


def _combined_difficulty(first: str, second: str) -> str:
    order = {"easy": 0, "basic": 0, "medium": 1, "intermediate": 1, "hard": 2, "advanced": 2}
    max_level = max(order.get(first.lower(), 1), order.get(second.lower(), 1))
    return {0: "easy", 1: "medium", 2: "hard"}[max_level]


def _build_report(
    anchors: list[dict[str, Any]],
    tasks: list[dict[str, Any]],
    rules: list[dict[str, Any]],
) -> dict[str, Any]:
    task_counts: dict[str, int] = {}
    for task in tasks:
        fluency_task = str(task["info"]["fluency_task"])
        task_counts[fluency_task] = task_counts.get(fluency_task, 0) + 1
    return {
        "source": "cree_dictionary_grounded_fluency_v1",
        "source_anchor_count": len(anchors),
        "grammar_rule_count": len(rules),
        "task_count": len(tasks),
        "task_type_counts": {FLUENCY_TASK_TYPE: len(tasks)},
        "fluency_task_counts": task_counts,
        "banned_task_types": ["word_translation", "reverse_translation"],
        "banned_task_count": 0,
        "grammar_only": False,
        "bounded_fluency": "dictionary_grounded",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qa-input", type=Path, default=DEFAULT_QA_INPUT, help="Dictionary-grounded Q&A JSONL input.")
    parser.add_argument("--rules-path", type=Path, default=DEFAULT_RULES, help="Grammar rules JSON file.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Output directory for fluency tasks.")
    parser.add_argument("--eval-fraction", type=float, default=0.10, help="Held-out eval fraction.")
    parser.add_argument("--seed", type=int, default=1865, help="Train/eval split seed.")
    parser.add_argument("--max-source-rows", type=int, default=None, help="Optional cap on English-to-Cree anchors.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    tasks, report = build_cree_fluency_tasks(
        read_jsonl(args.qa_input),
        rules_path=args.rules_path,
        max_source_rows=args.max_source_rows,
    )
    paths = write_task_files(tasks, report, args.output_dir, eval_fraction=args.eval_fraction, seed=args.seed)
    print(json.dumps(report | {"outputs": {k: str(v) for k, v in paths.items()}}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
