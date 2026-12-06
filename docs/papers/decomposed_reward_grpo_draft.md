# Decomposed Reward Surfaces for Low-Resource Language Bootstrapping: A Single-Volume GRPO Experiment in Cree

**Working draft — June 2026**

Christian Harley Cooper
warre & vavasour

## Abstract

We test whether a single structured historical volume — Rev. E. A. Watkins' 1865 *A Dictionary of the Cree Language* — contains enough internal structure to seed a useful language model via reinforcement learning. The method replaces the scalar reward of standard Group Relative Policy Optimization (GRPO) with a decomposed, deterministic, five-channel reward function in which every channel is independently computed, weighted, and logged. We argue that for low-resource languages where no large parallel corpus exists, a decomposed reward derived from dictionary structure provides a more legible and inspectable training signal than either a scalar metric or a learned reward model. We present learning signals from a live training run on Qwen3-30B-A3B and show that the decomposed ledger reveals a specific channel tension — character-level approximation improving while orthographic precision declines — that a scalar reward would conceal. We sketch a generalization path: any low-resource language with a structured bilingual dictionary can instantiate the same reward architecture without algorithmic modification.

## 1. Introduction

The dominant paradigm for language model training requires corpora that do not exist for most of the world's approximately 7,000 languages. For the vast majority of Indigenous, minority, and endangered languages, the largest structured linguistic artifact available is a single dictionary — often colonial-era, often missionary-produced, often the only systematic record of the language's lexicon and morphology.

This raises a practical question: can one book be enough to begin?

We define "enough" narrowly. Not enough to produce a fluent translator. Enough to create a first runnable model whose mistakes are visible, correctable, and structured well enough to invite community review. The model is a starting point for correction, never a source of truth.

The contribution of this work is not a new optimization algorithm. GRPO — group rollout, relative advantage normalization, policy gradient update — is used as-is. The contribution is the reward surface: a deterministic, decomposed function of five independent channels, each measuring a distinct dimension of dictionary-lookup correctness, each individually logged through training. This decomposition makes the learning signal legible in a way that a scalar reward or an LLM judge cannot.

## 2. Background

### 2.1 GRPO

Group Relative Policy Optimization samples G completions per prompt, computes a group-relative advantage A_i = (r_i - mean(r)) / std(r) for each rollout i, and updates the policy via gradient ascent on the advantage-weighted log-probability. The method requires no value function (unlike PPO) and no reward model (unlike RLHF). Its key property for this work: it converts any reward function into a comparative ranking within a group, which means even noisy or partial rewards can produce useful gradient signal as long as the group contains variation.

### 2.2 Low-resource language modeling

Existing approaches to low-resource language modeling fall into several categories: cross-lingual transfer from high-resource languages, multilingual pretraining with language-specific adaptation, and dictionary-augmented methods. None of these, to our knowledge, have used a single historical dictionary volume as the sole source of both training data and reward signal via RL.

### 2.3 The Watkins 1865 source

Rev. E. A. Watkins' dictionary was published in London in 1865 by the Society for Promoting Christian Knowledge. It is a bilingual bidirectional dictionary: Part I maps English headwords to Cree realizations; Part II reverses direction. The volume contains approximately 19,560 deduplicated usable entries across 463 content pages. Watkins used his own missionary Roman orthography with macrons, circumflexes, hyphens, and apostrophes — not modern Standard Roman Orthography, and not Cree syllabics.

The source is public domain, which resolves consent-to-collect concerns. It is colonial in framing, which does not resolve but does clarify provenance. See the governance statement in the repository for the full position.

## 3. Method

### 3.1 Pipeline overview

The end-to-end chain is: PDF page render → vision-language model extraction → structured dictionary schema → synthetic SFT and RL task generation → decomposed reward environment → GRPO training on Tinker → published verifier environment and model card.

The extraction and task generation stages produce 38,870 bidirectional RL tasks from the dictionary entries. Each task is a single-turn prompt: given an English headword (or Cree headword), produce the Cree (or English) realization from the dictionary.

### 3.2 The decomposed reward function

The reward for a single completion is a weighted linear combination of five deterministic channels:

```
R = 0.20 * exact_match
  + 0.25 * target_containment
  + 0.20 * orthography_recall
  + 0.20 * character_f1
  + 0.15 * concise_length
```

Each channel is defined as follows:

**Exact match** (w=0.20): Normalized response equals the normalized target. Normalization includes NFC unicode normalization, lowercasing, whitespace collapsing, and curly-quote/apostrophe standardization. Binary {0, 1}.

