"""Prime/verifiers environment for Watkins 1865 Cree dictionary QA tasks."""

from __future__ import annotations

import json
import logging
import math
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
DEFAULT_DATASET = REPO_ROOT / "data" / "cree_goal_run_20260624_full_dictionary" / "training_datasets" / "rl_tasks_all.jsonl"
PACKAGED_SMOKE_DATASET = PACKAGE_ROOT / "data" / "prime_smoke_tasks.jsonl"

DEFAULT_SYSTEM_PROMPT = (
    "You are a careful Cree language assistant working from Watkins' 1865 Cree dictionary. "
    "Answer the user's question directly and concisely. Preserve Cree orthography exactly, "
    "including macrons, acutes, circumflexes, hyphens, and apostrophes. Do not invent unsupported forms."
)

CREE_ORTHOGRAPHY_CHARS = set(
    "āēīōūâêîôûáéíóúĀĒĪŌŪÂÊÎÔÛÁÉÍÓÚ-'’"
)
# Diacritic letters only — hyphens/apostrophes are legitimate in English glosses,
# so spurious-mark detection must not count them.
CREE_DIACRITIC_CHARS = CREE_ORTHOGRAPHY_CHARS - set("-'’")
WORD_CHARS = set("-'’")


def _normalize(text: Any) -> str:
    value = "" if text is None else str(text)
    value = unicodedata.normalize("NFC", value)
    value = value.replace("`", " ").replace("*", " ")
    value = value.replace("“", '"').replace("”", '"').replace("’", "'")
    return re.sub(r"\s+", " ", value.lower()).strip()


def _compact(text: Any) -> str:
    chars: list[str] = []
    for char in _normalize(text):
        if char.isalnum() or char in WORD_CHARS:
            chars.append(char)
    return "".join(chars)


def _char_f1(prediction: str, target: str) -> float:
    pred_chars = Counter(_compact(prediction))
    target_chars = Counter(_compact(target))
    if not target_chars:
        return 0.0
    overlap = sum(min(pred_chars[ch], target_chars[ch]) for ch in target_chars)
    precision = overlap / max(sum(pred_chars.values()), 1)
    recall = overlap / max(sum(target_chars.values()), 1)
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def _orthography_marks(text: Any) -> list[str]:
    normalized = unicodedata.normalize("NFC", "" if text is None else str(text))
    return [char for char in normalized if char in CREE_ORTHOGRAPHY_CHARS]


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
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            logger.warning("Skipping malformed JSONL line %d: %s", line_no, exc)
            continue
        if (row.get("question") or row.get("prompt")) and row.get("answer"):
            rows.append(row)
    return rows


def _is_url(source: str | Path) -> bool:
    return isinstance(source, str) and source.startswith(("http://", "https://"))


def _is_hub_id(source: str | Path) -> bool:
    return isinstance(source, str) and source.startswith("hf://")


def _parse_hub_spec(source: str) -> tuple[str, str | None]:
    """Parse ``hf://org/name[:config]`` into (dataset_id, config_name)."""
    ident = source.removeprefix("hf://").removeprefix("datasets/").strip("/")
    config: str | None = None
    if ":" in ident:
        ident, config = ident.split(":", 1)
    if not ident or "/" not in ident:
        raise ValueError(f"Invalid Hugging Face dataset spec: {source}")
    return ident, config or None


def _read_hub_rows(source: str, split: str) -> list[dict[str, Any]]:
    from datasets import load_dataset

    dataset_id, config = _parse_hub_spec(source)
    dataset = load_dataset(dataset_id, config, split=split)
    rows: list[dict[str, Any]] = []
    for row in dataset:
        record = dict(row)
        for key in ("info", "metadata"):
            value = record.get(key)
            if isinstance(value, str) and value.strip().startswith("{"):
                try:
                    record[key] = json.loads(value)
                except json.JSONDecodeError:
                    record[key] = {}
        if (record.get("question") or record.get("prompt")) and record.get("answer"):
            rows.append(record)
    return rows


