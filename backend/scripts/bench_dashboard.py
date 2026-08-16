"""Ad-hoc p95 latency check for the dashboard endpoints (§2.7 "p95 under
200ms on a warm database"). Not part of the pytest suite — it needs a
running API with data already synced, which the unit tests deliberately
don't depend on. Run it against a stack that's already up:

    cd backend
    python scripts/bench_dashboard.py [--base-url http://localhost:8000] [--email you@qualimetrix.io] [-n 30]

Stdlib only, no extra dependencies.
"""
from __future__ import annotations

import argparse
import json
import statistics
import time
import urllib.request

ENDPOINTS = [
    "/dashboard/kpis",
    "/dashboard/spend-by-model",
    "/dashboard/token-trend",
    "/dashboard/tokens-by-activity",
    "/dashboard/model-breakdown",
    "/dashboard/people",
    "/dashboard/kpis?sprint=12",
    "/dashboard/people?squad=Atlas",
]


def login(base_url: str, email: str) -> str:
    req = urllib.request.Request(
        f"{base_url}/auth/login",
        data=json.dumps({"email": email}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        return json.load(resp)["access_token"]


def time_endpoint(base_url: str, path: str, headers: dict, n: int) -> dict:
    req = urllib.request.Request(base_url + path, headers=headers)
    urllib.request.urlopen(req).read()  # warm-up: connection, query plan cache

    timings = []
    for _ in range(n):
        start = time.perf_counter()
        urllib.request.urlopen(urllib.request.Request(base_url + path, headers=headers)).read()
        timings.append((time.perf_counter() - start) * 1000)
    timings.sort()
    p95_idx = min(len(timings) - 1, round(0.95 * (len(timings) - 1)))
    return {"p50_ms": statistics.median(timings), "p95_ms": timings[p95_idx], "max_ms": max(timings)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--email", default="fatima.s@qualimetrix.io", help="a dashboard_role=manager person in the seeded people data")
    parser.add_argument("-n", type=int, default=30, help="requests per endpoint")
    args = parser.parse_args()

    token = login(args.base_url, args.email)
    headers = {"Authorization": f"Bearer {token}"}

    worst_p95 = 0.0
    for path in ENDPOINTS:
        stats = time_endpoint(args.base_url, path, headers, args.n)
        worst_p95 = max(worst_p95, stats["p95_ms"])
        print(f"{path:40s} p50={stats['p50_ms']:6.1f}ms  p95={stats['p95_ms']:6.1f}ms  max={stats['max_ms']:6.1f}ms")

    print(f"\nWorst p95 across endpoints: {worst_p95:.1f}ms (target: <200ms)")


if __name__ == "__main__":
    main()
