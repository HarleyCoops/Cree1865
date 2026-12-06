"""Publish the Cree1865 training datasets to the Hugging Face Hub.

Pushes the multi-reference RL tasks, SFT splits, plain QA pairs, dictionary-grounded
fluency/repair tasks, front-matter grammar tasks, and held-out synthetic-expansion
probes as separate configs of one Hub dataset, plus a comprehensive dataset card.

The RL config is directly loadable by the Prime/verifiers environment:

    load_environment(dataset_path="hf://HarleyCooper/cree1865-watkins-dictionary-qa:rl_tasks")

Usage:
    python scripts/cree/publish_cree_datasets_to_hub.py --dry-run
    python scripts/cree/publish_cree_datasets_to_hub.py            # needs HF_TOKEN
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
MULTIREF_DIR = (
    REPO_ROOT
    / "data"
    / "cree_goal_run_20260624_full_dictionary"
    / "training_datasets_multiref"
)
FALLBACK_DATA_DIR = (
    REPO_ROOT
    / "data"
    / "cree_goal_run_20260624_full_dictionary"
    / "training_datasets"
)
DEFAULT_DATA_DIR = MULTIREF_DIR if MULTIREF_DIR.exists() else FALLBACK_DATA_DIR
EXTRA_DATASETS_DIR = REPO_ROOT / "dakota_rl_training" / "datasets"
DEFAULT_REPO_ID = "HarleyCooper/cree1865-watkins-dictionary-qa"

CONFIG_FILES: dict[str, dict[str, str]] = {
    "rl_tasks": {"train": "rl_tasks_all.jsonl"},
    "sft": {"train": "sft_train.jsonl", "validation": "sft_valid.jsonl"},
    "qa_pairs": {"train": "qa_pairs_all.jsonl"},
}

EXTRA_CONFIG_PATHS: dict[str, dict[str, Path]] = {
    "fluency_tasks": {
        "train": EXTRA_DATASETS_DIR / "cree_fluency_tasks_train.jsonl",
        "validation": EXTRA_DATASETS_DIR / "cree_fluency_tasks_eval.jsonl",
    },
    "grammar_tasks": {
        "train": EXTRA_DATASETS_DIR / "cree_grammar_tasks_train.jsonl",
        "validation": EXTRA_DATASETS_DIR / "cree_grammar_tasks_eval.jsonl",
    },
    "synthetic_expanded_eval": {
        "validation": FALLBACK_DATA_DIR / "rl_tasks_synthetic_expanded_balanced_eval.jsonl",
    },
}

DATASET_CARD = """---
language:
  - cr
  - crk
  - en
license: apache-2.0
task_categories:
  - translation
  - question-answering
  - text-generation
tags:
  - cree
  - nehiyawewin
  - indigenous-languages
  - low-resource
  - watkins-1865
  - dictionary
  - rl
  - rlvr
  - grpo
  - prime-intellect
  - verifiers
pretty_name: Cree1865 Watkins Dictionary QA & Verifiable Post-Training Suite
---

# Cree1865 · Watkins (1865) Dictionary QA & Verifiable Post-Training Suite

Bidirectional `English <-> Cree` post-training datasets extracted and compiled from a single public-domain historical witness: **Rev. E. A. Watkins, *A Dictionary of the Cree Language, as Spoken by the Indians of the Hudson's Bay Company's Territories* (London, 1865; Internet Archive `cihm_41985`)**.

