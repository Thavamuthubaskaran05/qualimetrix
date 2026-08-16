"""Loads the generator's output files from disk once, at process startup.

This is the one place in the whole system allowed to touch the generator's
files directly — it's the vendor API's own storage. Every other consumer
(the ingestion backend) must go through this service's HTTP contract.
"""
from __future__ import annotations

import csv
import json
import os


class DataStore:
    def __init__(self, data_dir: str):
        self.data_dir = data_dir
        self.people_csv = self._read_bytes("people.csv")
        self.sprints_csv = self._read_bytes("sprints.csv")
        self.pricing_csv = self._read_bytes("pricing.csv")
        self.events = self._read_events()

    def _read_bytes(self, name: str) -> bytes:
        path = os.path.join(self.data_dir, name)
        with open(path, "rb") as f:
            return f.read()

    def _read_events(self) -> list[dict]:
        path = os.path.join(self.data_dir, "events.json")
        with open(path, encoding="utf-8") as f:
            return json.load(f)


def load(data_dir: str) -> DataStore:
    required = ["people.csv", "sprints.csv", "pricing.csv", "events.json"]
    missing = [name for name in required if not os.path.exists(os.path.join(data_dir, name))]
    if missing:
        raise FileNotFoundError(
            f"Missing generated data files in {data_dir}: {missing}. "
            f"Run the generator first (see README)."
        )
    return DataStore(data_dir)
