"""Multi-reference answer keys for Cree dictionary SFT/RL tasks.

Watkins (1865) frequently attests several valid Cree forms for one English
headword (primary form, full-form variants, sibling entries) and several
English glosses for one Cree form. A single gold answer per task therefore
under-rewards correct alternates. This module builds a deterministic
cross-entry answer key so every attested translation counts as correct.

Affix fragments recorded as variants (e.g. ``-num``, ``nuku-``) are *not*
standalone translations and are excluded from answer sets.
"""

from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

from dakota_extraction.datasets.cree_task_generator import NormalizedCreeEntry

CREE_ANSWER_KEY_VERSION = "1.0"


def is_standalone_form(text: object) -> bool:
    """Return True when ``text`` looks like a full word, not an affix fragment."""
    value = str(text or "").strip()
    if len(value) < 2:
        return False
    if value.startswith("-") or value.endswith("-"):
        return False
    return any(char.isalpha() for char in value)


def reference_key(text: object) -> str:
    """Normalization used to group attested forms (NFC, casefold, one space)."""
    value = unicodedata.normalize("NFC", str(text or ""))
    value = value.replace("’", "'").replace("`", "'")
    return re.sub(r"\s+", " ", value).strip().casefold()


def _dedupe(candidates: Iterable[object]) -> List[str]:
    seen: set[str] = set()
    ordered: List[str] = []
    for candidate in candidates:
        value = str(candidate or "").strip()
        key = reference_key(value)
        if not value or not key or key in seen:
            continue
        seen.add(key)
        ordered.append(value)
    return ordered


def entry_cree_forms(entry: NormalizedCreeEntry) -> List[str]:
    """Attested standalone Cree forms for one entry (primary first)."""
    return _dedupe(
        [entry.cree_primary, *(v for v in entry.variants if is_standalone_form(v))]
    )


@dataclass
class CreeAnswerKey:
    """Cross-entry index of attested translations in both directions."""

    english_to_cree: Dict[str, List[str]] = field(default_factory=dict)
    cree_to_english: Dict[str, List[str]] = field(default_factory=dict)

    @classmethod
    def from_entries(cls, entries: Sequence[NormalizedCreeEntry]) -> "CreeAnswerKey":
        forward: Dict[str, List[str]] = {}
        backward: Dict[str, List[str]] = {}
        for entry in entries:
            english = str(entry.english_headword or "").strip()
            forms = entry_cree_forms(entry)
            if not english or not forms:
                continue
            english_key = reference_key(english)
            forward[english_key] = _dedupe([*forward.get(english_key, []), *forms])
            for form in forms:
                form_key = reference_key(form)
                backward[form_key] = _dedupe([*backward.get(form_key, []), english])
        return cls(english_to_cree=forward, cree_to_english=backward)

    def forward_references(self, entry: NormalizedCreeEntry) -> List[str]:
        """All attested Cree answers for this entry's English headword."""
        own = entry_cree_forms(entry)
        attested = self.english_to_cree.get(reference_key(entry.english_headword), [])
        return _dedupe([*own, *attested])

    def backward_references(self, entry: NormalizedCreeEntry) -> List[str]:
        """All attested English glosses for this entry's primary Cree form."""
        attested = self.cree_to_english.get(reference_key(entry.cree_primary), [])
        return _dedupe([entry.english_headword, *attested])

    def to_dict(self) -> Dict[str, object]:
        return {
            "version": CREE_ANSWER_KEY_VERSION,
            "english_to_cree": self.english_to_cree,
            "cree_to_english": self.cree_to_english,
        }

    def write_json(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


__all__ = [
    "CREE_ANSWER_KEY_VERSION",
    "CreeAnswerKey",
    "entry_cree_forms",
    "is_standalone_form",
    "reference_key",
]
