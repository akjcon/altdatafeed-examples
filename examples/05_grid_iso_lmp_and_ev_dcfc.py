#!/usr/bin/env python3
"""Analyze negative power-grid LMPs by ISO and EV fast-charging port distribution by country.

Datasets:
  - us-power-grid-iso / iso_lmp_prices
  - ev-fast-charging-utilization / dcfc_evse_registry
Usage:
    export ALTDATAFEED_API_KEY="adf_your_api_key"
    python3 examples/05_grid_iso_lmp_and_ev_dcfc.py
"""

from __future__ import annotations

import os
import sys

import duckdb
import requests

BASE_URL = os.environ.get("ALTDATAFEED_BASE_URL", "https://altdatafeed.com").rstrip("/")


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
    lmp_url = fetch_presigned_url("us-power-grid-iso", "iso_lmp_prices")
    evse_url = fetch_presigned_url("ev-fast-charging-utilization", "dcfc_evse_registry")

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")

    # 1. Negative LMP counts & price dispersion by ISO
    lmp_stats = con.execute(
        """
        SELECT
            COALESCE(iso, '(unknown)') AS iso,
            COUNT(*) AS observations,
            COUNT(DISTINCT location_id) AS locations,
            SUM(CASE WHEN lmp_usd_mwh < 0 THEN 1 ELSE 0 END) AS negative_lmp_count,
            ROUND(
                100.0 * AVG(CASE WHEN lmp_usd_mwh < 0 THEN 1.0 ELSE 0.0 END),
                2
            ) AS negative_lmp_pct,
            ROUND(MIN(lmp_usd_mwh), 2) AS min_lmp,
            ROUND(AVG(lmp_usd_mwh), 2) AS avg_lmp,
            ROUND(MAX(lmp_usd_mwh), 2) AS max_lmp
        FROM read_parquet(?)
        WHERE lmp_usd_mwh IS NOT NULL
        GROUP BY 1
        ORDER BY negative_lmp_count DESC, observations DESC
        """,
        [lmp_url],
    ).fetchall()

    print("\nNegative LMP Counts & Price Stats by US ISO ($/MWh):")
    print(
        f"{'ISO':<12} {'OBS':>10} {'NODES':>7} {'NEG LMP':>9} "
        f"{'NEG %':>7} {'MIN':>9} {'AVG':>9} {'MAX':>10}"
    )
    print("-" * 80)
    for iso, obs, nodes, neg_cnt, neg_pct, min_p, avg_p, max_p in lmp_stats:
        print(
            f"{iso:<12} {obs:>10,} {nodes:>7,} {neg_cnt:>9,} "
            f"{neg_pct:>6.2f}% {min_p:>9.2f} {avg_p:>9.2f} {max_p:>10.2f}"
        )

    # 2. EVSE / DCFC port distribution by country
    evse_stats = con.execute(
        """
        SELECT
            COALESCE(country_code, '??') AS country_code,
            COUNT(*) AS total_ports,
            SUM(
                CASE
                    WHEN UPPER(COALESCE(power_type, '')) LIKE '%DC%'
                      OR max_power_kw >= 50
                    THEN 1 ELSE 0
                END
            ) AS dcfc_ports,
            COUNT(DISTINCT operator_name) AS operators,
            ROUND(AVG(max_power_kw), 1) AS avg_kw,
            ROUND(MAX(max_power_kw), 1) AS max_kw
        FROM read_parquet(?)
        GROUP BY 1
        ORDER BY dcfc_ports DESC, total_ports DESC
        LIMIT 15
        """,
        [evse_url],
    ).fetchall()

    print("\nEVSE & DC Fast-Charging (DCFC) Port Distribution by Country:")
    print(
        f"{'COUNTRY':<10} {'TOTAL PORTS':>12} {'DCFC PORTS':>12} "
        f"{'OPERATORS':>10} {'AVG KW':>8} {'MAX KW':>8}"
    )
    print("-" * 66)
    for country, total, dcfc, operators, avg_kw, max_kw in evse_stats:
        akw = f"{avg_kw:.1f}" if avg_kw is not None else "n/a"
        mkw = f"{max_kw:.1f}" if max_kw is not None else "n/a"
        print(
            f"{country:<10} {total:>12,} {dcfc:>12,} "
            f"{operators:>10,} {akw:>8} {mkw:>8}"
        )


if __name__ == "__main__":
    main()
