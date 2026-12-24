#!/usr/bin/env python3
"""Summarize USACE inland waterway lock traffic, delays, and active NTNI lock restrictions.

Dataset: usace-inland-waterways-locks / lpms_lockages & ntni_extracted
Usage:
    export ALTDATAFEED_API_KEY="adf_your_api_key"
    python3 examples/04_usace_river_lock_delays.py
"""

from __future__ import annotations

import os
import sys

import duckdb
import requests

BASE_URL = os.environ.get("ALTDATAFEED_BASE_URL", "https://altdatafeed.com").rstrip("/")
SLUG = "usace-inland-waterways-locks"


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
    lockages_url = fetch_presigned_url(SLUG, "lpms_lockages")
    ntni_url = fetch_presigned_url(SLUG, "ntni_extracted")

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")

    lock_summary = con.execute(
        """
        SELECT
            COALESCE(river_name, '(unknown)') AS river_name,
            COALESCE(lock_name, '(unknown)') AS lock_name,
            COUNT(*) AS lockages,
            SUM(COALESCE(num_barges, 0)) AS total_barges,
            ROUND(AVG(wait_min), 1) AS avg_wait_min,
            ROUND(QUANTILE_CONT(wait_min, 0.90), 1) AS p90_wait_min,
            ROUND(AVG(lockage_min), 1) AS avg_lockage_min
        FROM read_parquet(?)
        GROUP BY 1, 2
        ORDER BY lockages DESC, avg_wait_min DESC NULLS LAST
        LIMIT 15
        """,
        [lockages_url],
    ).fetchall()

    print("\nTop 15 USACE Locks by Lockage Traffic & Wait Times:")
    print(
        f"{'RIVER':<24} {'LOCK':<24} {'LOCKAGES':>8} {'BARGES':>8} "
        f"{'AVG WAIT':>9} {'P90 WAIT':>9} {'AVG LOCK':>9}"
    )
    print("-" * 98)
    for river, lock, lockages, barges, avg_wait, p90_wait, avg_lock in lock_summary:
        aw = f"{avg_wait:.1f}m" if avg_wait is not None else "n/a"
        pw = f"{p90_wait:.1f}m" if p90_wait is not None else "n/a"
        al = f"{avg_lock:.1f}m" if avg_lock is not None else "n/a"
        print(
            f"{river[:23]:<24} {lock[:23]:<24} {lockages:>8,} {barges:>8,} "
            f"{aw:>9} {pw:>9} {al:>9}"
        )

    restrictions = con.execute(
        """
        SELECT
            control_number,
            COALESCE(river_corridor, 'other') AS river_corridor,
            COALESCE(restriction_type, 'unknown') AS restriction_type,
            COALESCE(work_category, 'other') AS work_category,
            COALESCE(lock_ids_json, '[]') AS lock_ids_json,
            daily_closure_hours,
            scheduled_start_iso,
            scheduled_end_iso
        FROM read_parquet(?)
        WHERE is_lock_restriction = 1
          AND COALESCE(is_reopening_or_cancel, 0) = 0
        ORDER BY scheduled_start_iso DESC NULLS LAST, control_number DESC
        LIMIT 15
        """,
        [ntni_url],
    ).fetchall()

    print(f"\nActive NTNI Lock Restrictions (showing up to 15, found {len(restrictions)}):")
    print(
        f"{'CTRL #':>8} {'CORRIDOR':<18} {'TYPE':<20} {'LOCKS':<16} "
        f"{'HRS/DAY':>7} {'WINDOW'}"
    )
    print("-" * 96)
    for ctrl, corridor, rtype, _work, locks, hrs, start_iso, end_iso in restrictions:
        hrs_str = f"{hrs:.1f}" if hrs is not None else "n/a"
        window = f"{start_iso or '?'} -> {end_iso or 'UFN'}"
        print(
            f"{ctrl:>8} {corridor[:17]:<18} {rtype[:19]:<20} "
            f"{locks[:15]:<16} {hrs_str:>7} {window}"
        )


if __name__ == "__main__":
    main()
