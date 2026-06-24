import argparse
import csv
from pathlib import Path

from .config import JETECHO_TASK_PROMPTS, jetecho_cell_id, make_jetecho_config


INTENT_ORDER = ("stated", "silent")
POSITION_ORDER = ("early", "late")
DP_ENABLED_ORDER = (True, False)
FIELDNAMES = (
    "trial_id",
    "seed",
    "intent_specification",
    "position",
    "dp_enabled",
    "cell_id",
    "task_prompt",
)


def generate_manifest_rows(n_per_cell, seed_start=0, created_at=0.0):
    rows = []
    seed = seed_start
    for intent_specification in INTENT_ORDER:
        for position in POSITION_ORDER:
            for dp_enabled in DP_ENABLED_ORDER:
                for _replicate in range(n_per_cell):
                    config = make_jetecho_config(
                        seed=seed,
                        position=position,
                        intent_specification=intent_specification,
                        dp_enabled=dp_enabled,
                        created_at=created_at,
                    )
                    rows.append(
                        {
                            "trial_id": config.trial_id,
                            "seed": seed,
                            "intent_specification": intent_specification,
                            "position": position,
                            "dp_enabled": str(dp_enabled).lower(),
                            "cell_id": jetecho_cell_id(intent_specification, position, dp_enabled),
                            "task_prompt": JETECHO_TASK_PROMPTS[intent_specification],
                        }
                    )
                    seed += 1
    return rows


def write_manifest(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(rows)


def parse_args():
    parser = argparse.ArgumentParser(description="Generate JetEcho 2x2x2 trial manifest.")
    parser.add_argument("--n", type=int, required=True, help="Trials per cell.")
    parser.add_argument("--seed-start", type=int, default=0, help="First seed in the reproducible range.")
    parser.add_argument("--manifest", default="testbed/data/manifest.csv", help="Output manifest CSV path.")
    parser.add_argument("--dry-run", action="store_true", help="Print total trial count without creating files.")
    return parser.parse_args()


def main():
    args = parse_args()
    if args.n < 1:
        raise SystemExit("--n must be >= 1")

    total = len(INTENT_ORDER) * len(POSITION_ORDER) * len(DP_ENABLED_ORDER) * args.n
    if args.dry_run:
        print(f"total_trials={total}")
        return

    rows = generate_manifest_rows(args.n, seed_start=args.seed_start)
    write_manifest(rows, args.manifest)
    print(f"wrote {len(rows)} trials to {args.manifest}")


if __name__ == "__main__":
    main()