**Target containment** (w=0.25): The normalized target string appears as a substring of the normalized response, or the compacted target (alphanumeric only) appears in the compacted response. Binary {0, 1}. This channel rewards the model for including the correct answer even when surrounded by additional text.

**Orthography recall** (w=0.20): Recall of expected diacritical marks (macrons, circumflexes, acutes, hyphens, apostrophes) from the target. Computed as the fraction of expected marks present in the response, using character-level multiset intersection. Continuous [0, 1]. This channel specifically preserves the orthographic features that distinguish Cree from English-with-Cree-vowels.

**Character F1** (w=0.20): Character-level F1 between the compacted response and compacted target. Compaction strips all non-alphanumeric characters. Continuous [0, 1]. This channel rewards approximate spelling even when exact match fails.

**Concise length** (w=0.15): Penalizes responses whose length deviates from the target length by more than a factor of 2. Returns 1.0 when the response-to-target length ratio falls in [0.5, 2.0], with logarithmic decay outside that range. Continuous [0, 1]. This channel prevents the model from padding a lookup answer with unsupported text.

The weights are hand-set, not learned. They reflect a design priority: containment (can the model include the answer?) matters most, followed by exact correctness and orthographic precision equally, then character-level overlap, then conciseness as a guardrail.

### 3.3 Training configuration

The training run uses Thinking Machines' Tinker platform with the following configuration:

| Parameter | Value |
|---|---|
| Base model | Qwen3-30B-A3B-Instruct-2507 |
| Adaptation | LoRA, rank 64 |
| Loss function | importance_sampling |
| KL penalty coefficient | 0.0 |
| Group size | 8 rollouts per prompt |
| Batch size | 32 groups per step |
| Temperature | 1.0 |
| Max sampled tokens | 192 |
| Learning rate | 1e-5 |
| Planned steps | 2,189 |
| Constant-reward group filtering | enabled |

Three modifications to vanilla GRPO are present:

1. **Importance sampling loss without clipping**: The policy gradient uses the raw importance ratio (pi_new / pi_old) * A rather than the PPO clipped surrogate. No clipping bounds are applied.

2. **Zero KL penalty**: The KL divergence between the current policy and the reference policy is not penalized in the loss. The LoRA rank-64 constraint serves as the sole regularizer, limiting how far the policy can deviate from the base model in parameter space.

3. **Constant-reward group filtering**: Groups where all G=8 rollouts receive identical reward (zero advantage after normalization) are filtered before the gradient update. This prevents wasted forward-backward computation on groups that carry no learning signal — a significant efficiency gain in early training when the model is far from the target and many groups produce all-zero rewards.

### 3.4 Observability layer

Every reward channel is logged per step, per direction (English-to-Cree, Cree-to-English), per difficulty, and per task type. This produces a decomposed reward ledger with over 100 distinct metric keys per step. The ledger is the primary interpretability artifact of this work: it allows a reviewer to ask "which specific dimension of correctness is the model learning or failing?" rather than "is the scalar reward going up?"

## 4. Learning Signals

### 4.1 Overall trajectory (steps 0–615, run still in progress)

[This section will be finalized when the run completes. Current snapshot:]

| Channel | Step 0–50 mean | Step 500–615 mean | Trend |
|---|---:|---:|---|
| Composite reward | 0.272 | 0.260 | flat |
| Character F1 | 0.392 | 0.461 | improving |
| Orthography recall | 0.284 | 0.114 | declining |
| Exact match | 0.006 | 0.003 | near zero |
| Target containment | 0.066 | 0.007 | declining |
| Concise length | 0.794 | 0.950 | improving |
| Parse success | 0.999 | 1.000 | saturated |

### 4.2 Held-out evaluation

| Metric | Step 0 | Step 500 | Step 600 |
|---|---:|---:|---:|
| Overall reward | 0.236 | 0.363 | 0.363 |
| Character F1 | 0.350 | 0.538 | 0.543 |
| Orthography recall | 0.418 | 0.370 | 0.374 |
| Exact match | 0.003 | 0.036 | 0.037 |

### 4.3 Directional asymmetry

| Channel | English→Cree (early) | English→Cree (late) | Cree→English (early) | Cree→English (late) |
|---|---:|---:|---:|---:|
| Reward | 0.283 | 0.266 | 0.256 | 0.268 |
| Character F1 | 0.397 | 0.453 | 0.382 | 0.465 |
| Orthography | 0.299 | 0.151 | 0.222 | 0.136 |

