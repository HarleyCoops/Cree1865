from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from datasets import Dataset

from scripts.cree.create_cree_grammar_rl_tasks import (
    BANNED_TASK_TYPES,
    build_cree_grammar_tasks,
    write_task_files,
)


def _write_rules(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    payload = {
        "rules": [
            {
                "rule_id": "cree_suffix_is",
                "rule_type": "morphology",
                "rule_name": "Cree diminutive suffix -is",
                "rule_description": "The suffix -is attaches to a noun base to form a diminutive.",
                "dakota_pattern": "{noun_base} + is -> diminutive noun",
                "english_explanation": "The suffix -is marks a diminutive.",
                "positive_examples": [
                    {
                        "dakota": "cupis",
                        "english": "a small cup",
                        "gloss": "cup + diminutive",
                        "notes": "English loan stem plus Cree suffix.",
                    }
                ],
                "negative_examples": [
                    {
                        "dakota": "cup",
                        "english": "plain cup",
                        "notes": "Missing the diminutive suffix.",
                    }
                ],
                "verification_pattern": "cup + is = cupis",
                "source_pages": [24],
                "confidence": 0.8,
                "difficulty": "easy",
                "constraints": "Applies to noun stems.",
            },
            {
                "rule_id": "cree_a_sound",
                "rule_type": "phonology",
                "rule_name": "Plain a sound",
                "rule_description": "Plain a is pronounced as in father.",
                "dakota_pattern": "a -> father vowel",
                "english_explanation": "Plain a maps to the father vowel.",
                "positive_examples": [
                    {
                        "dakota": "a",
                        "english": "father vowel",
                        "gloss": "plain a",
                        "notes": "No diacritic.",
                    }
                ],
                "negative_examples": [],
                "verification_pattern": "plain a -> father vowel",
                "source_pages": [28],
                "confidence": 0.8,
                "difficulty": "easy",
                "constraints": "No diacritic.",
            },
        ],
    }
    (path / "all_rl_rules.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")


def test_cree_grammar_task_generation_excludes_lookup_and_reverse_lookup(tmp_path: Path) -> None:
    rules_dir = tmp_path / "rules"
    _write_rules(rules_dir)

    tasks, report = build_cree_grammar_tasks(rules_dir)
    task_types = {task["info"]["task_type"] for task in tasks}

    assert tasks
    assert not task_types.intersection(BANNED_TASK_TYPES)
    assert "word_translation" not in task_types
    assert "reverse_translation" not in task_types
    assert {"identify_pattern", "morphology", "affix_insertion", "phonology"}.issubset(task_types)
    assert report["banned_task_count"] == 0
    assert report["task_type_counts"]["affix_insertion"] == 1


def test_cree_affix_tasks_require_real_affixes_and_carry_rule_metadata(tmp_path: Path) -> None:
    rules_dir = tmp_path / "rules"
    _write_rules(rules_dir)

    tasks, _ = build_cree_grammar_tasks(rules_dir)
    affix_task = next(task for task in tasks if task["info"]["task_type"] == "affix_insertion")

    assert affix_task["answer"] == "cupis"
    assert affix_task["info"]["required_affixes"] == ["-is"]
    assert affix_task["info"]["rule_id"] == "cree_suffix_is"
    assert affix_task["metadata"]["source"] == "cree_grammar_rules"
    assert "Cree" in affix_task["prompt"]


def test_write_task_files_splits_eval_and_rejects_banned_task_types(tmp_path: Path) -> None:
    rules_dir = tmp_path / "rules"
    out_dir = tmp_path / "out"
    _write_rules(rules_dir)

    tasks, report = build_cree_grammar_tasks(rules_dir)
    paths = write_task_files(tasks, report, out_dir, eval_fraction=0.25)

    train_rows = [json.loads(line) for line in paths["train"].read_text(encoding="utf-8").splitlines()]
    eval_rows = [json.loads(line) for line in paths["eval"].read_text(encoding="utf-8").splitlines()]
    all_rows = train_rows + eval_rows

    assert train_rows
    assert eval_rows
    assert not {row["info"]["task_type"] for row in all_rows}.intersection(BANNED_TASK_TYPES)
    assert json.loads(paths["report"].read_text(encoding="utf-8"))["banned_task_count"] == 0


def test_cree_grammar_rubric_empty_required_affixes_do_not_create_free_reward() -> None:
    from dakota_rl_training.tinker_integration.cree import create_cree_grammar_rubric

    rubric = create_cree_grammar_rubric()
    bad = [{"role": "assistant", "content": "I do not know."}]
    empty_affix_score = rubric.score(
        bad,
        "cupis",
        info={
            "task_type": "morphology",
            "required_affixes": [],
            "verification_pattern": "cup + is = cupis",
            "difficulty": "easy",
        },
    )
    ledger = rubric.get_last_ledger()

    assert ledger is not None
    assert ledger["affix_raw"] == 0.0
    assert ledger["contrib_affix"] == 0.0
    assert empty_affix_score < 0.3


def test_tinker_train_accepts_cree_grammar_rubric_name() -> None:
    from dakota_rl_training.tinker_train import build_argument_parser, build_dataset_builder

    args = build_argument_parser().parse_args(["--rubric-name", "cree_grammar"])
    builder = build_dataset_builder(args)

    assert builder.rubric_name == "cree_grammar"


def test_tinker_train_accepts_repeat_train_batches() -> None:
    from dakota_rl_training.tinker_train import build_argument_parser, build_dataset_builder

    args = build_argument_parser().parse_args(["--repeat-train-batches", "800"])
    builder = build_dataset_builder(args)

    assert builder.repeat_train_batches == 800


def test_dakota_grammar_dataset_cycles_training_examples_for_repeated_batches() -> None:
    from dakota_rl_training.tinker_integration.dataset import DakotaGrammarDataset
    from dakota_rl_training.tinker_integration.types import DakotaGrammarExample

    examples = [
        DakotaGrammarExample(
            example_id=f"ex_{idx}",
            prompt=f"Question {idx}",
            answer=f"Answer {idx}",
            info={"difficulty": "easy"},
            task="morphology",
        )
        for idx in range(3)
    ]
    dataset = DakotaGrammarDataset(
        examples=examples,
        batch_size=2,
        group_size=1,
        renderer=None,
        system_prompt="test",
        shuffle=False,
        repeat_batches=5,
    )

    assert len(dataset) == 5
    assert [group.example.example_id for group in dataset.get_batch(0)] == ["ex_0", "ex_1"]
    assert [group.example.example_id for group in dataset.get_batch(1)] == ["ex_2", "ex_0"]
    assert [group.example.example_id for group in dataset.get_batch(2)] == ["ex_1", "ex_2"]


def test_cree_grammar_launcher_uses_full_frontmatter_rules() -> None:
    launcher = Path("dakota_rl_training/launch_cree_grammar_only_tinker.ps1").read_text(encoding="utf-8")

    assert "data\\cree_grammar_frontmatter_full_20260626\\rl_training_rules" in launcher
    assert "data\\cree_live_local_run\\rl_training_rules" not in launcher


def test_cree_grammar_launcher_requests_800_repeated_batches() -> None:
    launcher = Path("dakota_rl_training/launch_cree_grammar_only_tinker.ps1").read_text(encoding="utf-8")

    assert "--max-steps 800" in launcher
    assert "--repeat-train-batches 800" in launcher


def test_tinker_cree_grammar_dataset_rejects_lookup_rows() -> None:
    from dakota_rl_training.tinker_integration.dataset import _dataset_to_examples

    dataset = Dataset.from_list(
        [
            {
                "id": "bad_lookup",
                "question": "What is the Cree for door?",
                "answer": "kistookun",
                "task_type": "word_translation",
                "info": {"task_type": "word_translation"},
            }
        ]
    )

    with pytest.raises(ValueError, match="lookup"):
        _dataset_to_examples(dataset, banned_task_types=BANNED_TASK_TYPES)


def test_prime_cree_grammar_environment_loads_grammar_only_dataset(tmp_path: Path) -> None:
    rules_dir = tmp_path / "rules"
    out_dir = tmp_path / "out"
    _write_rules(rules_dir)
    tasks, report = build_cree_grammar_tasks(rules_dir)
    paths = write_task_files(tasks, report, out_dir, eval_fraction=0.25)

    package_root = Path(__file__).resolve().parents[1] / "environments" / "cree1865_grammar_rules"
    sys.path.insert(0, str(package_root))
    try:
        from cree1865_grammar_rules.environment import CreeGrammarRubric, load_environment
    finally:
        sys.path.remove(str(package_root))

    env = load_environment(dataset_path=paths["train"], eval_path=paths["eval"], max_examples=4, eval_examples=2)

    assert isinstance(env.rubric, CreeGrammarRubric)
    assert len(env.dataset) == 4
    assert env.eval_dataset is not None
    assert all(row["info"]["task_type"] not in BANNED_TASK_TYPES for row in env.dataset)
