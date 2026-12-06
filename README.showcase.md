<!-- ╔══════════════════════════════════════════════════════════════════════╗
     ║  CREE1865 · README                                                     ║
     ╚══════════════════════════════════════════════════════════════════════╝ -->

<div align="center">

<img src="docs/source_dossier/cree_dictionary_hero_banner.png" alt="Cree1865 — one 1865 Cree dictionary, rebuilt as a training loop" width="100%">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:1a2a6c,50:b21f1f,100:c9962b&height=150&section=header&text=Cree1865&fontSize=74&fontColor=ffffff&fontAlignY=40&desc=Can%20one%201865%20dictionary%20bootstrap%20a%20living-language%20model%3F&descSize=17&descAlignY=63" width="100%">

<a href="#the-thesis">
  <img src="https://readme-typing-svg.demolab.com?font=Georgia&size=21&duration=3800&pause=900&color=B21F1F&center=true&vCenter=true&multiline=true&width=920&height=110&lines=One+historical+volume.+One+model.+One+community+to+finish+it.;Watkins+1865+becomes+executable+supervision.;A+decomposed+reward+ledger%2C+visible+the+whole+way+down.">
</a>

<br>

<img src="https://img.shields.io/badge/Source-Watkins%201865-b21f1f?style=for-the-badge&logo=bookstack&logoColor=white">
<img src="https://img.shields.io/badge/Base-Qwen3.5--4B-1a2a6c?style=for-the-badge&logo=qwen&logoColor=white">
<img src="https://img.shields.io/badge/Method-GRPO%20%C2%B7%20LoRA-000000?style=for-the-badge">
<img src="https://img.shields.io/badge/Language-crk%20%C2%B7%20en-c9962b?style=for-the-badge&logoColor=black">
<br>
<img src="https://img.shields.io/badge/Run-hda2wqhl%20%C2%B7%20800%20steps-2e7d32?style=for-the-badge&logo=weightsandbiases&logoColor=white">
<img src="https://img.shields.io/badge/Lineage-Dakota1890%E2%86%92Cree1865-7b1fa2?style=for-the-badge">
<img src="https://img.shields.io/badge/Stage-Trained%20%C2%B7%20Community%20loop%20next-orange?style=for-the-badge">

<br><br>

<b>
<a href="#the-thesis">Thesis</a> &nbsp;&#8226;&nbsp;
<a href="#why-synthetic-qa-can-still-teach-something">Synthetic Q&amp;A</a> &nbsp;&#8226;&nbsp;
<a href="#the-source-watkins-1865">Source</a> &nbsp;&#8226;&nbsp;
<a href="#pipeline">Pipeline</a> &nbsp;&#8226;&nbsp;
<a href="#extraction-snapshot">Extraction</a> &nbsp;&#8226;&nbsp;
<a href="#reward-function">Reward</a> &nbsp;&#8226;&nbsp;
<a href="#training-run">Training</a> &nbsp;&#8226;&nbsp;
<a href="#roadmap">Roadmap</a>
</b>

</div>

---

## The Thesis

> **Cree1865 is a hypothesis test: can one historical language volume be enough to build, train, publish, and improve a working low-resource language model?**[^single-volume]

Cree1865 is the second public model artifact in this research line after the
Dakota1890 experiment.[^published-artifact] It adapts the same basic idea to a
new language and a new source: Rev. E. A. Watkins' 1865 *A Dictionary of the
Cree Language*. The claim is deliberately narrow but ambitious: a single
structured volume can create enough initial training surface for a LoRA adapter
and a modified GRPO reward loop to become useful enough for community review,
correction, and second-stage training.[^lora][^grpo]

This is not a claim that the current model is fluent Cree. It is a claim that
the full pipeline now exists: source extraction, synthetic question-answer
generation, deterministic reward design, Tinker training, a published Prime
Verifier environment, and a Hugging Face model card. The hard test remains
local and human: can the relevant Cree-speaking community judge, correct, and
make the model fluent by its own standards?[^community-test]

