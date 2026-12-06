#!/usr/bin/env python3
"""Create Cree grammar-only RL tasks from organized rule JSON."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

BANNED_TASK_TYPES = frozenset({"word_translation", "reverse_translation"})
DEFAULT_RULES_DIR = Path("data/cree_live_local_run/rl_training_rules")
DEFAULT_OUTPUT_DIR = Path("dakota_rl_training/datasets")


def extract_special_chars(text: str) -> list[str]:
    """Return non-ASCII orthographic marks plus apostrophe/hyphen characters."""

    return sorted({char for char in text if ord(char) > 127 or char in {"'", "-", "`"}})


def _normalize_affix(raw: str, *, suffix_hint: bool = False, prefix_hint: bool = False) -> str:
    affix = raw.strip().strip(".,;:()[]{}")
    if not affix or affix.startswith("{") or affix.endswith("}"):
        return ""
    if "->" in affix or "=" in affix:
        return ""
    if affix.startswith("-") or affix.endswith("-"):
        return affix
    if prefix_hint:
        return f"{affix}-"
    if suffix_hint:
        return f"-{affix}"
    return affix


def extract_required_affixes(rule: dict[str, Any]) -> list[str]:
    """Extract required affixes or linking elements from a Cree grammar rule."""

    text_parts = [
        str(rule.get("rule_name") or ""),
        str(rule.get("rule_description") or ""),
        str(rule.get("dakota_pattern") or ""),
        str(rule.get("constraints") or ""),
        str(rule.get("verification_pattern") or ""),
    ]
    text = "\n".join(text_parts)
    affixes: list[str] = []

    for match in re.finditer(r"\bsuffix\s+(-?[A-Za-z][A-Za-z'\-`]*[A-Za-z])", text, flags=re.IGNORECASE):
        affix = _normalize_affix(match.group(1), suffix_hint=True)
        if affix:
            affixes.append(affix)

    for match in re.finditer(r"\bprefix\s+(-?[A-Za-z][A-Za-z'\-`]*[A-Za-z])", text, flags=re.IGNORECASE):
        affix = _normalize_affix(match.group(1), prefix_hint=True)
        if affix:
            affixes.append(affix)

    pattern = str(rule.get("dakota_pattern") or "")
    for match in re.finditer(r"\+\s*([A-Za-z][A-Za-z'\-`]*[A-Za-z])\b", pattern):
        affix = _normalize_affix(match.group(1), suffix_hint=True)
        if affix:
            affixes.append(affix)

    for match in re.finditer(r"(^|[\s(])(-[A-Za-z][A-Za-z'\-`]*[A-Za-z]|[A-Za-z][A-Za-z'\-`]*-)(?=$|[\s),.;:])", text):
        affix = _normalize_affix(match.group(2))
        if affix:
            affixes.append(affix)

    seen: set[str] = set()
    ordered: list[str] = []
    for affix in affixes:
        key = affix.lower()
        if key not in seen:
            ordered.append(affix)
            seen.add(key)
    return ordered


def _load_rules(rules_dir: Path) -> list[dict[str, Any]]:
    rules_path = rules_dir / "all_rl_rules.json"
    if rules_path.exists():
        data = json.loads(rules_path.read_text(encoding="utf-8"))
        return list(data.get("rules") or [])

    rules: list[dict[str, Any]] = []
    for path in sorted(rules_dir.glob("rules_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rules.extend(data.get("rules") or [])
    return rules


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug[:64] or "rule"


def _assign_rule_ids(rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: Counter[str] = Counter()
    assigned: list[dict[str, Any]] = []
    for idx, rule in enumerate(rules, 1):
        normalized = dict(rule)
        base = str(normalized.get("rule_id") or "").strip()
        if not base or base.lower() == "none":
            base = f"{normalized.get('rule_type') or 'rule'}_{_slug(str(normalized.get('rule_name') or 'unnamed'))}"
        if not base:
            base = f"cree_rule_{idx:04d}"
        seen[base] += 1
        normalized["rule_id"] = base if seen[base] == 1 else f"{base}_{seen[base]}"
        assigned.append(normalized)
    return assigned


def _examples(rule: dict[str, Any]) -> list[dict[str, Any]]:
    examples = rule.get("positive_examples")
    if isinstance(examples, list):
        return [example for example in examples if isinstance(example, dict)]
    return []


def _answer_text(rule: dict[str, Any], example: dict[str, Any] | None = None) -> str:
    if example:
        cree = str(example.get("dakota") or "").strip()
        english = str(example.get("english") or "").strip()
        notes = str(example.get("notes") or "").strip()
        if cree and english and notes:
            return f"{cree} = {english}. {notes}"
        if cree and english:
            return f"{cree} = {english}"
        if cree:
            return cree
    return str(rule.get("english_explanation") or rule.get("verification_pattern") or rule.get("dakota_pattern") or "").strip()


def _base_info(rule: dict[str, Any], task_type: str, answer: str, required_affixes: list[str] | None = None) -> dict[str, Any]:
    source_text = " ".join(
        str(part or "")
        for part in (
            answer,
            rule.get("dakota_pattern"),
            rule.get("verification_pattern"),
            rule.get("rule_description"),
        )
    )
    return {
        "task_type": task_type,
        "rule_id": rule["rule_id"],
        "rule_type": str(rule.get("rule_type") or "grammar"),
        "rule_name": str(rule.get("rule_name") or ""),
        "pattern": str(rule.get("dakota_pattern") or ""),
        "verification_pattern": rule.get("verification_pattern") or rule.get("dakota_pattern") or answer,
        "required_affixes": required_affixes or [],
        "special_chars": extract_special_chars(source_text),
        "difficulty": str(rule.get("difficulty") or "medium"),
        "source_pages": rule.get("source_pages") or [],
        "confidence": float(rule.get("confidence") or 0.0),
        "hints": [
            value
            for value in [
                rule.get("dakota_pattern"),
                rule.get("verification_pattern"),
                rule.get("english_explanation"),
            ]
            if value
        ],
    }


def _task(rule: dict[str, Any], task_type: str, prompt: str, answer: str, index: int, required_affixes: list[str] | None = None) -> dict[str, Any]:
    if task_type in BANNED_TASK_TYPES:
        raise ValueError(f"Banned Cree grammar task type generated: {task_type}")
    task_id = f"{rule['rule_id']}_{task_type}_{index:03d}"
    info = _base_info(rule, task_type, answer, required_affixes)
    return {
        "id": task_id,
        "task_id": task_id,
        "prompt": prompt.strip(),
        "question": prompt.strip(),
        "answer": answer.strip(),
        "task_type": task_type,
        "difficulty": info["difficulty"],
        "info": info,
        "metadata": {
            "source": "cree_grammar_rules",
            "rule_id": rule["rule_id"],
            "rule_type": info["rule_type"],
            "source_pages": info["source_pages"],
        },
    }


def _strip_affix(form: str, affixes: list[str]) -> str:
    base = form.strip()
    for affix in affixes:
        clean = affix.strip("-")
        if not clean:
            continue
        if affix.startswith("-") and base.lower().endswith(clean.lower()):
            return base[: -len(clean)]
        if affix.endswith("-") and base.lower().startswith(clean.lower()):
            return base[len(clean) :]
    return base


def _pattern_task(rule: dict[str, Any], index: int) -> dict[str, Any] | None:
    pattern = str(rule.get("dakota_pattern") or "").strip()
    if not pattern:
        return None
    prompt = (
        "Identify the Cree grammatical pattern in this rule.\n\n"
        f"Rule: {rule.get('rule_description') or rule.get('rule_name')}\n"
        f"Examples: {', '.join(str(ex.get('dakota')) for ex in _examples(rule)[:2] if ex.get('dakota'))}"
    )
    return _task(rule, "identify_pattern", prompt, pattern, index)


def _morphology_tasks(rule: dict[str, Any], index_start: int) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    affixes = extract_required_affixes(rule)
    for offset, example in enumerate(_examples(rule), index_start):
        cree = str(example.get("dakota") or "").strip()
        if not cree:
            continue
        answer = _answer_text(rule, example)
        prompt = (
            "Apply or analyze this Cree morphology rule.\n\n"
            f"Rule: {rule.get('rule_description')}\n"
            f"Pattern: {rule.get('dakota_pattern')}\n"
            f"Cree form: {cree}\n\n"
            "Explain the grammatical operation and give the rule-supported result."
        )
        tasks.append(_task(rule, "morphology", prompt, answer, offset, affixes))

        if affixes:
            base = _strip_affix(cree, affixes)
            if base and base != cree:
                affix_prompt = (
                    "Insert the Cree affix required by this grammar rule.\n\n"
                    f"Base form: {base}\n"
                    f"Affix(es): {', '.join(affixes)}\n"
                    f"Rule: {rule.get('rule_description')}\n\n"
                    "Write the complete Cree form."
                )
                tasks.append(_task(rule, "affix_insertion", affix_prompt, cree, offset, affixes))
    return tasks


def _typed_example_tasks(rule: dict[str, Any], index_start: int) -> list[dict[str, Any]]:
    rule_type = str(rule.get("rule_type") or "grammar").lower()
    if rule_type == "morphology":
        return _morphology_tasks(rule, index_start)

    task_type = {
        "phonology": "phonology",
        "orthography": "orthography",
        "syntax": "syntax",
        "semantics": "semantics",
        "translation": "sentence_translation",
    }.get(rule_type, "grammar_analysis")

    examples = _examples(rule)
    if not examples:
        answer = _answer_text(rule)
        prompt = (
            f"Analyze this Cree {rule_type} rule.\n\n"
            f"Rule: {rule.get('rule_description')}\n"
            f"Pattern: {rule.get('dakota_pattern')}\n"
            f"Verification: {rule.get('verification_pattern')}\n\n"
            "State the rule-supported analysis."
        )
        return [_task(rule, task_type, prompt, answer, index_start)]

    tasks: list[dict[str, Any]] = []
    for offset, example in enumerate(examples, index_start):
        cree = str(example.get("dakota") or "").strip()
        answer = _answer_text(rule, example)
        prompt = (
            f"Analyze this Cree {rule_type} example under the grammar rule.\n\n"
            f"Rule: {rule.get('rule_description')}\n"
            f"Pattern: {rule.get('dakota_pattern')}\n"
            f"Cree example: {cree}\n\n"
            "Give the rule-supported analysis or gloss."
        )
        tasks.append(_task(rule, task_type, prompt, answer, offset))
    return tasks


def _evidence_task(rule: dict[str, Any], index: int) -> dict[str, Any] | None:
    positives = [ex for ex in _examples(rule) if str(ex.get("dakota") or "").strip()]
    negatives = [
        ex
        for ex in rule.get("negative_examples") or []
        if isinstance(ex, dict)
        and str(ex.get("dakota") or "").strip()
        and "TO BE GENERATED" not in str(ex.get("dakota"))
    ]
    if not positives or not negatives:
        return None
    positive = positives[0]
    negative = negatives[0]
    prompt = (
        "Decide which Cree form follows the grammar rule and explain the contrast.\n\n"
        f"Rule: {rule.get('rule_description')}\n"
        f"Pattern: {rule.get('dakota_pattern')}\n"
        f"Candidate A: {positive.get('dakota')}\n"
        f"Candidate B: {negative.get('dakota')}\n\n"
        "Name the rule-following form and the reason."
    )
    answer = f"{positive.get('dakota')} follows the rule: {rule.get('dakota_pattern')}."
    return _task(rule, "rule_discrimination", prompt, answer, index, extract_required_affixes(rule))


def convert_rule_to_tasks(rule: dict[str, Any]) -> list[dict[str, Any]]:
    tasks: list[dict[str, Any]] = []
    pattern = _pattern_task(rule, 1)
    if pattern:
        tasks.append(pattern)
    tasks.extend(_typed_example_tasks(rule, 10))
    evidence = _evidence_task(rule, 90)
    if evidence:
        tasks.append(evidence)
    return tasks


def build_cree_grammar_tasks(rules_dir: str | Path = DEFAULT_RULES_DIR) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    rules_path = Path(rules_dir)
    rules = _assign_rule_ids(_load_rules(rules_path))
    tasks: list[dict[str, Any]] = []
    for rule in rules:
        tasks.extend(convert_rule_to_tasks(rule))

    task_type_counts = Counter(task["info"]["task_type"] for task in tasks)
    banned_count = sum(count for task_type, count in task_type_counts.items() if task_type in BANNED_TASK_TYPES)
    report = {
        "source": "cree_grammar_rules",
        "rules_dir": str(rules_path),
        "source_rule_count": len(rules),
        "task_count": len(tasks),
        "task_type_counts": dict(sorted(task_type_counts.items())),
        "banned_task_types": sorted(BANNED_TASK_TYPES),
        "banned_task_count": banned_count,
        "rules_with_affixes": sum(1 for rule in rules if extract_required_affixes(rule)),
        "grammar_only": banned_count == 0,
    }
    if banned_count:
        raise ValueError(f"Cree grammar generator produced banned task types: {report}")
    return tasks, report


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def write_task_files(
    tasks: list[dict[str, Any]],
    report: dict[str, Any],
    output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    *,
    eval_fraction: float = 0.1,
) -> dict[str, Path]:
    if not tasks:
        raise ValueError("No Cree grammar tasks were generated.")
    banned = [task for task in tasks if task["info"]["task_type"] in BANNED_TASK_TYPES]
    if banned:
        raise ValueError(f"Refusing to write banned Cree grammar task types: {len(banned)} rows")

    target_dir = Path(output_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    eval_count = 0
    if eval_fraction > 0 and len(tasks) > 1:
        eval_count = max(1, round(len(tasks) * eval_fraction))
        eval_count = min(eval_count, len(tasks) - 1)
    train_rows = tasks[:-eval_count] if eval_count else list(tasks)
    eval_rows = tasks[-eval_count:] if eval_count else []

    paths = {
        "all": target_dir / "cree_grammar_tasks_complete.jsonl",
        "train": target_dir / "cree_grammar_tasks_train.jsonl",
        "eval": target_dir / "cree_grammar_tasks_eval.jsonl",
        "sample": target_dir / "cree_grammar_tasks_sample.json",
        "report": target_dir / "cree_grammar_tasks_report.json",
    }
    _write_jsonl(paths["all"], tasks)
    _write_jsonl(paths["train"], train_rows)
    _write_jsonl(paths["eval"], eval_rows)
    paths["sample"].write_text(json.dumps(tasks[:20], ensure_ascii=False, indent=2), encoding="utf-8")
    report_payload = {
        **report,
        "train_task_count": len(train_rows),
        "eval_task_count": len(eval_rows),
        "outputs": {name: str(path) for name, path in paths.items()},
    }
    paths["report"].write_text(json.dumps(report_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build Cree grammar-only RL task JSONL files.")
    parser.add_argument("--rules-dir", default=str(DEFAULT_RULES_DIR), help="Directory containing all_rl_rules.json.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Output directory for JSONL task files.")
    parser.add_argument("--eval-fraction", type=float, default=0.1, help="Held-out eval fraction.")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    tasks, report = build_cree_grammar_tasks(args.rules_dir)
    paths = write_task_files(tasks, report, args.output_dir, eval_fraction=args.eval_fraction)
    print(json.dumps({**report, "outputs": {key: str(value) for key, value in paths.items()}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
