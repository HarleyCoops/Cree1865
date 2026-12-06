from __future__ import annotations

from scripts.cree.create_english_to_cree_rl_fork import build_english_to_cree_fork


def _row(row_id: str, task_type: str, direction: str, answer: str) -> dict:
    return {
        "id": row_id,
        "task_id": row_id,
        "question": f"Question for {row_id}.",
        "prompt": f"Question for {row_id}.",
        "answer": answer,
        "task_type": task_type,
        "difficulty": "easy",
        "info": {
            "task_type": task_type,
            "difficulty": "easy",
            "direction": direction,
            "special_chars": [],
            "required_affixes": [],
            "verification_pattern": answer,
        },
        "metadata": {
            "direction": direction,
            "entry_id": row_id,
        },
    }


def test_english_to_cree_fork_keeps_only_word_translation_rows() -> None:
    train_rows, eval_rows, report = build_english_to_cree_fork(
        [
            _row("word_1", "word_translation", "english_to_cree", "Kistookun"),
            _row("reverse_1", "reverse_translation", "cree_to_english", "Door"),
            _row("word_2", "word_translation", "english_to_cree", "Wapiskaw"),
        ],
        seed=1865,
        eval_records=8,
    )

    assert {row["task_type"] for row in train_rows} == {"word_translation"}
    assert {row["info"]["direction"] for row in train_rows} == {"english_to_cree"}
    assert {row["task_type"] for row in eval_rows} == {"word_translation"}
    assert {row["info"]["direction"] for row in eval_rows} == {"english_to_cree"}
    assert report["source_records"] == 3
    assert report["selected_records"] == 2
    assert report["rejected_records"] == 1
    assert report["selected_task_type_counts"] == {"word_translation": 2}
    assert report["selected_direction_counts"] == {"english_to_cree": 2}
    assert report["train_task_type_counts"] == {"word_translation": len(train_rows)}
