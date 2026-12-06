from __future__ import annotations

import json
from pathlib import Path


def _sample_qa_rows() -> list[dict[str, object]]:
    return [
        {
            "id": "page_029_entry_001_qa_english_to_cree",
            "question": "What is the Cree for 'Rabbit'?",
            "answer": "wapos",
            "direction": "english_to_cree",
            "metadata": {"entry_id": "page_029_entry_001", "page": 29, "difficulty": "easy"},
        },
        {
            "id": "page_029_entry_002_qa_english_to_cree",
            "question": "What is the Cree for 'Red'?",
            "answer": "miskwaw",
            "direction": "english_to_cree",
            "metadata": {"entry_id": "page_029_entry_002", "page": 29, "difficulty": "easy"},
        },
        {
            "id": "page_029_entry_003_qa_english_to_cree",
            "question": "What is the Cree for 'Stone'?",
            "answer": "asiniy",
            "direction": "english_to_cree",
            "metadata": {"entry_id": "page_029_entry_003", "page": 29, "difficulty": "easy"},
        },
    ]


def _sample_rules(path: Path) -> None:
    payload = {
        "rules": [
            {
                "rule_id": "ORTH-001",
                "rule_type": "orthography",
                "rule_name": "Avoid Double Consonants",
                "verification_pattern": "Prefer a standardized Cree spelling without unsupported double consonants.",
                "difficulty": "easy",
            }
        ]
    }
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_cree_fluency_rubric_rewards_grounded_composition_over_lookup_answer() -> None:
    from dakota_rl_training.tinker_integration.cree import create_cree_fluency_rubric

    rubric = create_cree_fluency_rubric()
    answer = "wapos miskwaw"
    info = {
        "task_type": "dictionary_grounded_fluency",
        "required_lexical_items": ["wapos", "miskwaw"],
        "required_patterns": ["wapos miskwaw"],
        "forbidden_terms": ["not-in-source"],
        "min_response_tokens": 2,
        "max_response_tokens": 8,
    }

    good = [{"role": "assistant", "content": "wapos miskwaw."}]
    lookup_only = [{"role": "assistant", "content": "wapos"}]
    unsupported = [{"role": "assistant", "content": "wapos not-in-source"}]

    good_score = rubric.score(good, answer, info=info)
    good_ledger = rubric.get_last_ledger()
    lookup_score = rubric.score(lookup_only, answer, info=info)
    unsupported_score = rubric.score(unsupported, answer, info=info)

    assert good_score > lookup_score
    assert good_score > unsupported_score
    assert good_ledger is not None
    assert good_ledger["lexical_grounding_raw"] == 1.0
    assert good_ledger["composition_raw"] == 1.0
    assert good_ledger["unsupported_penalty_raw"] == 1.0


def test_cree_fluency_task_builder_creates_dictionary_grounded_tasks(tmp_path: Path) -> None:
    from scripts.cree.create_cree_dictionary_fluency_tasks import build_cree_fluency_tasks

    rules_path = tmp_path / "all_rl_rules.json"
    _sample_rules(rules_path)

    tasks, report = build_cree_fluency_tasks(_sample_qa_rows(), rules_path=rules_path)

    assert tasks
    assert report["task_count"] == len(tasks)
    assert report["grammar_rule_count"] == 1
    assert {task["task_type"] for task in tasks} == {"dictionary_grounded_fluency"}
    assert all(task["info"]["task_type"] == "dictionary_grounded_fluency" for task in tasks)
    assert all(task["info"]["required_lexical_items"] for task in tasks)
    assert all(task["info"]["required_rules"] == ["ORTH-001"] for task in tasks)
    assert not {"word_translation", "reverse_translation"}.intersection({task["task_type"] for task in tasks})


def test_cree_fluency_task_files_split_train_eval(tmp_path: Path) -> None:
    from scripts.cree.create_cree_dictionary_fluency_tasks import build_cree_fluency_tasks, write_task_files

    tasks, report = build_cree_fluency_tasks(_sample_qa_rows())
    paths = write_task_files(tasks, report, tmp_path, eval_fraction=0.25)

    train_rows = [json.loads(line) for line in paths["train"].read_text(encoding="utf-8").splitlines()]
    eval_rows = [json.loads(line) for line in paths["eval"].read_text(encoding="utf-8").splitlines()]

    assert train_rows
    assert eval_rows
    assert json.loads(paths["report"].read_text(encoding="utf-8"))["grammar_only"] is False


def test_tinker_train_accepts_cree_fluency_rubric_name() -> None:
    from dakota_rl_training.tinker_train import build_argument_parser, build_dataset_builder

    args = build_argument_parser().parse_args(["--rubric-name", "cree_fluency"])
    builder = build_dataset_builder(args)

    assert builder.rubric_name == "cree_fluency"


def test_cree_fluency_launcher_uses_fluency_rubric_and_dataset() -> None:
    launcher = Path("dakota_rl_training/launch_cree_dictionary_fluency_tinker.ps1").read_text(encoding="utf-8")

    assert "create_cree_dictionary_fluency_tasks.py" in launcher
    assert "--rubric-name cree_fluency" in launcher
    assert "cree_fluency_tasks_train.jsonl" in launcher
    assert "cree1865-dictionary-grounded-fluency-v1" in launcher