def _resolve_dataset_source(dataset_path: str | Path | None) -> str | Path:
    if dataset_path is not None:
        source = dataset_path
        if not _is_url(source) and not _is_hub_id(source) and not Path(source).expanduser().exists():
            raise FileNotFoundError(f"Cree dataset not found: {source}")
        return source

    if DEFAULT_DATASET.exists():
        return DEFAULT_DATASET
    if PACKAGED_SMOKE_DATASET.exists():
        logger.warning(
            "Cree repo dataset not found at %s; using packaged smoke dataset",
            DEFAULT_DATASET,
        )
        return PACKAGED_SMOKE_DATASET
    raise FileNotFoundError(f"Cree dataset not found: {DEFAULT_DATASET}")


def _prepare_records(raw_rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for idx, row in enumerate(raw_rows):
        info = dict(row.get("info") or {})
        metadata = dict(row.get("metadata") or {})
        question = str(row.get("question") or row.get("prompt") or "").strip()
        answer = str(row.get("answer") or "").strip()
        if not question or not answer:
            continue
        task_type = str(row.get("task_type") or info.get("task_type") or "dictionary_lookup")
        difficulty = str(row.get("difficulty") or info.get("difficulty") or "medium")
        direction = metadata.get("direction") or info.get("direction")
        entry_id = metadata.get("entry_id") or info.get("rule_id")
        page = metadata.get("page") or info.get("page")
        raw_answers = list(row.get("answers") or info.get("answers") or [])
        answers: list[str] = []
        seen_answers: set[str] = set()
        for candidate in [answer, *raw_answers]:
            value = str(candidate or "").strip()
            key = _normalize(value)
            if value and key and key not in seen_answers:
                seen_answers.add(key)
                answers.append(value)
        prepared_info: dict[str, Any] = {
            **info,
            "task_type": task_type,
            "difficulty": difficulty,
            "direction": direction,
            "entry_id": entry_id,
            "page": page,
            "answers": answers,
            "verification_pattern": info.get("verification_pattern"),
            "hints": info.get("hints") or [],
            "special_chars": info.get("special_chars") or [],
            "orthography_chars": info.get("orthography_chars") or [],
            "metadata": metadata,
        }
        records.append(
            {
                "id": row.get("id") or row.get("task_id") or f"cree1865_{idx:05d}",
                "question": question,
                "answer": answer,
                "task": task_type,
                "info": prepared_info,
            }
        )
    return records


def _augment_multi_reference(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Expand ``info["answers"]`` with cross-entry attested translations.

    Legacy task files carry one answer per row, but forward/backward tasks for
    the same ``entry_id`` jointly attest an (english, cree) pair. Grouping those
    pairs across entries recovers every attested Cree form per English headword
    and every gloss per Cree form — deterministically, from the dataset alone.
    """
    english_by_entry: dict[str, str] = {}
    cree_by_entry: dict[str, str] = {}
    for record in records:
        info = record.get("info") or {}
        entry_id = str(info.get("entry_id") or "")
        direction = str(info.get("direction") or "").strip().lower()
        if not entry_id:
            continue
        if direction == "english_to_cree":
            cree_by_entry[entry_id] = str(record.get("answer") or "")
        elif direction == "cree_to_english":
            english_by_entry[entry_id] = str(record.get("answer") or "")

    cree_forms_by_english: dict[str, list[str]] = {}
    glosses_by_cree: dict[str, list[str]] = {}
    for entry_id, english in english_by_entry.items():
        cree = cree_by_entry.get(entry_id, "")
        if not english.strip() or not cree.strip():
            continue
        english_key, cree_key = _normalize(english), _normalize(cree)
        forms = cree_forms_by_english.setdefault(english_key, [])
        if all(_normalize(form) != cree_key for form in forms):
            forms.append(cree)
        glosses = glosses_by_cree.setdefault(cree_key, [])
        if all(_normalize(gloss) != english_key for gloss in glosses):
            glosses.append(english)

    for record in records:
        info = record.get("info") or {}
        entry_id = str(info.get("entry_id") or "")
        direction = str(info.get("direction") or "").strip().lower()
        if direction == "english_to_cree":
            english = english_by_entry.get(entry_id, "")
            extra = cree_forms_by_english.get(_normalize(english), []) if english else []
        elif direction == "cree_to_english":
            cree = cree_by_entry.get(entry_id, "")
            extra = glosses_by_cree.get(_normalize(cree), []) if cree else []
        else:
            continue
        if not extra:
            continue
        answers = list(info.get("answers") or [str(record.get("answer") or "")])
        seen = {_normalize(existing) for existing in answers}
        for candidate in extra:
            key = _normalize(candidate)
            if key and key not in seen:
                seen.add(key)
                answers.append(candidate)
        info["answers"] = [value for value in answers if str(value).strip()]
    return list(records)


def _normalize_filter(values: str | Sequence[str] | None) -> set[str]:
    if values is None:
        return set()
    if isinstance(values, str):
        return {values.strip().lower()} if values.strip() else set()
    return {str(value).strip().lower() for value in values if str(value).strip()}


def _filter_records(
    records: Sequence[dict[str, Any]],
    *,
    task_type_filter: str | Sequence[str] | None = None,
    direction_filter: str | Sequence[str] | None = None,
) -> list[dict[str, Any]]:
    task_types = _normalize_filter(task_type_filter)
    directions = _normalize_filter(direction_filter)
    filtered: list[dict[str, Any]] = []
    for record in records:
        info = record.get("info") or {}
        task_type = str(record.get("task") or info.get("task_type") or "").strip().lower()
        direction = str(info.get("direction") or "").strip().lower()
        if task_types and task_type not in task_types:
            continue
        if directions and direction not in directions:
            continue
        filtered.append(record)
    return filtered


def _references(answer: Any, info: dict[str, Any] | None) -> list[str]:
    """All attested references for a task: canonical answer first, then variants."""
    candidates: list[Any] = [answer]
    if info:
        candidates.extend(info.get("answers") or [])
    seen: set[str] = set()
    references: list[str] = []
    for candidate in candidates:
        value = str(candidate or "").strip()
        key = _normalize(value)
        if not value or not key or key in seen:
            continue
        seen.add(key)
        references.append(value)
    return references


def _best_reference(response: str, references: Sequence[str]) -> str:
    """Reference most similar to the response (char F1); canonical wins ties."""
    if not references:
        return ""
    best = references[0]
    best_score = -1.0
    for reference in references:
        score = _char_f1(response, reference)
        if score > best_score:
            best, best_score = reference, score
    return best


class CreeDictionaryRubric(vf.Rubric):
    """Correctness-gated, multi-reference reward for Watkins 1865 lookup tasks.

    A completion is correct when it matches ANY attested translation
    (``info["answers"]``: primary form, standalone variants, sibling entries),
    not just the single canonical answer. Correctness channels (exact +
    containment) carry 0.75 of the reward; similarity channels (char F1,
    orthography, length) are shaping only and cap at 0.25, so a wrong answer
    cannot score well by imitating surface features. Deterministic — no LLM
    judge. Channel names are stable for W&B ledger continuity.
    """

    def __init__(self) -> None:
        super().__init__(
            funcs=[
                self.exact_reward,
                self.target_containment_reward,
                self.orthography_reward,
                self.char_f1_reward,
                self.length_reward,
            ],
            weights=[0.45, 0.30, 0.10, 0.10, 0.05],
        )

    async def exact_reward(
        self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any
    ) -> float:
        response = _normalize(_extract_response(completion))
        return float(any(response == _normalize(ref) for ref in _references(answer, info)))

    async def target_containment_reward(
        self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any
    ) -> float:
        """Any attested reference appears in the response, scaled by precision.

        The precision factor ``min(1, 2*len(ref)/len(response))`` keeps full
        credit for answers up to twice the reference length and decays
        hyperbolically beyond that, so embedding the target in a dump of
        candidate strings does not pay.
        """
        response = _extract_response(completion)
        normalized_response = _normalize(response)
        compact_response = _compact(response)
        best = 0.0
        for reference in _references(answer, info):
            normalized_ref = _normalize(reference)
            compact_ref = _compact(reference)
            present = bool(
                (normalized_ref and normalized_ref in normalized_response)
                or (compact_ref and compact_ref in compact_response)
            )
            if not present:
                continue
            precision = min(1.0, (2 * max(len(compact_ref), 1)) / max(len(compact_response), 1))
            best = max(best, precision)
        return best

    async def orthography_reward(
        self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any
    ) -> float:
        """Recall of Cree marks vs the best-matching reference.

        When the reference carries no marks (English-target tasks), the channel
        rewards NOT hallucinating Cree diacritics instead of returning zero.
        """
        response = _extract_response(completion)
        reference = _best_reference(response, _references(answer, info))
        expected_marks = _orthography_marks(reference)
        if not expected_marks:
            spurious = sum(
                1 for char in unicodedata.normalize("NFC", response) if char in CREE_DIACRITIC_CHARS
            )
            return float(spurious == 0)
        response_marks = Counter(_orthography_marks(response))
        expected_counts = Counter(expected_marks)
        hits = sum(min(response_marks[char], count) for char, count in expected_counts.items())
        return hits / sum(expected_counts.values())

    async def char_f1_reward(
        self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any
    ) -> float:
        response = _extract_response(completion)
        return float(_char_f1(response, _best_reference(response, _references(answer, info))))

    async def length_reward(
        self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any
    ) -> float:
        response = _extract_response(completion).strip()
        if not response:
            return 0.0
        reference = _best_reference(response, _references(answer, info)) or str(answer or "")
        answer_len = max(len(reference.strip()), 1)
        ratio = len(response) / answer_len
        if 0.5 <= ratio <= 2.0:
            return 1.0
        distance = min(abs(math.log(max(ratio, 1e-6) / 0.5)), abs(math.log(max(ratio, 1e-6) / 2.0)))
        return max(0.0, 1.0 - distance / 2.0)


def build_dataset(
    dataset_path: str | Path | None = None,
    max_examples: int = -1,
    seed: int = 42,
    shuffle: bool = True,
    task_type_filter: str | Sequence[str] | None = None,
    direction_filter: str | Sequence[str] | None = None,
    augment_multi_reference: bool = True,
    dataset_split: str = "train",
) -> Dataset:
    source = _resolve_dataset_source(dataset_path)
    if _is_hub_id(source):
        raw_rows = _read_hub_rows(str(source), dataset_split)
    else:
        raw_rows = _read_jsonl(source)
    records = _prepare_records(raw_rows)
    if augment_multi_reference:
        # Augment BEFORE filtering so counterpart tasks in the other direction
        # still contribute their attested pairs to the answer sets.
        records = _augment_multi_reference(records)
    records = _filter_records(
        records,
        task_type_filter=task_type_filter,
        direction_filter=direction_filter,
    )
    if not records:
        raise ValueError("No usable Cree dictionary QA records found")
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
    max_examples: int = -1,
    eval_fraction: float = 0.10,
    eval_examples: int = 128,
    system_prompt: str | None = None,
    sampling_args: dict[str, Any] | None = None,
    seed: int = 42,
    shuffle: bool = True,
    task_type_filter: str | Sequence[str] | None = None,
    direction_filter: str | Sequence[str] | None = None,
    augment_multi_reference: bool = True,
    dataset_split: str = "train",
    **_: Any,
) -> vf.Environment:
    # Prime's generic eval harness may pass multi-turn kwargs to installed environments.
    dataset = build_dataset(
        dataset_path=dataset_path,
        max_examples=max_examples,
        seed=seed,
        shuffle=shuffle,
        task_type_filter=task_type_filter,
        direction_filter=direction_filter,
        augment_multi_reference=augment_multi_reference,
        dataset_split=dataset_split,
    )
    train_dataset, eval_dataset = _split_dataset(dataset, eval_fraction, eval_examples, seed)
    prompt = system_prompt or DEFAULT_SYSTEM_PROMPT
    env = vf.SingleTurnEnv(
        dataset=train_dataset,
        eval_dataset=eval_dataset,
        system_prompt=prompt,
        rubric=CreeDictionaryRubric(),
        sampling_args=sampling_args,
        message_type="chat",
    )
    env.system_prompt = prompt
    return env