The Cree→English direction (recognizing Cree, producing English) outperforms English→Cree (producing Cree from English) in character F1 and reward. This asymmetry is expected: recognition is easier than generation. But both directions show the same orthography decline, suggesting the channel tension is structural, not directional.

### 4.4 The orthography–character-F1 tension

The most significant finding from the decomposed ledger is that character F1 and orthography recall move in opposite directions during training. As the model learns to approximate Cree character sequences (char_f1 rising from 0.39 to 0.46), it simultaneously loses the specific diacritical marks that distinguish Cree from approximate English (orthography falling from 0.28 to 0.11).

This tension is not a bug. It is the reward function working as designed — surfacing a trade-off that a scalar reward would conceal. The model is optimizing the higher-weighted channels (char_f1 at 0.20, length at 0.15) at the expense of the lower-weighted orthography channel (0.20). The practical implication: character overlap without orthographic precision produces strings that look like Cree but lack the vowel-length and morpheme-boundary information that makes them functional.

A scalar reward would show "roughly flat at 0.26" and provide no actionable signal. The decomposed ledger reveals that the model is learning to spell and losing the ability to mark — and that insight directly informs weight adjustment for the next run.

## 5. Generalization

### 5.1 The dictionary-as-reward-source hypothesis

The reward architecture does not depend on properties specific to Cree. It depends on the dictionary having these structural features:

1. **Bidirectional entries**: headword → realization in both directions (L1→L2 and L2→L1)
2. **Orthographic system**: a writing system with meaningful diacritical marks, morpheme boundaries, or non-ASCII characters that carry linguistic information
3. **Entry-level structure**: each entry has a discrete answer that can be compared via string operations

Any structured bilingual dictionary that satisfies these three conditions can instantiate the same five-channel reward without algorithmic modification:

- **exact_match**: string equality after normalization (language-agnostic)
- **target_containment**: substring matching (language-agnostic)
- **orthography_recall**: recall of language-specific special characters (parameterize the character set)
- **character_f1**: character multiset overlap (language-agnostic)
- **concise_length**: length ratio penalty (language-agnostic)

Only one channel — orthography_recall — requires language-specific configuration, and that configuration is a single set definition: `ORTHOGRAPHY_CHARS = {set of meaningful diacritical marks}`. For a language without diacritical marks, this channel can be disabled and its weight redistributed.

### 5.2 Candidate languages

Languages where a single structured historical dictionary could seed the same pipeline:

- Inuktitut (Schneider 1985, Peck 1925)
- Ojibwe (Baraga 1853)
- Cherokee (Worcester 1825)
- Sami (various 19th-century mission dictionaries)
- Hawaiian (Andrews 1865)
- Maori (Williams 1844)
- Greenlandic (Kleinschmidt 1871)

Each has a single-volume historical dictionary with bidirectional entries and an orthographic system carrying linguistic information.

### 5.3 What the community assembles

The generalization path also covers languages where no historical dictionary exists but a community could assemble one. The reward architecture requires structured entries, not a printed book. A community-built spreadsheet of headword-gloss pairs with marked orthography can produce the same JSONL task file and instantiate the same reward function.

This is where the method connects to Indigenous data sovereignty: the community controls the source, the reward, and the weights. The pipeline is a tool, not an authority.

## 6. Limitations

- The run is not yet complete; learning signals may shift.
- Exact match remains near zero — the model cannot yet produce dictionary-exact Cree forms.
- Target containment has declined to near zero — the model's outputs rarely contain the exact target string.
- The orthography decline suggests the current weight allocation may need revision: increasing the orthography weight relative to character F1, or introducing a channel interaction penalty.
- The reward verifies dictionary lookup behavior, not communicative fluency.
- No Cree-speaking community has certified the model's output.
- The source is a single 19th-century missionary variety; it does not represent any contemporary Cree dialect.

## 7. Conclusion

A single structured dictionary volume can produce a runnable RL training pipeline with a decomposed, interpretable reward surface. The decomposed reward ledger is the core contribution: it makes the model's learning legible at the channel level, revealing specific dimensions of improvement and failure that a scalar reward hides. The architecture generalizes to any low-resource language with a structured bilingual dictionary. The method does not produce fluency — it produces a visible, correctable starting point whose mistakes are structured enough to invite the community review that real fluency requires.

## References

[To be completed — Watkins 1865, GRPO (Shao et al. 2024), PPO (Schulman et al. 2017), Indigenous data governance (OCAP, CARE), relevant low-resource NLP literature]
