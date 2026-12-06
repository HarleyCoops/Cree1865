# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

Cree1865 tests one hypothesis: whether a single historical volume (Rev. E. A.
Watkins' 1865 *A Dictionary of the Cree Language*) is enough to extract, train,
publish, and iteratively improve a low-resource language model. It is the second
artifact in a research line after `Dakota1890`, and the code is **still
Dakota-derived** — see the naming caveat below.

The end-to-end chain: PDF page render → VLM extraction → structured dictionary
schema → synthetic SFT + RL task generation → deterministic GRPO reward
environment → Tinker training → published Prime Verifier environment + HF model
card → (planned) community correction loop.

## Critical naming caveat

The codebase was forked from Dakota1890 and **package/module names are
deliberately not renamed**:

- Extraction lives in the `dakota_extraction` package even for Cree work.
- The legacy packaged RL environment is `dakota_grammar_translation`; the **Cree
  environment is `environments/cree1865_dictionary_qa`** (this is the live one).
- Cree-specific code is added alongside Dakota code with a `cree_` prefix
  (e.g. `cree_extraction_prompt.py`, `cree_task_generator.py`,
  `cree_dictionary_schema.py`, `profiles/cree1865.py`).

Rule for this repo (from `PIPELINE.md`): **preserve the known-good pipeline
shape; generalize only where the Cree source actually requires it.** When adding
Cree functionality, add a `cree_`-prefixed sibling rather than mutating the
Dakota path, unless the change is genuinely shared.

## Commands

```bash
# Install (base + inference + tinker + the LIVE Cree env)
python -m pip install -r requirements.txt
python -m pip install -r requirements_hf_inference.txt
python -m pip install -r requirements-tinker.txt
python -m pip install -e environments/cree1865_dictionary_qa

# Lint (matches CI) — ruff selects only F, E7, E9
ruff check dakota_extraction dakota_rl_training environments tests run_inference.py hf_inference_standalone.py

# Tests — CI runs OFFLINE so no API keys are needed
OFFLINE=1 pytest -q              # offline subset (CI default)
pytest -q                        # full suite (needs API keys / network)
pytest tests/test_cree1865_environment.py -q          # single file
pytest tests/test_cree1865_environment.py::test_cree_rubric_has_no_free_affix_channel   # single test

# Prime Verifier env smoke
cd environments/cree1865_dictionary_qa
uv pip install -e . && uv run vf-eval cree1865_dictionary_qa -n 5 -r 1
```

`OFFLINE=1` is enforced by `conftest.py`: in offline mode it skips any test whose
nodeid contains an API keyword (claude, anthropic, openrouter, qwen, inference,
verifier, prime, primeintellect, rl), keeping only `test_offline_eval.py` plus
keyword-free tests. Write new pure-logic tests so they run under OFFLINE.

## Pipeline stages and entry points

1. **Extraction** — `python scripts/cree/run_cree_pipeline.py --dictionary-pages 29 40 100 --reverse-pages 212 220`
   renders selected PDF pages and runs VLM extraction. Page boundaries are pinned
   in `dakota_extraction/profiles/cree1865.py` (`CREE1865_PROFILE`): front matter
   ends at PDF page 28, Part I English→Cree starts at page 29, Part II Cree→English
   starts at PDF page 212 (printed page 184). Three extraction prompts:
   `cree_extraction_prompt` (Part I), `cree_reverse_extraction_prompt` (Part II,
   normalizes Cree headwords to `cree_primary` and glosses to `english_headword`),
   and `cree_grammar_extraction_prompt` (front matter).
2. **Dataset build** — `CreeTrainingDatasetBuilder`
   (`dakota_extraction/datasets/cree_training_dataset_builder.py`) dedupes entries
   and emits SFT splits + bidirectional RL tasks via `cree_task_generator.py`.
   Generated data lives under `data/` and is **git-ignored** (large); only the
   code is tracked so artifacts regenerate. The full build referenced everywhere is
   `data/cree_goal_run_20260624_full_dictionary/training_datasets/rl_tasks_all.jsonl`.
3. **RL environment** — `environments/cree1865_dictionary_qa/.../environment.py`
   defines `CreeDictionaryRubric` and `load_environment`. It is a `verifiers`
   `SingleTurnEnv`. Reward is **deterministic, no LLM judge, correctness-gated,
   multi-reference** (v0.2.0):
   `0.45*exact + 0.30*target_containment + 0.10*orthography_recall + 0.10*char_f1 + 0.05*concise_length`.
   Exact/containment accept ANY attested reference in `info["answers"]`
   (built by `dakota_extraction/datasets/cree_answer_key.py`; legacy
   single-answer task files are augmented at load time by grouping
   forward/backward pairs across entries). Affix-fragment variants (`-num`)
   are never accepted as standalone answers. The orthography channel and
   `_normalize`/`_compact` helpers exist specifically to preserve Cree marks
   (macrons, acutes, circumflexes, hyphens, apostrophes) — do not strip them
   in normalization. `dataset_path` also accepts `hf://org/name[:config]`.
4. **Training** — `python dakota_rl_training/tinker_train.py --rubric-name cree ...`
   trains on Thinking Machines' Tinker. The `--rubric-name {dakota,cree}` flag
   selects the reward family; **always pass `cree`** for this repo. The published
   run used `Qwen/Qwen3.5-4B`, renderer `qwen3_5_disable_thinking`, 1200 steps.
5. **Publish / inference** — `run_inference.py`, `hf_inference_standalone.py`,
   `huggingface_space/app.py`, and `scripts/inference/`. Base model + adapter ids
   are asserted consistent across surfaces by `tests/test_inference_configuration.py`.

## Layout

- `dakota_extraction/` — extraction library: `core/` (page processors +
  prompts), `datasets/` (builders, task generators, `orthography.py`),
  `schemas/`, `profiles/`, `tools/` (PDF ingest, image conversion),
  `tinker_qwen3vl/` (Qwen3-VL extraction path).
- `dakota_rl_training/` — training launchers (`tinker_train.py`, `train.py`) and
  a large set of operational `*.md` runbooks for remote GPU providers
  (Prime Intellect, Lambda, Hyperbolic). These `.md` files are launch ledgers,
  not code.
- `environments/` — packaged RL environments. `cree1865_dictionary_qa` is live;
  `aquarat_math` and `repo2rlenv` are auxiliary.
- `scripts/` — grouped by stage: `cree/`, `extraction/`, `rl/`, `conversion/`,
  `inference/`, `analysis/`, `visualization/`, `utilities/`.
- `wandb_analysis/` — exported reward ledger CSVs from training runs.
- `sources/`, `CreeDictionary.pdf` — source scans of the Watkins dictionary.

## Conventions

- Python 3.10+ (ruff targets 3.11), line length 100.
- API keys via `.env` (copy from `.env.template`). Per-stage keys:
  `ANTHROPIC_API_KEY` (extraction VLM), `GOOGLE_API_KEY` (synthetic QA — use
  `google-genai`, **not** the deprecated `google-generativeai`, which pins an
  incompatible protobuf), `OPENAI_API_KEY` (SFT baseline), `HF_TOKEN`,
  `WANDB_API_KEY`, `TINKER_API_KEY`.
- The reward ledger is intentionally decomposed and visible — keep reward
  channels named and individually logged rather than collapsing to a scalar; the
  interpretability of per-channel failure is a project goal, not incidental.
