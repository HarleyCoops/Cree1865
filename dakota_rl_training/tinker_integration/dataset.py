from __future__ import annotations

import math
import random
from typing import Any, Callable, Sequence

import chz
from datasets import Dataset
from dakota_grammar_translation.environment import (
    DEFAULT_SYSTEM_PROMPT,
    DatasetBundle,
    build_dataset_bundle,
)
from tinker_cookbook import model_info, renderers
from tinker_cookbook.rl.types import EnvGroupBuilder, RLDataset, RLDatasetBuilder
from tinker_cookbook.tokenizer_utils import Tokenizer, get_tokenizer

from .types import DakotaGrammarExample
from .env import DakotaTinkerEnv

CREE_LOOKUP_TASK_TYPES = frozenset({"word_translation", "reverse_translation"})
CREE_GRAMMAR_BANNED_TASK_TYPES = CREE_LOOKUP_TASK_TYPES


class DakotaGrammarEnvGroupBuilder(EnvGroupBuilder):
    """EnvGroupBuilder that produces Dakota grammar environments."""

    def __init__(
        self,
        example: DakotaGrammarExample,
        renderer: renderers.Renderer,
        system_prompt: str,
        group_size: int,
        rubric_factory: Callable[[], Any] | None = None,
        rubric_name: str = "dakota",
    ):
        self.example = example
        self.renderer = renderer
        self.system_prompt = system_prompt
        self.group_size = group_size
        self.rubric_factory = rubric_factory
        self.rubric_name = rubric_name

    async def make_envs(self):
        return [
            DakotaTinkerEnv(
                example=self.example,
                renderer=self.renderer,
                system_prompt=self.system_prompt,
                rubric_factory=self.rubric_factory,
            )
            for _ in range(self.group_size)
        ]

    async def compute_group_rewards(self, trajectory_group, env_group):
        # Use per-step rewards only; ledger already captures decomposition.
        return [(0.0, {}) for _ in trajectory_group]

    def logging_tags(self) -> list[str]:
        tags = [
            self.rubric_name,
            f"difficulty/{self.example.difficulty}",
            f"task/{self.example.task}",
        ]
        if self.rubric_name in {"cree", "cree_grammar", "cree_fluency"}:
            tags.extend(_cree_direction_tags(self.example))
        return tags


class DakotaGrammarDataset(RLDataset):
    def __init__(
        self,
        examples: Sequence[DakotaGrammarExample],
        batch_size: int,
        group_size: int,
        renderer: renderers.Renderer,
        system_prompt: str,
        rubric_factory: Callable[[], Any] | None = None,
        rubric_name: str = "dakota",
        shuffle: bool = True,
        seed: int = 0,
        repeat_batches: int = 0,
    ):
        if not examples:
            raise ValueError("DakotaGrammarDataset requires at least one example.")
        if repeat_batches < 0:
            raise ValueError("repeat_batches must be non-negative.")
        self.examples = list(examples)
        if shuffle:
            random.Random(seed).shuffle(self.examples)
        self.batch_size = batch_size
        self.group_size = group_size
        self.renderer = renderer
        self.system_prompt = system_prompt
        self.rubric_factory = rubric_factory
        self.rubric_name = rubric_name
        self.repeat_batches = repeat_batches

    def __len__(self) -> int:
        if self.repeat_batches > 0:
            return self.repeat_batches
        return math.ceil(len(self.examples) / self.batch_size)

    def get_batch(self, index: int) -> Sequence[EnvGroupBuilder]:
        if self.repeat_batches > 0:
            start = index * self.batch_size
            batch = [
                self.examples[(start + offset) % len(self.examples)]
                for offset in range(self.batch_size)
            ]
        else:
            start = index * self.batch_size
            end = min(start + self.batch_size, len(self.examples))
            batch = self.examples[start:end]
        return [
            DakotaGrammarEnvGroupBuilder(
                example=example,
                renderer=self.renderer,
                system_prompt=self.system_prompt,
                group_size=self.group_size,
                rubric_factory=self.rubric_factory,
                rubric_name=self.rubric_name,
            )
            for example in batch
        ]


def _cree_direction_tags(example: DakotaGrammarExample) -> list[str]:
    task_type = str(example.info.get("task_type") or example.task).lower()
    if task_type == "word_translation":
        return ["language/cree", "direction/english_to_cree", "target/cree"]
    if task_type == "reverse_translation":
        return ["language/cree", "direction/cree_to_english", "target/english"]
    if task_type == "dictionary_grounded_fluency":
        fluency_task = str(example.info.get("fluency_task") or "composition").lower()
        return [
            "language/cree",
            "objective/dictionary_grounded_fluency",
            f"fluency_task/{fluency_task}",
            "target/cree",
        ]
    return ["language/cree", "objective/grammar_rules", f"grammar_task/{task_type}", "target/grammar"]


