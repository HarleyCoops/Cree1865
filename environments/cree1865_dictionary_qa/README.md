# Cree1865 Dictionary QA Environment

Prime Intellect / Verifiers single-turn RL environment for Watkins 1865 Cree dictionary lookup tasks.

This environment is Cree-specific. It does not import Dakota runtime classes or Dakota reward functions.

## Reward (v0.2.0 — correctness-gated, multi-reference)

A completion is correct when it matches **any attested translation** for the
task, not just one canonical string. Watkins frequently attests several Cree
forms per English headword (primary form, standalone variants, sibling
entries) and several glosses per Cree form; the environment carries these in
`info["answers"]` and, for legacy single-answer task files, reconstructs them
deterministically by grouping forward/backward task pairs across entries
(`augment_multi_reference=True`, default).

The reward stays deterministic — no LLM judge — with named channels:

```
reward = 0.45 * exact              # normalized match vs ANY attested reference
       + 0.30 * target_containment # any reference present, precision-scaled so
                                   # dumping candidates does not pay
       + 0.10 * orthography        # Cree-mark recall vs best-matching reference;
                                   # rewards no spurious diacritics when target is English
       + 0.10 * char_f1            # character F1 vs best-matching reference
       + 0.05 * length             # concise-answer band vs best-matching reference
```

Correctness channels carry 0.75 of the reward; similarity shaping caps at
0.25, so a wrong answer cannot score well by imitating surface features.
There is no affix reward channel. Channel names are unchanged from v0.1.x so
W&B reward ledgers stay comparable across runs.

## Datasets

Local JSONL (default), an HTTP(S) URL, or a Hugging Face Hub dataset:

```python
load_environment(dataset_path="hf://HarleyCooper/cree1865-watkins-dictionary-qa:rl_tasks")
```

`hf://org/name[:config]` selects a Hub dataset (and optional config);
`dataset_split` picks the split (default `train`).

## Prime Hub

Published as `harleycooper/cree1865-dictionary-qa` version `0.2.0`.

```bash
prime env install harleycooper/cree1865-dictionary-qa
```

## Local Smoke

```bash
uv pip install -e .
uv run vf-eval cree1865_dictionary_qa -n 5 -r 1
```

## Hosted Training Starter

```bash
prime train configs/rl/cree-smoke.toml --plain -y
```
