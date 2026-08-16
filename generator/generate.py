#!/usr/bin/env python3
"""Entrypoint: `python generate.py --seed 42 [--out ./data]`.

Deterministic — same seed always produces byte-identical output. Calls each
reference/event module in a fixed order against a single shared RNG so the
whole run is reproducible end to end.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import events as events_mod
import people as people_mod
import pricing as pricing_mod
import sprints as sprints_mod

PEOPLE_FIELDS = ["employee_id", "email", "full_name", "role", "squad", "primary_product", "is_active", "dashboard_role"]
SPRINTS_FIELDS = ["sprint_number", "name", "start_date", "end_date"]
PRICING_FIELDS = ["model_key", "vendor", "input_usd_per_mtok", "output_usd_per_mtok", "cached_input_usd_per_mtok", "effective_from"]


def _write_csv(path: str, fieldnames: list[str], rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            out = dict(row)
            if "is_active" in out:
                out["is_active"] = "true" if out["is_active"] else "false"
            writer.writerow(out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the QualiMetrix synthetic dataset.")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=str, default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data"))
    args = parser.parse_args()

    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    rng = random.Random(args.seed)

    people = people_mod.generate(rng)
    sprints = sprints_mod.generate(rng)
    pricing = pricing_mod.generate(rng)
    events = events_mod.generate(rng, people, sprints, pricing)

    _write_csv(os.path.join(out_dir, "people.csv"), PEOPLE_FIELDS, people)
    _write_csv(os.path.join(out_dir, "sprints.csv"), SPRINTS_FIELDS, sprints)
    _write_csv(os.path.join(out_dir, "pricing.csv"), PRICING_FIELDS, pricing)

    with open(os.path.join(out_dir, "events.json"), "w", encoding="utf-8") as f:
        json.dump(events, f, indent=2, sort_keys=False)

    meta = {
        "seed": args.seed,
        "people_count": len(people),
        "sprints_count": len(sprints),
        "pricing_rows": len(pricing),
        "events_count": len(events),
    }
    with open(os.path.join(out_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"Generated {len(people)} people, {len(sprints)} sprints, {len(pricing)} pricing rows, "
          f"{len(events)} events -> {out_dir}  (seed={args.seed})")


if __name__ == "__main__":
    main()