def _dataset_to_examples(
    dataset: Dataset | None,
    banned_task_types: frozenset[str] | None = None,
) -> list[DakotaGrammarExample]:
    if dataset is None:
        return []
    rows = dataset.to_list()
    examples: list[DakotaGrammarExample] = []
    banned_counts: dict[str, int] = {}
    for idx, row in enumerate(rows):
        info = dict(row.get("info") or {})
        prompt = row.get("question") or row.get("prompt") or ""
        answer = row.get("answer") or ""
        task = row.get("task") or info.get("task_type") or "default"
        task_normalized = str(task).lower()
        if banned_task_types and task_normalized in banned_task_types:
            banned_counts[task_normalized] = banned_counts.get(task_normalized, 0) + 1
            continue
        example_id = row.get("id") or row.get("task_id") or f"dakota_{idx:05d}"
        examples.append(
            DakotaGrammarExample(
                example_id=example_id,
                prompt=prompt,
                answer=answer,
                info=info,
                task=task,
            )
        )
    if banned_counts:
        raise ValueError(f"Cree grammar dataset refuses lookup task types: {banned_counts}")
    return examples


def _get_renderer(model_name: str, renderer_name: str | None = None) -> renderers.Renderer:
    tokenizer: Tokenizer = get_tokenizer(model_name)
    if renderer_name is None:
        renderer_name = model_info.get_recommended_renderer_name(model_name)
    return renderers.get_renderer(renderer_name, tokenizer=tokenizer)


def _get_rubric_factory(rubric_name: str) -> Callable[[], Any] | None:
    normalized = rubric_name.strip().lower()
    if normalized == "dakota":
        return None
    if normalized == "cree":
        from .cree import create_cree_rubric

        return create_cree_rubric
    if normalized == "cree_grammar":
        from .cree import create_cree_grammar_rubric

        return create_cree_grammar_rubric
    if normalized == "cree_fluency":
        from .cree import create_cree_fluency_rubric

        return create_cree_fluency_rubric
    raise ValueError(f"Unsupported rubric name: {rubric_name}")


def _get_default_system_prompt(rubric_name: str) -> str:
    normalized = rubric_name.strip().lower()
    if normalized == "cree":
        from .cree import CREE_DEFAULT_SYSTEM_PROMPT

        return CREE_DEFAULT_SYSTEM_PROMPT
    if normalized == "cree_grammar":
        from .cree import CREE_GRAMMAR_SYSTEM_PROMPT

        return CREE_GRAMMAR_SYSTEM_PROMPT
    if normalized == "cree_fluency":
        from .cree import CREE_FLUENCY_SYSTEM_PROMPT

        return CREE_FLUENCY_SYSTEM_PROMPT
    return DEFAULT_SYSTEM_PROMPT


@chz.chz
class DakotaGrammarDatasetBuilder(RLDatasetBuilder):
    """Build train/eval datasets for Dakota RL on Tinker."""

    model_name: str
    batch_size: int
    group_size: int
    dataset_path: str | None = None
    eval_path: str | None = None
    renderer_name: str | None = None
    max_examples: int = -1
    eval_examples: int = -1
    eval_fraction: float = 0.1
    system_prompt: str | None = None
    shuffle: bool = True
    seed: int = 0
    difficulty_filter: Sequence[str] | None = None
    task_filter: Sequence[str] | None = None
    include_hints: bool = True
    eval_group_size: int = 1
    rubric_name: str = "dakota"
    repeat_train_batches: int = 0

    async def __call__(self) -> tuple[RLDataset, RLDataset | None]:
        renderer = _get_renderer(self.model_name, self.renderer_name)
        system_prompt = self.system_prompt or _get_default_system_prompt(self.rubric_name)
        rubric_factory = _get_rubric_factory(self.rubric_name)

        bundle: DatasetBundle = build_dataset_bundle(
            dataset_path=self.dataset_path,
            eval_path=self.eval_path,
            max_examples=self.max_examples,
            eval_examples=self.eval_examples,
            eval_fraction=self.eval_fraction,
            seed=self.seed,
            difficulty_filter=self.difficulty_filter,
            task_filter=self.task_filter,
            include_hints=self.include_hints,
        )

        banned_task_types = (
            CREE_LOOKUP_TASK_TYPES
            if self.rubric_name.strip().lower() in {"cree_grammar", "cree_fluency"}
            else None
        )
        train_examples = _dataset_to_examples(bundle.train, banned_task_types=banned_task_types)
        eval_examples = _dataset_to_examples(bundle.eval, banned_task_types=banned_task_types)

        train_dataset = DakotaGrammarDataset(
            examples=train_examples,
            batch_size=self.batch_size,
            group_size=self.group_size,
            renderer=renderer,
            system_prompt=system_prompt,
            rubric_factory=rubric_factory,
            rubric_name=self.rubric_name,
            shuffle=self.shuffle,
            seed=self.seed,
            repeat_batches=self.repeat_train_batches,
        )

        eval_dataset: DakotaGrammarDataset | None = None
        if eval_examples:
            eval_dataset = DakotaGrammarDataset(
                examples=eval_examples,
                batch_size=max(1, self.batch_size),
                group_size=max(1, self.eval_group_size),
                renderer=renderer,
                system_prompt=system_prompt,
                rubric_factory=rubric_factory,
                rubric_name=self.rubric_name,
                shuffle=False,
                seed=self.seed,
            )

        return train_dataset, eval_dataset
