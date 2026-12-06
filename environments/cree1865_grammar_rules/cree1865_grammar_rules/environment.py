"""Prime/verifiers environment for Watkins 1865 Cree grammar-rule tasks."""

from __future__ import annotations

import json
import logging
import random
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any, Sequence
from urllib.request import urlopen

import verifiers as vf
from datasets import Dataset

logger = logging.getLogger(__name__)

PACKAGE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_ROOT.parents[2]
DEFAULT_DATASET = REPO_ROOT / "dakota_rl_training" / "datasets" / "cree_grammar_tasks_train.jsonl"
BANNED_TASK_TYPES = frozenset({"word_translation", "reverse_translation"})

DEFAULT_SYSTEM_PROMPT = (
    "You are a careful Cree grammar assistant working from Watkins' 1865 Cree grammar and dictionary evidence. "
    "Answer the grammar task directly. Preserve Cree orthography exactly, and focus on the stated rule, "
    "pattern, affix, phonology, orthography, syntax, or semantics. Do not answer as a dictionary lookup."
)


def _normalize(text: Any) -> str:
    value = unicodedata.normalize("NFC", "" if text is None else str(text))
    value = value.replace("`", "'").replace("’", "'")
    return re.sub(r"\s+", " ", value.lower()).strip()


def _compact(text: Any) -> str:
    return "".join(char for char in _normalize(text) if char.isalnum() or char in {"'", "-"})


def _char_f1(prediction: str, target: str) -> float:
    pred_chars = Counter(_compact(prediction))
    target_chars = Counter(_compact(target))
    if not target_chars:
        return 0.0
    overlap = sum(min(pred_chars[char], target_chars[char]) for char in target_chars)
    precision = overlap / max(sum(pred_chars.values()), 1)
    recall = overlap / max(sum(target_chars.values()), 1)
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def _extract_response(completion: Any) -> str:
    if isinstance(completion, str):
        return completion
    if isinstance(completion, Sequence):
        for message in reversed(completion):
            if isinstance(message, dict) and message.get("role") == "assistant":
                return str(message.get("content") or "")
        if completion and isinstance(completion[-1], dict):
            return str(completion[-1].get("content") or "")
    return str(completion or "")


def _read_jsonl(path_or_url: str | Path) -> list[dict[str, Any]]:
    if isinstance(path_or_url, str) and path_or_url.startswith(("http://", "https://")):
        with urlopen(path_or_url, timeout=60) as response:
            lines = response.read().decode("utf-8").splitlines()
    else:
        lines = Path(path_or_url).expanduser().read_text(encoding="utf-8").splitlines()

    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            logger.warning("Skipping malformed JSONL line %d: %s", line_no, exc)
    return rows


def _prepare_records(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    banned_seen: Counter[str] = Counter()
    for idx, row in enumerate(rows):
        info = dict(row.get("info") or {})
        metadata = dict(row.get("metadata") or {})
        task_type = str(row.get("task_type") or info.get("task_type") or "grammar_analysis")
        if task_type in BANNED_TASK_TYPES:
            banned_seen[task_type] += 1
            continue
        question = str(row.get("question") or row.get("prompt") or "").strip()
        answer = str(row.get("answer") or "").strip()
        if not question or not answer:
            continue
        difficulty = str(row.get("difficulty") or info.get("difficulty") or "medium")
        prepared_info = {
            **info,
            "task_type": task_type,
            "difficulty": difficulty,
            "rule_id": metadata.get("rule_id") or info.get("rule_id"),
            "rule_type": metadata.get("rule_type") or info.get("rule_type"),
            "verification_pattern": info.get("verification_pattern") or info.get("pattern") or answer,
            "required_affixes": info.get("required_affixes") or [],
            "special_chars": info.get("special_chars") or [],
            "hints": info.get("hints") or [],
            "metadata": metadata,
        }
        records.append(
            {
                "id": row.get("id") or row.get("task_id") or f"cree_grammar_{idx:05d}",
                "question": question,
                "answer": answer,
                "task": task_type,
                "info": prepared_info,
            }
        )
    if banned_seen:
        raise ValueError(f"Cree grammar environment refuses lookup task types: {dict(banned_seen)}")
    if not records:
        raise ValueError("No usable Cree grammar-rule records found")
    return records


def _normalize_filter(values: str | Sequence[str] | None) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, str):
        return {values.strip().lower()} if values.strip() else set()
    return {str(value).strip().lower() for value in values if str(value).strip()}


def _filter_records(records: Sequence[dict[str, Any]], task_filter: str | Sequence[str] | None = None) -> list[dict[str, Any]]:
    allowed_tasks = _normalize_filter(task_filter)
    if not allowed_tasks:
        return list(records)
    return [record for record in records if str(record.get("task") or "").lower() in allowed_tasks]


