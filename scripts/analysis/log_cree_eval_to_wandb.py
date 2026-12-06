"""Score model generations with the Cree rubric and log a per-channel W&B table.

Input: JSONL rows with at least {"question", "answer", "completion"}; optional
"answers" (multi-reference), "info", "id". Produces a CSV reward ledger and,
when --wandb-project is set, a wandb.Table plus per-channel summary means so
eval slices are inspectable next to the Tinker training ledgers.

Usage:
    python scripts/analysis/log_cree_eval_to_wandb.py generations.jsonl \
        --out-csv wandb_analysis/cree_eval_ledger.csv \
        --wandb-project cree1865 --wandb-run-name eval-step-1200
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
CREE_ENV_ROOT = REPO_ROOT / "environments" / "cree1865_dictionary_qa"
if str(CREE_ENV_ROOT) not in sys.path:
    sys.path.insert(0, str(CREE_ENV_ROOT))

from cree1865_dictionary_qa.environment import CreeDictionaryRubric  # noqa: E402


def score_generations(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deterministic per-channel scores for each generation row."""
    rubric = CreeDictionaryRubric()
    weights = list(getattr(rubric, "weights", [1.0] * len(rubric.funcs)))

    async def _score_row(row: dict[str, Any]) -> dict[str, Any]:
        info = dict(row.get("info") or {})
        answers = row.get("answers") or info.get("answers")
        if answers:
            info["answers"] = list(answers)
        completion = row.get("completion") or row.get("response") or ""
        answer = str(row.get("answer") or "")
        ledger: dict[str, Any] = {
            "id": row.get("id") or row.get("task_id") or "",
            "direction": str(info.get("direction") or (row.get("metadata") or {}).get("direction") or ""),
            "question": str(row.get("question") or row.get("prompt") or ""),
            "answer": answer,
            "n_references": len(info.get("answers") or [answer]),
            "completion": str(completion),
        }
        total = 0.0
        for weight, func in zip(weights, rubric.funcs):
            raw = float(await func(completion=completion, answer=answer, info=info))
            channel = func.__name__.removesuffix("_reward")
            ledger[f"{channel}_raw"] = raw
            ledger[f"contrib_{channel}"] = weight * raw
            total += weight * raw
        ledger["reward_scalar"] = total
        return ledger

    async def _score_all() -> list[dict[str, Any]]:
        return [await _score_row(row) for row in rows]

    return asyncio.run(_score_all())


def summarize(ledgers: list[dict[str, Any]]) -> dict[str, float]:
    numeric_keys = [
        key for key in (ledgers[0] if ledgers else {})
        if key.endswith("_raw") or key.startswith("contrib_") or key == "reward_scalar"
    ]
    summary: dict[str, float] = {}
    for key in numeric_keys:
        values = [float(ledger[key]) for ledger in ledgers]
        summary[f"eval/{key}_mean"] = sum(values) / max(len(values), 1)
    summary["eval/count"] = float(len(ledgers))
    return summary


def _write_csv(ledgers: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not ledgers:
        return
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(ledgers[0].keys()))
        writer.writeheader()
        writer.writerows(ledgers)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("generations", type=Path, help="JSONL of generations to score.")
    parser.add_argument("--out-csv", type=Path, default=REPO_ROOT / "wandb_analysis" / "cree_eval_ledger.csv")
    parser.add_argument("--wandb-project", default=None)
    parser.add_argument("--wandb-run-name", default=None)
    parser.add_argument("--wandb-entity", default=None)
    args = parser.parse_args()

    rows = [
        json.loads(line)
        for line in args.generations.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ledgers = score_generations(rows)
    _write_csv(ledgers, args.out_csv)
    summary = summarize(ledgers)
    for key, value in sorted(summary.items()):
        print(f"{key}: {value:.4f}")
    print(f"Ledger CSV: {args.out_csv}")

    if args.wandb_project:
        try:
            import wandb
        except ImportError:
            print("wandb not installed; skipping W&B logging.")
            return 0
        run = wandb.init(
            project=args.wandb_project, name=args.wandb_run_name, entity=args.wandb_entity
        )
        columns = list(ledgers[0].keys()) if ledgers else []
        table = wandb.Table(columns=columns)
        for ledger in ledgers:
            table.add_data(*[ledger[column] for column in columns])
        run.log({"eval/reward_ledger": table, **summary})
        run.finish()
        print(f"Logged {len(ledgers)} rows to W&B project '{args.wandb_project}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
