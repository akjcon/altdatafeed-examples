#!/usr/bin/env python3
"""Screen CRE property tax appeal win rates and median valuation reductions in DuckDB.

Dataset: commercial-real-estate-assessments-appeals / cre_appeal_revisions
Note: `cre_appeal_revisions` is a large multi-million-row Parquet snapshot (~835 MB, ~80 credits).
Usage:
    export ALTDATAFEED_API_KEY="adf_your_api_key"
    python3 examples/03_cre_tax_appeals_screen.py
"""

from __future__ import annotations

import os
import sys

import duckdb
import requests

BASE_URL = os.environ.get("ALTDATAFEED_BASE_URL", "https://altdatafeed.com").rstrip("/")
SLUG = "commercial-real-estate-assessments-appeals"
TABLE = "cre_appeal_revisions"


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

    # DuckDB projects only the 4 required columns via HTTP range requests against Parquet.
    rows = con.execute(
        """
        WITH base AS (
            SELECT
                source_id,
                tax_year,
                initial_value_cents,
                revised_value_cents
            FROM read_parquet(?)
            WHERE initial_value_cents IS NOT NULL
              AND initial_value_cents > 0
              AND revised_value_cents IS NOT NULL
        )
        SELECT
            source_id,
            tax_year,
            COUNT(*) AS decided_appeals,
            SUM(CASE WHEN revised_value_cents < initial_value_cents THEN 1 ELSE 0 END) AS wins,
            ROUND(
                100.0 * AVG(CASE WHEN revised_value_cents < initial_value_cents THEN 1.0 ELSE 0.0 END),
                2
            ) AS win_rate_pct,
            ROUND(
                MEDIAN(
                    100.0 * (initial_value_cents - revised_value_cents) / initial_value_cents
                ) FILTER (WHERE revised_value_cents < initial_value_cents),
                2
            ) AS median_win_reduction_pct
        FROM base
        GROUP BY 1, 2
        HAVING COUNT(*) >= 25
        ORDER BY source_id ASC, tax_year DESC
        LIMIT 30
        """,
        [parquet_url],
    ).fetchall()

    print("\nCRE Tax Appeal Win Rate & Median Reduction % by Source and Tax Year:")
    print(
        f"{'SOURCE_ID':<28} {'YEAR':>6} {'APPEALS':>10} {'WINS':>10} "
        f"{'WIN %':>8} {'MED RED %':>10}"
    )
    print("-" * 78)
    for source_id, tax_year, decided, wins, win_pct, med_red in rows:
        yr_str = str(tax_year) if tax_year is not None else "n/a"
        med_str = f"{med_red:.2f}%" if med_red is not None else "n/a"
        print(
            f"{str(source_id)[:27]:<28} {yr_str:>6} {decided:>10,} {wins:>10,} "
            f"{win_pct:>7.2f}% {med_str:>10}"
        )


if __name__ == "__main__":
    main()