class CreeGrammarRubric(vf.Rubric):
    """Continuous reward for Cree grammar-rule tasks."""

    def __init__(self) -> None:
        super().__init__(
            funcs=[
                self.exact_reward,
                self.char_overlap_reward,
                self.pattern_reward,
                self.affix_reward,
                self.length_reward,
            ],
            weights=[0.35, 0.20, 0.25, 0.15, 0.05],
        )

    async def exact_reward(self, completion: Any, answer: str, **_: Any) -> float:
        return float(_normalize(_extract_response(completion)) == _normalize(answer))

    async def char_overlap_reward(self, completion: Any, answer: str, **_: Any) -> float:
        return float(_char_f1(_extract_response(completion), answer))

    async def pattern_reward(self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any) -> float:
        response = _normalize(_extract_response(completion))
        info = info or {}
        candidates = [answer, info.get("verification_pattern"), info.get("pattern"), *(info.get("hints") or [])]
        for candidate in candidates:
            text = str(candidate or "").strip()
            if not text:
                continue
            if _normalize(text) in response:
                return 1.0
            if "|" in text and any(_normalize(part) in response for part in text.split("|") if _normalize(part)):
                return 1.0
        return 0.0

    async def affix_reward(self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any) -> float:
        required_affixes = (info or {}).get("required_affixes") or []
        if not required_affixes:
            return 0.0
        response = _normalize(_extract_response(completion))
        correct = 0
        for affix in required_affixes:
            marker = str(affix).strip()
            clean = marker.strip("-")
            if not clean:
                continue
            if marker.startswith("-") and not marker.endswith("-"):
                if re.search(rf"\w+{re.escape(clean)}\b", response):
                    correct += 1
            elif marker.endswith("-") and not marker.startswith("-"):
                if re.search(rf"\b{re.escape(clean)}\w+", response):
                    correct += 1
            elif clean.lower() in response:
                correct += 1
        return correct / len(required_affixes)

    async def length_reward(self, completion: Any, answer: str, **_: Any) -> float:
        return float(bool(_extract_response(completion).strip()))


def build_dataset(
    dataset_path: str | Path | None = None,
    max_examples: int = -1,
    seed: int = 42,
    shuffle: bool = True,
    task_filter: str | Sequence[str] | None = None,
) -> Dataset:
    source = dataset_path or DEFAULT_DATASET
    if not isinstance(source, str) or not source.startswith(("http://", "https://")):
        source = Path(source).expanduser()
        if not source.exists():
            raise FileNotFoundError(f"Cree grammar dataset not found: {source}")
    records = _filter_records(_prepare_records(_read_jsonl(source)), task_filter=task_filter)
    if not records:
        raise ValueError("No usable Cree grammar-rule records found after filtering")
    if shuffle:
        random.Random(seed).shuffle(records)
    if max_examples and max_examples > 0:
        records = records[:max_examples]
    return Dataset.from_list(records)


def _split_dataset(dataset: Dataset, eval_fraction: float, eval_examples: int, seed: int) -> tuple[Dataset, Dataset | None]:
    if eval_fraction <= 0 or len(dataset) < 2:
        return dataset, None
    split = dataset.train_test_split(test_size=eval_fraction, seed=seed)
    eval_dataset = split["test"]
    if eval_examples and eval_examples > 0:
        eval_dataset = eval_dataset.select(range(min(eval_examples, len(eval_dataset))))
    return split["train"], eval_dataset


def load_environment(
    dataset_path: str | Path | None = None,
    eval_path: str | Path | None = None,
    max_examples: int = -1,
    eval_examples: int = 128,
    eval_fraction: float = 0.10,
    system_prompt: str | None = None,
    sampling_args: dict[str, Any] | None = None,
    seed: int = 42,
    shuffle: bool = True,
    task_filter: str | Sequence[str] | None = None,
    **_: Any,
) -> vf.Environment:
    dataset = build_dataset(
        dataset_path=dataset_path,
        max_examples=max_examples,
        seed=seed,
        shuffle=shuffle,
        task_filter=task_filter,
    )
    if eval_path:
        eval_dataset = build_dataset(
            dataset_path=eval_path,
            max_examples=eval_examples,
            seed=seed,
            shuffle=False,
            task_filter=task_filter,
        )
    else:
        dataset, eval_dataset = _split_dataset(dataset, eval_fraction, eval_examples, seed)

    rubric = CreeGrammarRubric()
    env = vf.SingleTurnEnv(
        dataset=dataset,
        eval_dataset=eval_dataset,
        system_prompt=system_prompt or DEFAULT_SYSTEM_PROMPT,
        rubric=rubric,
        sampling_args=sampling_args,
        message_type="chat",
    )
    env.rubric = rubric
    env.system_prompt = system_prompt or DEFAULT_SYSTEM_PROMPT
    return env