Built for [**HarleyCoops/Cree1865**](https://github.com/HarleyCoops/Cree1865), Volume 2 in the archival `Dictionary -> Extraction -> Dataset -> SFT -> RL + Verifier` research line alongside [**Dakota1890 (`riggs1890-lexicon-graph`)**](https://huggingface.co/datasets/HarleyCooper/riggs1890-lexicon-graph).

- **GitHub repository:** [`HarleyCoops/Cree1865`](https://github.com/HarleyCoops/Cree1865)
- **Model & diagnostic ledger card:** [`HarleyCooper/Cree1865`](https://huggingface.co/HarleyCooper/Cree1865)
- **Live inference Space:** [`HarleyCooper/Cree1865-Tinker-Inference`](https://huggingface.co/spaces/HarleyCooper/Cree1865-Tinker-Inference)
- **Prime Intellect `verifiers` package:** `harleycooper/cree1865-dictionary-qa` (`v0.2.0`)
- **Companion Dakota1890 brief:** [`TRILLIUM_POST_TRAINING_BRIEF.md`](https://github.com/HarleyCoops/Dakota1890/blob/main/docs/TRILLIUM_POST_TRAINING_BRIEF.md)

---

## Extraction & Corpus Summary

Watkins (1865) contains two internal dictionary halves inside one 501-page scan: **Part I (`English -> Cree`, PDF pp. 29–210)** and **Part II (`Cree -> English`, PDF pp. 212–end)**, preceded by front-matter pronunciation and grammatical notes (pp. 1–28).

| Measure | Count |
|---|---:|
| Extracted dictionary pages | **463** |
| Raw extracted entries | **19,607** |
| Deduplicated usable entries | **19,560** |
| Multi-variant entries | **4,049** |
| Bidirectional multi-reference RL tasks (`rl_tasks`) | **38,870** (`19,435` Eng->Cree · `19,435` Cree->Eng) |
| Supervised instruction splits (`sft`) | **18,463** train / **972** validation |
| Dictionary-grounded composition & repair tasks (`fluency_tasks`) | **34,981** train / **3,887** validation (`38,868` total) |
| Front-matter Cree grammar tasks (`grammar_tasks`) | **793** train / **88** validation (`881` total) |
| Held-out Cree-Contract varied-clue probes (`synthetic_expanded_eval`) | **2,048** validation |

---

## Dataset Configurations

```python
from datasets import load_dataset

# 1. Bidirectional RL tasks with multi-reference accepted answer sets
rl_ds = load_dataset("HarleyCooper/cree1865-watkins-dictionary-qa", "rl_tasks", split="train")

# 2. Supervised fine-tuning splits
sft_ds = load_dataset("HarleyCooper/cree1865-watkins-dictionary-qa", "sft")

# 3. Dictionary-grounded composition & repair tasks
fluency_ds = load_dataset("HarleyCooper/cree1865-watkins-dictionary-qa", "fluency_tasks")

# 4. Front-matter Cree grammar tasks
grammar_ds = load_dataset("HarleyCooper/cree1865-watkins-dictionary-qa", "grammar_tasks")

# 5. Held-out anchored synthetic-expansion evaluation probes (2,048 rows)
eval_probes = load_dataset("HarleyCooper/cree1865-watkins-dictionary-qa", "synthetic_expanded_eval", split="validation")
```

Or load directly inside the `verifiers` RL environment:

```python
from cree1865_dictionary_qa import load_environment

env = load_environment(dataset_path="hf://HarleyCooper/cree1865-watkins-dictionary-qa:rl_tasks")
```

- **`rl_tasks`** — Primary bidirectional dictionary environment tasks. Each row carries a canonical `answer` plus a multi-reference `answers` list uniting every Cree headword, standalone variant, or English gloss attested across both halves of Watkins (1865). Bound affix fragments recorded as shorthand variants (e.g. `-num`, `-tow`) are strictly excluded from standalone answers.
- **`sft`** — Instruction-tuning splits (`train` and `validation`) for Stage-1 lexical warm-start before GRPO.
- **`qa_pairs`** — Clean `question` / `answer` / `direction` records for retrieval, lookup indexing, and anchored prompt expansion (**The Cree Contract**: vary question surface, keep answers strictly bound to attested dictionary forms).
- **`fluency_tasks`** — Source-bounded phrase composition and synthetic-error repair tasks grounded in required dictionary forms and attached grammar rules.
- **`grammar_tasks`** — Rule-verification episodes extracted from Watkins' front-matter orthography, pronunciation, and abbreviation tables.
- **`synthetic_expanded_eval`** — 2,048 held-out evaluation probes from the 490,280-row anchored expansion run (`cree1865-synthetic-expansion-v1`, W&B `hda2wqhl`).

---

## Deterministic `v0.2.0` Multi-Reference Verifier (No LLM Judge)

In `cree1865_dictionary_qa` (`v0.2.0`), correctness channels carry `0.75` of the reward and surface-similarity shaping is capped at `<= 0.25` so a policy cannot Goodhart high scores via length compliance and character bigrams without producing an attested translation:

```python
reward = (
    0.45 * exact_match +          # matches ANY attested reference in `answers`
    0.30 * target_containment +   # attested reference present, precision-decayed against padding
    0.10 * orthography_recall +   # Cree macrons, circumflexes, acutes, hyphens, apostrophes
    0.10 * character_f1 +         # spelling overlap vs best-matching reference
    0.05 * concise_length         # anti-stuffing length discipline
)
```

---

## Provenance, Scope & Indigenous Data Governance (OCAP® / CARE)

- **Archival witness, not living Cree authority.** Watkins (1865) is a colonial-era missionary dictionary recording one 19th-century Hudson's Bay Company variety in Roman orthography (not Cree syllabics, and not a representation of the full Plains / Woods / Swampy / Moose / East Cree continuum).
- **Why public-domain historical scans.** Starting from an 1865 public-domain scan avoids scraping contemporary Cree speakers' media without consent while keeping every training row auditable back to a printed scan page (`metadata` JSON).
- **Intended community handoff.** Models trained on this dataset aim for bounded *fluency to the dictionary* — creating an inspectable, non-reward-hacked starting adapter designed for fluent speaker review, narrative correction triplets `(prompt, flawed output, speaker correction)`, and community-held weights under **OCAP®** and **CARE** principles.
"""


def _load_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def _stringify_nested(rows: list[dict]) -> list[dict]:
    """Serialize nested dicts to JSON strings so Arrow schemas stay stable."""
    prepared: list[dict] = []
    for row in rows:
        clean = dict(row)
        for key in ("info", "metadata"):
            if isinstance(clean.get(key), dict):
                clean[key] = json.dumps(clean[key], ensure_ascii=False)
        prepared.append(clean)
    return prepared


def build_dataset_dicts(data_dir: Path, include_extra: bool = True) -> dict[str, object]:
    from datasets import Dataset, DatasetDict

    configs: dict[str, DatasetDict] = {}
    for config_name, split_files in CONFIG_FILES.items():
        splits = {}
        for split, filename in split_files.items():
            path = data_dir / filename
            if not path.exists():
                print(f"[skip] {config_name}/{split}: {path} not found")
                continue
            splits[split] = Dataset.from_list(_stringify_nested(_load_jsonl(path)))
        if splits:
            configs[config_name] = DatasetDict(splits)

    if include_extra:
        for config_name, split_paths in EXTRA_CONFIG_PATHS.items():
            splits = {}
            for split, path in split_paths.items():
                if not path.exists():
                    print(f"[skip] {config_name}/{split}: {path} not found")
                    continue
                splits[split] = Dataset.from_list(_stringify_nested(_load_jsonl(path)))
            if splits:
                configs[config_name] = DatasetDict(splits)

    return configs


def _resolve_hf_token() -> str | None:
    load_dotenv(REPO_ROOT / ".env")
    if not os.environ.get("HF_TOKEN"):
        sibling_env = REPO_ROOT.parent / "Dakota1890" / ".env"
        if sibling_env.exists():
            load_dotenv(sibling_env)
    return os.environ.get("HF_TOKEN")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-id", default=DEFAULT_REPO_ID)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--no-extra-configs", action="store_true")
    parser.add_argument("--private", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Build and report; do not push.")
    args = parser.parse_args()

    if not args.data_dir.exists():
        raise SystemExit(f"Data dir not found: {args.data_dir} (run the dataset build first)")

    print(f"Building Hub configs from {args.data_dir} ...")
    configs = build_dataset_dicts(args.data_dir, include_extra=not args.no_extra_configs)
    if not configs:
        raise SystemExit("No dataset files found to publish.")

    for config_name, dataset_dict in configs.items():
        for split, dataset in dataset_dict.items():
            print(f"  {config_name}/{split}: {len(dataset)} rows, columns={dataset.column_names}")

    if args.dry_run:
        print("\n[dry-run] Nothing pushed. Dataset card preview:\n")
        print(DATASET_CARD[:600])
        return 0

    token = _resolve_hf_token()
    if not token:
        raise SystemExit("HF_TOKEN is not set (see .env.template).")

    for config_name, dataset_dict in configs.items():
        dataset_dict.push_to_hub(
            args.repo_id, config_name=config_name, private=args.private, token=token
        )
        print(f"Pushed config '{config_name}' to {args.repo_id}")

    from huggingface_hub import HfApi

    api = HfApi(token=token)
    api.upload_file(
        path_or_fileobj=DATASET_CARD.encode("utf-8"),
        path_in_repo="README.md",
        repo_id=args.repo_id,
        repo_type="dataset",
    )
    print(f"Uploaded dataset card to {args.repo_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