## Published Artifacts

| Artifact | Status |
|---|---|
| GitHub repository | `HarleyCoops/Cree1865` |
| Hugging Face model card | [`HarleyCooper/Cree1865`](https://huggingface.co/HarleyCooper/Cree1865) |
| Prime Verifier environment | `harleycooper/cree1865-dictionary-qa` v0.1.2 |
| W&B training run | [`hda2wqhl`](https://wandb.ai/christian-cooper-us/thinking-machines-qwen3-30b/runs/hda2wqhl) &mdash; `cree1865-synthetic-expansion-v1` |
| Tinker session | `9d734fdb-7851-5f2f-9949-e9e574eb9a55` |

### At a glance

<div align="center">

| | | | | |
|:--:|:--:|:--:|:--:|:--:|
| **1** | **463** | **19,560** | **38,870** | **800** |
| source volume | pages extracted | usable entries | RL tasks | training steps |
| **Watkins 1865** | **Qwen3-30B-A3B** | **LoRA** | **deterministic** | **community** |
| public-domain source | base model | adapter method | reward, no LLM judge | second stage next |

</div>

---

## Why Synthetic Q&A Can Still Teach Something

The first objection is the right one: *how can a model learn a living language
from synthetic data?* It cannot learn the whole language from synthetic data.
That is not the claim.

The point of the synthetic question-answer stage is to artificially create
surface area: many small views of the relationships already present in the
source text. A dictionary entry is not just a word pair. It contains direction,
orthography, glosses, examples, variants, usage notes, and implied contrasts.
The Q&A generator turns those relationships into thousands of trainable
prompts.[^synthetic-surface]

In this setup, synthetic data is a bootstrap layer. It moves the base model
closer to the target language space, close enough that a small LoRA update can
specialize behavior without retraining the full model. Then the community loop
does the part synthetic data cannot do: fluent speakers correct the model's
wrong answers, add context, and supply the living judgments that are absent
from the old book.[^correction-loop]

The intended second training stage is not simply "right answer / wrong answer."
The correction record should preserve three things:

1. The prompt the model saw.
2. The model's flawed answer.
3. The speaker's correction, ideally with explanation, context, usage, or story.

That triplet is more valuable than a flat replacement answer because it teaches
the model what kind of mistake it made. A bare correction says "say this
instead." A narrative correction says why the first answer failed.

## How Q&A Pairs Work Inside RL Training

In the RL stage, a synthetic Q&A pair is not treated as a final truth object to
memorize. It is treated as a prompt that can produce many candidate answers.
For each prompt, the policy samples answer variations, sometimes called
rollouts. The Cree environment then scores those variations against explicit
rules: exact answer, answer containment, orthography preservation, character
F1, and concise length.[^qa-rl]

That means the training run is not simply "show the model a synthetic question
and copy the synthetic answer." It is closer to throwing synthetic 1865 dialogue
against a rule surface and asking which outputs survive. The model gets better
when its sampled outputs satisfy more of the verifier, and the reward ledger
shows which rule channels are improving or failing.

This also creates room for recursive expansion. A short dictionary lookup can
be turned into longer prompts, reverse-direction prompts, contrastive prompts,
orthography-sensitive prompts, and multi-clue prompts. The system can then
sample longer answers and score them against the same source-bounded rules. In
that sense the training surface is combinatorially large, though not literally
infinite and not free to invent beyond the source and verifier.[^recursive-expansion]

The community-in-the-loop phase begins after this archival and synthetic surface
has been pushed as far as the rules can honestly take it. At that point, fluent
speakers are not merely annotators for someone else's model. The intended end
state is that the community has its own correction data, its own adapter
weights, and authority over what counts as better language behavior. Language is
not just content; it is a core part of human identity, memory, and sovereignty.[^language-sovereignty]

## The Source: Watkins 1865

Watkins 1865 is a bilingual dictionary printed under missionary and colonial
conditions. That matters. It is valuable because it preserves a large structured
record of Cree forms, but it is not neutral, complete, or community-authoritative
on its own.[^watkins]

| Part | Direction | Printed pages | Local PDF pages | Current state |
|---|---|---:|---:|---|
| Front matter | pronunciation key and notes | i-xx | 1-28 | reference only |
| Part I | English to Cree | 1-183 | 29-210 | extracted |
| Part II | Cree to English | 184-end | 212-end | extracted |

Local source files:

- `CreeDictionary.pdf`
- `sources/CreeDictionary_1865_cihm_41985_complete.pdf`
- Internet Archive identifier: `cihm_41985`

<div align="center">
<img src="docs/source_dossier/cree_dictionary_storyboard.png" alt="From the 1865 original to the 1938 revised companion" width="100%">
<br><em>One physical book, two lexical surfaces: Part I (English to Cree) and Part II (Cree to English), plus the 1938 revised companion that descends from it.</em>
</div>

<table>
<tr>
<td width="50%" valign="top" align="center">
<img src="docs/source_dossier/screens/local_page_029-029.png" alt="Watkins 1865 dictionary page" width="330">
<br><em>Part I, page 1 (local PDF page 29):<br>English headword to Cree realization.</em>
</td>
<td width="50%" valign="top" align="center">
<img src="docs/source_dossier/cree1865_structure_proof.png" alt="Two-part page-boundary proof" width="360">
<br><em>Boundary proof: the same volume exposes<br>two different entry layouts to the extractor.</em>
</td>
</tr>
</table>

## Pipeline

```mermaid
flowchart TD
    A["Watkins 1865 dictionary"] --> B["PDF page render"]
    B --> C["VLM extraction"]
    C --> D["Structured dictionary schema"]
    D --> E["Synthetic Q&A prompt bank"]
    D --> F["Dictionary and orthography rules"]
    E --> G["Rollouts<br/>many answer variations"]
    F --> H["Environment scoring"]
    G --> H
    H --> I["Modified GRPO update"]
    I --> J["Prime Verifier environment"]
    I --> K["Hugging Face model card"]
    I --> L["Recursive synthetic expansion"]
    L --> E
    K --> M["Community correction loop"]
    M --> N["Community-owned correction data and weights"]
    N --> O["Second-stage correction training"]

    classDef src fill:#1a2a6c,stroke:#0d1430,color:#fff;
    classDef proc fill:#f5f0e1,stroke:#b8a878,color:#222;
    classDef score fill:#c9962b,stroke:#7a5a12,color:#222;
    classDef pub fill:#2e7d32,stroke:#1b4d1f,color:#fff;
    classDef comm fill:#b21f1f,stroke:#6d1212,color:#fff;
    class A src;
    class B,C,D,E,F,L proc;
    class G,H,I score;
    class J,K pub;
    class M,N,O comm;
```

The key engineering move is that the source becomes executable supervision. The
system does not need a large parallel corpus to begin. It needs a source with
enough internal structure to generate tasks and a reward function that makes
mistakes visible.

## Extraction Snapshot

Confirmed from the full local build on 2026-06-24:

| Measure | Count |
|---|---:|
| Extracted page JSON files | 463 |
| Raw entries | 19,607 |
| Deduplicated usable entries | 19,560 |
| Multi-variant entries | 4,049 |
| SFT train / validation records | 18,463 / 972 |
| RL task records | 38,870 |
| English to Cree RL tasks | 19,435 |
| Cree to English RL tasks | 19,435 |

Dataset root:

```text
data/cree_goal_run_20260624_full_dictionary/
```

Main RL task file:

```text
data/cree_goal_run_20260624_full_dictionary/training_datasets/rl_tasks_all.jsonl
```

The generated data is ignored by git because it is large. The extraction and
dataset-building code is tracked so the artifacts can be regenerated.

## Reward Function

The Cree verifier is intentionally not the Dakota verifier. It is a
Cree-specific dictionary lookup environment, published to Prime as:

```text
harleycooper/cree1865-dictionary-qa
```

The current reward surface (environment v0.2.0) is deterministic, does not use
an LLM judge, and is correctness-gated against a multi-reference answer key:

```python
reward = (
    0.45 * exact_match +          # matches ANY attested reference
    0.30 * target_containment +   # any reference present, precision-scaled
    0.10 * orthography_recall +
    0.10 * character_f1 +
    0.05 * concise_length
)
```

| Channel | Weight | What it checks |
|---|---:|---|
| Exact match | 0.45 | Normalized response equals ANY attested Watkins-derived reference |
| Target containment | 0.30 | An attested reference appears in the response; credit decays if buried in padding |
| Orthography recall | 0.10 | Cree marks preserved vs the best-matching reference; no hallucinated diacritics on English targets |
| Character F1 | 0.10 | Spelling-level overlap for near misses, vs the best-matching reference |
| Concise length | 0.05 | The model does not pad a lookup answer with unsupported text |

This matters for interpretability. If the model fails, the failure is not just
"bad answer." It can fail because it missed the target, lost the orthography,
drifted into a long hallucinated explanation, or preserved characters without
getting the answer right. Those failures can be counted, inspected, and shown to
linguists and community reviewers.[^interpretability]

## Training Run

| Field | Value |
|---|---|
| Base model | `Qwen/Qwen3-30B-A3B-Instruct-2507` |
| Method | GRPO (grouped rollout RL) with the deterministic **Cree** reward ledger |
| Rubric | `cree` |
| Steps | 800 |
| Batch size / group size | 16 / 8 |
| Max sampled tokens | 256 |
| Temperature | 0.9 |
| Learning rate | `4e-5` |
| LoRA rank | 32 |
| Task set | `rl_tasks_synthetic_expanded_balanced.jsonl` |
| W&B run | [`hda2wqhl`](https://wandb.ai/christian-cooper-us/thinking-machines-qwen3-30b/runs/hda2wqhl) &mdash; `cree1865-synthetic-expansion-v1` |
| Tinker session | `9d734fdb-7851-5f2f-9949-e9e574eb9a55` |

The run proves that the full-dictionary training path can execute end to end
under the Cree verifier. It does not prove that the resulting model is fluent or
community-ready.

### Reward ledger (run `hda2wqhl`)

The reward ledger was logged live to W&B for all 800 steps and pulled directly
from the run for these charts. Every channel here is a **Cree** rubric channel —
the same reward documented above — so the telemetry and the design match. The
value of a decomposed ledger is that the story is not a single number: each
channel can be read on its own.

<div align="center">
<img src="docs/wandb_cree/cree_full_run_dashboard.png" alt="Cree1865 Cree-rubric reward ledger dashboard from run hda2wqhl" width="100%">
</div>

What the curves actually show:

- **Composite reward rises** from about `0.15` to a smoothed `~0.30` band — real
  upward movement across the run, though noisy.
- **Concise length is the strongest channel**, climbing to roughly `0.95` and
  holding. It is the largest weighted contribution at the end of training.
- **Character F1 and orthography recall both contribute**, moving in the `0.30`
  to `0.45` range — this is where orthographic learning is visible.
- **Exact match and target containment stay near `0.0`.** For short answer-only
  lookups this is the honest ceiling on composite reward and the clearest target
  for the next iteration, not a broken reward.
- **Policy entropy converges**, peaking early then settling to about `0.1` to
  `0.2` — the policy committing to a narrow answer style.

<table>
<tr>
<td width="50%" align="center">
<img src="docs/wandb_cree/cree_reward_progression.png" alt="Composite reward progression" width="100%">
<br><em>Composite reward, raw and smoothed.</em>
</td>
<td width="50%" align="center">
<img src="docs/wandb_cree/cree_reward_components.png" alt="Cree reward channels over training" width="100%">
<br><em>Each Cree reward channel, tracked independently.</em>
</td>
</tr>
</table>

> **On reproducibility.** `tinker_train.py` defaults to `--rubric-name dakota`,
> so scoring a Cree run requires passing `--rubric-name cree` explicitly. This
> run was launched with the Cree rubric, which is why the ledger channels above
> match the [Reward Function](#reward-function) exactly.

## The Core Test Still Ahead

The real test is not a benchmark score. The real test is whether people with
living authority over the language can use the model, correct it, and make it
better.

For Cree1865, that means asking:

- Can modern Cree speakers recognize useful structure in a model bootstrapped
  from the Watkins dictionary?
- Can the model's errors be corrected quickly enough to justify the method?
- Do narrative corrections create a better second LoRA dataset than flat answer
  replacement?
- Does the method transfer to other low-resource languages with only one strong
  historical source?
- Can geographic and historical source work, such as Dawson-style map alignment,
  help connect archival language artifacts to the communities best positioned
  to judge them?[^dawson]

The strongest version of the hypothesis is global: a trained linguist,
community partner, or academic team should be able to take a single structured
source volume from any low-resource language, produce a first model, expose its
mistakes, collect local corrections, and iterate.

That is still a hypothesis, not a conclusion.

## Why This Is Also an Interpretability Project

Cree1865 is not only about translation. It is about whether a low-resource
language model can be made legible while it learns.

The broader speculative question is whether language models expose something
about how human languages share a common cognitive substrate while expressing
different cultural and environmental histories. In that framing, a language is
not merely a code for English meanings. It is a way of organizing attention:
what distinctions matter, what relationships are lexicalized, what forms become
natural because a community repeatedly needed them.[^cognitive-substrate]

That is why the reward function should stay visible. A hidden scalar reward
would make the system harder to trust. A decomposed reward ledger lets reviewers
ask concrete questions:

- Is the model learning orthography or only memorizing fragments?
- Does it get one direction right but fail the reverse direction?
- Are failures clustered around old source spellings?
- Do community corrections shift the same error channels that the verifier
  identifies?

## Current Limitations

- The source is a missionary-era dictionary with colonial framing.
- The extraction may preserve scan errors, source errors, and VLM mistakes.
- Many tasks are dictionary lookups, not natural conversation.
- The current reward verifies lookup behavior, not full communicative fluency.
- The Hugging Face repository currently publishes the model card; deployable
  adapter packaging remains part of the publication path.[^published-artifact]
- No community has certified the model as fluent, authoritative, or safe for
  language instruction.

## How to Use the Published Verifier

Install the Prime environment:

```bash
prime env install harleycooper/cree1865-dictionary-qa
```

Run the local package smoke path:

```bash
cd environments/cree1865_dictionary_qa
uv pip install -e .
uv run vf-eval cree1865_dictionary_qa -n 5 -r 1
```

Target adapter interface once adapter files are published:

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

base = "Qwen/Qwen3-30B-A3B-Instruct-2507"
adapter = "HarleyCooper/Cree1865"

model = AutoModelForCausalLM.from_pretrained(base, device_map="auto", trust_remote_code=True)
tok = AutoTokenizer.from_pretrained(base)
model = PeftModel.from_pretrained(model, adapter)
```

## Roadmap

| Stage | Status |
|---|---|
| Source secured and bounded | done |
| Full dictionary extraction | done |
| SFT and RL task generation | done |
| Cree-specific Prime Verifier | done |
| 800-step Cree-rubric Tinker run | done |
| Hugging Face model card | done |
| Adapter packaging on Hugging Face | planned |
| Community correction interface | planned |
| Second-stage correction LoRA training | planned |
| Community fluency evaluation | planned |

<div align="center">
<img src="https://geps.dev/progress/60?dangerColor=b21f1f&warningColor=c9962b&successColor=2e7d32" alt="overall progress">
<br><em>Build and training stages complete. The community-in-the-loop stages, which are the actual test, are ahead.</em>
</div>

## Citation

```bibtex
@misc{cree1865,
  title        = {Cree1865: A Single-Volume GRPO Experiment for Cree Language Modeling},
  author       = {Cooper, Christian Harley},
  year         = {2026},
  howpublished = {\url{https://github.com/HarleyCoops/Cree1865}},
  note         = {Source: Watkins, E. A. (1865). A Dictionary of the Cree Language.
                  London. Internet Archive: cihm\_41985.}
}
```

## Footnotes

[^single-volume]: "Enough" means enough to create a first runnable model and correction loop, not enough to replace fluent speakers or contemporary community authority.

[^published-artifact]: "Published model artifact" refers to the public Hugging Face repository and model card for `HarleyCooper/Cree1865`, plus the Prime Verifier environment and Tinker weight references recorded in this repo. The Hugging Face repo currently contains the card metadata; final adapter packaging remains a roadmap item.

[^lora]: LoRA, or Low-Rank Adaptation, trains a small set of adapter weights instead of updating every parameter in the base model. That makes repeated retraining practical when new correction data arrives.

[^grpo]: GRPO means Group Relative Policy Optimization. In this project, the important property is not the acronym but the reward design: multiple sampled answers can be compared against deterministic dictionary-derived checks.

[^community-test]: Community validation is not a courtesy step after the technical work. It is the actual evaluation target. A language model that cannot be corrected and judged by speakers has not passed the test.

[^synthetic-surface]: Synthetic Q&A pairs are not treated as community speech. They are a way to expose relationships already present in the archival source so the model has enough supervised surface to begin adapting.

[^correction-loop]: The correction-loop idea is modeled as prompt, flawed answer, and narrative correction. The narrative part is essential because it can carry usage, register, humor, context, and cultural judgment that a dictionary lookup cannot contain.

[^qa-rl]: In this README, "rollout" means one sampled model answer to a prompt during RL training. Grouped rollouts let the reward function compare multiple answer attempts for the same underlying question.

[^recursive-expansion]: "Near infinite" here means practically expandable through combinations of source entries, directions, prompt styles, answer lengths, and rule checks. It does not mean the system can create unlimited reliable language data without source constraints or human review.

[^language-sovereignty]: The technical goal is not to centralize authority over a language in a model repository. It is to make a first model that a community can inspect, correct, govern, and, where desired, retrain into community-held weights.

[^watkins]: Watkins, E. A. (1865). *A Dictionary of the Cree Language, as Spoken by the Indians of the Hudson's Bay Territories.* London: Society for Promoting Christian Knowledge. Internet Archive identifier: `cihm_41985`.

[^interpretability]: Interpretability here is practical rather than mystical: every reward channel is named, logged, and inspectable, so failures can be attributed to specific behavior instead of hidden behind a single score.

[^dawson]: Dawson-style map alignment is a parallel research path for connecting historical sources to geography. It does not by itself establish contemporary identity, permission, or authority; it helps formulate better local questions.

[^cognitive-substrate]: This is a research hypothesis, not an empirical conclusion from Cree1865. The careful version is that language technologies may help compare how different languages encode attention, relation, environment, and social practice when the reward surface is explicit enough to inspect.

---

<div align="center">

**One book. One model. One community to finish it.**

Code: Apache-2.0 &nbsp;&#8226;&nbsp; Watkins 1865 text: Public Domain &nbsp;&#8226;&nbsp; Method: Dakota1890 &#8594; Cree1865

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:c9962b,50:b21f1f,100:1a2a6c&height=110&section=footer&reversal=true" width="100%">

</div>
