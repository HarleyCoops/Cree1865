from __future__ import annotations

from collections import Counter
import re
import sys
from pathlib import Path
from typing import Any, Sequence
import unicodedata

ROOT_DIR = Path(__file__).resolve().parents[2]
CREE_ENV_ROOT = ROOT_DIR / "environments" / "cree1865_dictionary_qa"
if str(CREE_ENV_ROOT) not in sys.path:
    sys.path.insert(0, str(CREE_ENV_ROOT))

from cree1865_dictionary_qa.environment import (  # noqa: E402
    DEFAULT_SYSTEM_PROMPT as CREE_DEFAULT_SYSTEM_PROMPT,
    CreeDictionaryRubric,
)

CREE_GRAMMAR_SYSTEM_PROMPT = (
    "You are a careful Cree grammar assistant working from Watkins' 1865 Cree grammar and dictionary evidence. "
    "Answer the grammar task directly. Preserve Cree orthography exactly, and focus on the stated rule, "
    "pattern, affix, phonology, orthography, syntax, or semantics. Do not answer as a dictionary lookup."
)

CREE_FLUENCY_SYSTEM_PROMPT = (
    "You are a careful Cree language assistant working inside Watkins' 1865 dictionary and grammar evidence. "
    "Compose only with the dictionary-grounded Cree forms and rule context provided in the prompt. "
    "Prefer short, coherent Cree utterances over lookup lists, and do not invent unsupported Cree forms."
)


def _normalize(text: Any) -> str:
    value = unicodedata.normalize("NFC", "" if text is None else str(text))
    value = value.replace("`", "'").replace("’", "'")
    return re.sub(r"\s+", " ", value.lower()).strip()


def _compact(text: Any) -> str:
    return "".join(char for char in _normalize(text) if char.isalnum() or char in {"'", "-"})


def _char_f1(prediction: str, target: str) -> float:
    pred_chars = Counter(_compact(prediction))
    target_chars = Counter(_compact(target))
    if not target_chars:
        return 0.0
    overlap = sum(min(pred_chars[char], target_chars[char]) for char in target_chars)
    precision = overlap / max(sum(pred_chars.values()), 1)
    recall = overlap / max(sum(target_chars.values()), 1)
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def _extract_response(completion: Any) -> str:
    if isinstance(completion, str):
        return completion
    if isinstance(completion, Sequence):
        for message in reversed(completion):
            if isinstance(message, dict) and message.get("role") == "assistant":
                return str(message.get("content") or "")
        if completion and isinstance(completion[-1], dict):
            return str(completion[-1].get("content") or "")
    return str(completion or "")


def _affix_reward(response: str, required_affixes: Sequence[str]) -> float:
    if not required_affixes:
        return 0.0
    normalized = _normalize(response)
    correct = 0
    for affix in required_affixes:
        marker = str(affix).strip()
        clean = marker.strip("-")
        if not clean:
            continue
        if marker.startswith("-") and not marker.endswith("-"):
            if re.search(rf"\w+{re.escape(clean)}\b", normalized):
                correct += 1
        elif marker.endswith("-") and not marker.startswith("-"):
            if re.search(rf"\b{re.escape(clean)}\w+", normalized):
                correct += 1
        elif clean.lower() in normalized:
            correct += 1
    return correct / len(required_affixes)


def _pattern_reward(response: str, answer: str, info: dict[str, Any]) -> float:
    normalized = _normalize(response)
    candidates = [
        answer,
        info.get("verification_pattern"),
        info.get("pattern"),
        *(info.get("required_patterns") or []),
        *(info.get("hints") or []),
    ]
    for candidate in candidates:
        text = str(candidate or "").strip()
        if not text:
            continue
        try:
            if re.search(text, response, flags=re.IGNORECASE):
                return 1.0
        except re.error:
            pass
        if _normalize(text) in normalized:
            return 1.0
        if "|" in text and any(_normalize(part) in normalized for part in text.split("|") if _normalize(part)):
            return 1.0
    return 0.0


