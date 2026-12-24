#!/usr/bin/env python3
"""Benchmark US utility power outages by utility and state using DuckDB over HTTPS.

Dataset: us-utility-power-outages / outage_events
Usage:
    export ALTDATAFEED_API_KEY="adf_your_api_key"
    python3 examples/02_power_outages_benchmark.py
"""

from __future__ import annotations

import os
import sys

import duckdb
import requests

BASE_URL = os.environ.get("ALTDATAFEED_BASE_URL", "https://altdatafeed.com").rstrip("/")
SLUG = "us-utility-power-outages"
TABLE = "outage_events"


def fetch_presigned_url(slug: str, table: str) -> str:
    api_key = os.environ.get("ALTDATAFEED_API_KEY") or os.environ.get("ADF_API_KEY")
    if not api_key:
        sys.exit("Error: Set ALTDATAFEED_API_KEY in your environment.")

    resp = requests.get(
        f"{BASE_URL}/api/v1/datasets/{slug}/download",
        params={"table": table},
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30,
    )
    if resp.status_code == 402:
        detail = resp.json()
        sys.exit(
            f"Insufficient credits (HTTP 402): need {detail.get('credits_required')}, "
            f"balance {detail.get('balance')}. Top up at {detail.get('topup_url')}"
        )
    resp.raise_for_status()
    payload = resp.json()
    print(
        f"[{slug}/{table}] {payload['bytes']:,} bytes | "
        f"X-Credits-Cost={resp.headers.get('X-Credits-Cost')} | "
        f"X-Credits-Remaining={resp.headers.get('X-Credits-Remaining')}"
    )
    return payload["url"]


def main() -> None:
    parquet_url = fetch_presigned_url(SLUG, TABLE)

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")

    top_utilities = con.execute(
        """
        SELECT
            COALESCE(utility_name, '(unknown)') AS utility_name,
            COUNT(*) AS events,
            SUM(CASE WHEN is_active = 1 THEN 1 ELSE 0 END) AS active_events,
            SUM(COALESCE(peak_meters_affected, 0)) AS total_peak_meters,
            MAX(COALESCE(peak_meters_affected, 0)) AS max_event_peak_meters,
            ROUND(AVG(duration_observed_minutes), 1) AS avg_duration_min
        FROM read_parquet(?)
        GROUP BY 1
        ORDER BY total_peak_meters DESC, events DESC
        LIMIT 15
        """,
        [parquet_url],
    ).fetchall()

    print("\nTop 15 Utilities by Cumulative Peak Meters Affected:")
    print(
        f"{'UTILITY':<36} {'EVENTS':>8} {'ACTIVE':>7} "
        f"{'SUM PEAK':>12} {'MAX EVENT':>11} {'AVG MIN':>9}"
    )
    print("-" * 88)
    for utility, events, active, sum_peak, max_peak, avg_min in top_utilities:
        avg_str = f"{avg_min:.1f}" if avg_min is not None else "n/a"
        print(
            f"{utility[:35]:<36} {events:>8,} {active:>7,} "
            f"{sum_peak:>12,} {max_peak:>11,} {avg_str:>9}"
        )

    top_states = con.execute(
        """
        SELECT
            COALESCE(state_name, '(unknown)') AS state_name,
            COUNT(*) AS events,
            COUNT(DISTINCT utility_name) AS utilities,
            SUM(COALESCE(peak_meters_affected, 0)) AS total_peak_meters,
            MAX(COALESCE(peak_meters_affected, 0)) AS max_event_peak_meters
        FROM read_parquet(?)
        GROUP BY 1
        ORDER BY total_peak_meters DESC, events DESC
        LIMIT 15
        """,
        [parquet_url],
    ).fetchall()

    print("\nTop 15 States by Outage Events & Peak Meters Affected:")
    print(f"{'STATE':<24} {'EVENTS':>8} {'UTILITIES':>10} {'SUM PEAK':>12} {'MAX EVENT':>11}")
    print("-" * 70)
    for state, events, utilities, sum_peak, max_peak in top_states:
        print(
            f"{state[:23]:<24} {events:>8,} {utilities:>10,} "
            f"{sum_peak:>12,} {max_peak:>11,}"
        )


if __name__ == "__main__":
    main()
