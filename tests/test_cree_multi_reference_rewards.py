"""Offline tests for the multi-reference answer key and correctness-gated rubric."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "environments" / "cree1865_dictionary_qa"
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from cree1865_dictionary_qa.environment import (
    CreeDictionaryRubric,
    _parse_hub_spec,
    build_dataset,
)
from dakota_extraction.datasets.cree_answer_key import (
    CreeAnswerKey,
    is_standalone_form,
)
from dakota_extraction.datasets.cree_task_generator import (
    NormalizedCreeEntry,
    build_backward_task,
    build_forward_task,
)


def _entry(entry_id: str, english: str, cree: str, variants: list[str] | None = None) -> NormalizedCreeEntry:
    return NormalizedCreeEntry(
        entry_id=entry_id,
        english_headword=english,
        cree_primary=cree,
        part_of_speech="v. t.",
        qualifiers=[],
        variants=variants or [],
        examples=[],
        usage_notes=None,
        page_number=29,
        source_image=None,
        confidence=0.9,
    )


def _score(rubric: CreeDictionaryRubric, completion: Any, answer: str, info: dict[str, Any]) -> float:
    async def _run() -> float:
        total = 0.0
        for weight, func in zip(rubric.weights, rubric.funcs):
            total += weight * await func(completion=completion, answer=answer, info=info)
        return total

    return asyncio.run(_run())


def _msg(content: str) -> list[dict[str, str]]:
    return [{"role": "assistant", "content": content}]


# ---------------------------------------------------------------- answer key


def test_affix_fragments_are_not_standalone_forms() -> None:
    assert not is_standalone_form("-num")
    assert not is_standalone_form("nuku-")
    assert not is_standalone_form("-")
    assert is_standalone_form("nuku-tāo")
    assert is_standalone_form("oopisikwatis")


def test_answer_key_merges_cree_forms_across_entries() -> None:
    entries = [
        _entry("e1", "Abandon", "Wāpi-nāo", variants=["-num", "nuku-tāo"]),
        _entry("e2", "Abandon", "Nukutāo"),
    ]
    key = CreeAnswerKey.from_entries(entries)

    forward = key.forward_references(entries[0])
    assert forward[0] == "Wāpi-nāo"
    assert "nuku-tāo" in forward and "Nukutāo" in forward
    assert "-num" not in forward


def test_answer_key_merges_glosses_for_shared_cree_form() -> None:
    entries = [
        _entry("e1", "Abandon", "Wāpi-nāo"),
        _entry("e2", "Forsake", "Wāpi-nāo"),
    ]
    key = CreeAnswerKey.from_entries(entries)

    backward = key.backward_references(entries[0])
    assert backward[0] == "Abandon"
    assert "Forsake" in backward


def test_task_generator_emits_multi_reference_answers() -> None:
    entries = [
        _entry("e1", "Abandon", "Wāpi-nāo", variants=["nuku-tāo"]),
        _entry("e2", "Abandon", "Nukutāo"),
    ]
    key = CreeAnswerKey.from_entries(entries)

    forward = build_forward_task(entries[0], key)
    assert forward["answer"] == "Wāpi-nāo"
    assert forward["answers"] == forward["info"]["answers"]
    assert set(forward["answers"]) >= {"Wāpi-nāo", "nuku-tāo", "Nukutāo"}

    backward = build_backward_task(entries[0], key)
    assert backward["answers"] == ["Abandon"]

    # Without a key, fall back to entry-local references.
    solo = build_forward_task(entries[0])
    assert solo["answers"] == ["Wāpi-nāo", "nuku-tāo"]


# -------------------------------------------------------------------- rubric


def test_attested_variant_scores_like_canonical_answer() -> None:
    rubric = CreeDictionaryRubric()
    info = {"answers": ["Wāpi-nāo", "Nukutāo"]}

    canonical = _score(rubric, _msg("Wāpi-nāo"), "Wāpi-nāo", info)
    variant = _score(rubric, _msg("Nukutāo"), "Wāpi-nāo", info)
    wrong = _score(rubric, _msg("Kistookun"), "Wāpi-nāo", info)

    assert canonical > 0.9
    assert variant > 0.9
    assert wrong < 0.35


def test_wrong_answer_cannot_ride_similarity_channels() -> None:
    """Diacritic-rich, right-length junk must stay far below a correct answer."""
    rubric = CreeDictionaryRubric()
    info = {"answers": ["Wāpi-nāo"]}

    gamed = _score(rubric, _msg("nāwā-pio"), "Wāpi-nāo", info)  # anagram-ish junk
    correct = _score(rubric, _msg("Wāpi-nāo"), "Wāpi-nāo", info)

    assert gamed <= 0.30
    assert correct - gamed >= 0.6


def test_containment_decays_when_answer_is_buried_in_padding() -> None:
    rubric = CreeDictionaryRubric()
    info = {"answers": ["Wāpi-nāo"]}
    padding = " ".join(f"candidate{i}" for i in range(30))

    clean = _score(rubric, _msg("Wāpi-nāo"), "Wāpi-nāo", info)
    buried = _score(rubric, _msg(f"{padding} Wāpi-nāo {padding}"), "Wāpi-nāo", info)

    assert buried < clean - 0.4


def test_orthography_penalizes_hallucinated_diacritics_on_english_targets() -> None:
    rubric = CreeDictionaryRubric()
    info = {"answers": ["Abandon"]}

    plain = asyncio.run(
        rubric.orthography_reward(completion=_msg("Abandon"), answer="Abandon", info=info)
    )
    hallucinated = asyncio.run(
        rubric.orthography_reward(completion=_msg("Abāndōn"), answer="Abandon", info=info)
    )

    assert plain == 1.0
    assert hallucinated == 0.0


def test_rubric_backward_compatible_with_single_answer_rows() -> None:
    rubric = CreeDictionaryRubric()
    score = _score(rubric, _msg("Wāpi-nāo"), "Wāpi-nāo", {})
    assert score > 0.9


# ------------------------------------------------------------ dataset loading


def _legacy_row(entry_id: str, direction: str, question: str, answer: str) -> dict[str, Any]:
    task_type = "word_translation" if direction == "english_to_cree" else "reverse_translation"
    return {
        "id": f"{entry_id}_{direction}",
        "question": question,
        "answer": answer,
        "task_type": task_type,
        "difficulty": "easy",
        "info": {"task_type": task_type, "difficulty": "easy"},
        "metadata": {"direction": direction, "entry_id": entry_id, "page": 29},
    }


def test_build_dataset_augments_legacy_rows_with_cross_entry_references(tmp_path: Path) -> None:
    rows = [
        _legacy_row("e1", "english_to_cree", "Translate: Abandon", "Wāpi-nāo"),
        _legacy_row("e1", "cree_to_english", "Meaning of: Wāpi-nāo", "Abandon"),
        _legacy_row("e2", "english_to_cree", "Translate: Abandon", "Nukutāo"),
        _legacy_row("e2", "cree_to_english", "Meaning of: Nukutāo", "Abandon"),
    ]
    path = tmp_path / "legacy.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")

    dataset = build_dataset(dataset_path=path, shuffle=False)

    by_id = {row["id"]: row for row in dataset}
    forward_answers = by_id["e1_english_to_cree"]["info"]["answers"]
    assert forward_answers[0] == "Wāpi-nāo"
    assert "Nukutāo" in forward_answers
    # Direction filter still works after augmentation, and keeps augmented answers.
    filtered = build_dataset(dataset_path=path, direction_filter="english_to_cree", shuffle=False)
    assert all(row["info"]["direction"] == "english_to_cree" for row in filtered)
    assert any("Nukutāo" in row["info"]["answers"] for row in filtered)


def test_build_dataset_augmentation_can_be_disabled(tmp_path: Path) -> None:
    rows = [
        _legacy_row("e1", "english_to_cree", "Translate: Abandon", "Wāpi-nāo"),
        _legacy_row("e1", "cree_to_english", "Meaning of: Wāpi-nāo", "Abandon"),
        _legacy_row("e2", "english_to_cree", "Translate: Abandon", "Nukutāo"),
        _legacy_row("e2", "cree_to_english", "Meaning of: Nukutāo", "Abandon"),
    ]
    path = tmp_path / "legacy.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")

    dataset = build_dataset(dataset_path=path, shuffle=False, augment_multi_reference=False)
    by_id = {row["id"]: row for row in dataset}
    assert by_id["e1_english_to_cree"]["info"]["answers"] == ["Wāpi-nāo"]


def test_parse_hub_spec_variants() -> None:
    assert _parse_hub_spec("hf://Org/name") == ("Org/name", None)
    assert _parse_hub_spec("hf://Org/name:rl_tasks") == ("Org/name", "rl_tasks")
    assert _parse_hub_spec("hf://datasets/Org/name") == ("Org/name", None)