def _required_term_reward(response: str, required_terms: Sequence[str]) -> float:
    terms = [str(term).strip() for term in required_terms if str(term).strip()]
    if not terms:
        return 0.0
    compact_response = _compact(response)
    hits = 0
    for term in terms:
        compact_term = _compact(term)
        if compact_term and compact_term in compact_response:
            hits += 1
    return hits / len(terms)


def _composition_reward(response: str, info: dict[str, Any]) -> float:
    normalized = _normalize(response)
    if not normalized:
        return 0.0
    tokens = [token for token in normalized.split(" ") if token]
    min_tokens = int(info.get("min_response_tokens") or 2)
    max_tokens = int(info.get("max_response_tokens") or 48)
    if len(tokens) < min_tokens:
        return max(0.0, len(tokens) / max(min_tokens, 1))
    if len(tokens) > max_tokens:
        return max(0.0, max_tokens / len(tokens))
    if re.fullmatch(r"[\w' -]+", normalized) and len(tokens) == 1:
        return 0.5
    return 1.0


def _unsupported_reward(response: str, info: dict[str, Any]) -> float:
    normalized = _normalize(response)
    default_forbidden = [
        "i do not know",
        "not in the source",
        "not-in-source",
        "unsupported",
        "cannot determine",
        "no dictionary entry",
    ]
    forbidden = [*default_forbidden, *(info.get("forbidden_terms") or [])]
    return float(not any(_normalize(term) and _normalize(term) in normalized for term in forbidden))


class CreeGrammarRubric:
    """Cree grammar rubric with no free affix reward for non-affix tasks."""

    def __init__(self) -> None:
        self._last_ledger: dict[str, float] | None = None

    def score(self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any) -> float:
        info = info or {}
        response = _extract_response(completion)
        required_affixes = info.get("required_affixes") or []

        exact_raw = float(_normalize(response) == _normalize(answer))
        char_raw = float(_char_f1(response, answer))
        pattern_raw = _pattern_reward(response, answer, info)
        affix_raw = _affix_reward(response, required_affixes)
        length_raw = 1.0

        weights = {
            "exact": 0.4,
            "char": 0.2,
            "pattern": 0.2,
            "affix": 0.2 if required_affixes else 0.0,
        }
        weight_total = sum(weights.values()) or 1.0
        contrib_exact = weights["exact"] * exact_raw / weight_total
        contrib_char = weights["char"] * char_raw / weight_total
        contrib_pattern = weights["pattern"] * pattern_raw / weight_total
        contrib_affix = weights["affix"] * affix_raw / weight_total
        composite_pre = contrib_exact + contrib_char + contrib_pattern + contrib_affix

        difficulty = str(info.get("difficulty") or "medium").lower()
        difficulty_multiplier = {
            "easy": 1.0,
            "basic": 1.0,
            "medium": 1.2,
            "intermediate": 1.2,
            "advanced": 1.5,
            "hard": 1.5,
            "expert": 2.0,
        }.get(difficulty, 1.0)
        reward_scalar = composite_pre * length_raw * difficulty_multiplier

        self._last_ledger = {
            "exact_match_raw": exact_raw,
            "char_overlap_raw": char_raw,
            "pattern_raw": pattern_raw,
            "affix_raw": affix_raw,
            "length_penalty_raw": length_raw,
            "exact_match_norm": exact_raw,
            "char_overlap_norm": char_raw,
            "pattern_norm": pattern_raw,
            "affix_norm": affix_raw,
            "length_penalty_norm": length_raw,
            "w_exact": weights["exact"] / weight_total,
            "w_char": weights["char"] / weight_total,
            "w_pattern": weights["pattern"] / weight_total,
            "w_affix": weights["affix"] / weight_total,
            "w_length": 0.0,
            "difficulty_multiplier": difficulty_multiplier,
            "contrib_exact": contrib_exact,
            "contrib_char": contrib_char,
            "contrib_pattern": contrib_pattern,
            "contrib_affix": contrib_affix,
            "composite_pre": composite_pre,
            "composite_with_length": composite_pre * length_raw,
            "composite_with_difficulty": reward_scalar,
            "composite_predicted": reward_scalar,
            "reward_scalar": reward_scalar,
            "composite_diff": 0.0,
        }
        return reward_scalar

    def get_last_ledger(self) -> dict[str, float] | None:
        return self._last_ledger


class CreeDictionaryFluencyRubric:
    """Dictionary-grounded fluency rubric for source-bounded Cree composition."""

    def __init__(self) -> None:
        self._last_ledger: dict[str, float] | None = None

    def score(self, completion: Any, answer: str, info: dict[str, Any] | None = None, **_: Any) -> float:
        info = info or {}
        response = _extract_response(completion)
        required_terms = info.get("required_lexical_items") or info.get("required_terms") or []

        lexical_raw = _required_term_reward(response, required_terms)
        semantic_raw = _char_f1(response, answer)
        grammar_raw = _pattern_reward(response, answer, info)
        composition_raw = _composition_reward(response, info)
        unsupported_raw = _unsupported_reward(response, info)

        weights = {
            "lexical_grounding": 0.30,
            "semantic_fidelity": 0.20,
            "grammar_rule": 0.20,
            "composition": 0.20,
            "unsupported_penalty": 0.10,
        }
        contrib_lexical = weights["lexical_grounding"] * lexical_raw
        contrib_semantic = weights["semantic_fidelity"] * semantic_raw
        contrib_grammar = weights["grammar_rule"] * grammar_raw
        contrib_composition = weights["composition"] * composition_raw
        contrib_unsupported = weights["unsupported_penalty"] * unsupported_raw
        reward_scalar = (
            contrib_lexical
            + contrib_semantic
            + contrib_grammar
            + contrib_composition
            + contrib_unsupported
        )

        self._last_ledger = {
            "lexical_grounding_raw": lexical_raw,
            "semantic_fidelity_raw": semantic_raw,
            "grammar_rule_raw": grammar_raw,
            "composition_raw": composition_raw,
            "unsupported_penalty_raw": unsupported_raw,
            "lexical_grounding_norm": lexical_raw,
            "semantic_fidelity_norm": semantic_raw,
            "grammar_rule_norm": grammar_raw,
            "composition_norm": composition_raw,
            "unsupported_penalty_norm": unsupported_raw,
            "w_lexical_grounding": weights["lexical_grounding"],
            "w_semantic_fidelity": weights["semantic_fidelity"],
            "w_grammar_rule": weights["grammar_rule"],
            "w_composition": weights["composition"],
            "w_unsupported_penalty": weights["unsupported_penalty"],
            "difficulty_multiplier": 1.0,
            "contrib_lexical_grounding": contrib_lexical,
            "contrib_semantic_fidelity": contrib_semantic,
            "contrib_grammar_rule": contrib_grammar,
            "contrib_composition": contrib_composition,
            "contrib_unsupported_penalty": contrib_unsupported,
            "composite_pre": reward_scalar,
            "composite_with_length": reward_scalar,
            "composite_with_difficulty": reward_scalar,
            "composite_predicted": reward_scalar,
            "reward_scalar": reward_scalar,
            "composite_diff": 0.0,
        }
        return reward_scalar

    def get_last_ledger(self) -> dict[str, float] | None:
        return self._last_ledger


def create_cree_rubric() -> CreeDictionaryRubric:
    return CreeDictionaryRubric()


def create_cree_grammar_rubric() -> CreeGrammarRubric:
    return CreeGrammarRubric()


def create_cree_fluency_rubric() -> CreeDictionaryFluencyRubric:
    return CreeDictionaryFluencyRubric()


__all__ = [
    "CREE_DEFAULT_SYSTEM_PROMPT",
    "CREE_GRAMMAR_SYSTEM_PROMPT",
    "CREE_FLUENCY_SYSTEM_PROMPT",
    "CreeDictionaryRubric",
    "CreeGrammarRubric",
    "CreeDictionaryFluencyRubric",
    "create_cree_rubric",
    "create_cree_grammar_rubric",
    "create_cree_fluency_rubric",
]
