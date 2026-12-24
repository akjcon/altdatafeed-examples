#!/usr/bin/env python3
"""List all 15 AltDataFeed verticals and run an instant DuckDB query over HTTPS.

Usage:
    export ALTDATAFEED_API_KEY="adf_your_api_key"
    python3 examples/01_list_and_query_duckdb.py
    python3 examples/01_list_and_query_duckdb.py --slug us-power-grid-iso --table iso_lmp_prices
    python3 examples/01_list_and_query_duckdb.py --list-only
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import duckdb
import requests

BASE_URL = os.environ.get("ALTDATAFEED_BASE_URL", "https://altdatafeed.com").rstrip("/")


def get_api_key() -> str:
    key = os.environ.get("ALTDATAFEED_API_KEY") or os.environ.get("ADF_API_KEY")
    if not key:
        sys.exit(
            "Error: Set ALTDATAFEED_API_KEY in your environment "
            "(get a key at https://altdatafeed.com/dashboard)."
        )
    return key


def api_get(path: str, api_key: str, params: dict[str, Any] | None = None) -> tuple[dict[str, Any], requests.structures.CaseInsensitiveDict]:
    url = f"{BASE_URL}{path}"
    resp = requests.get(
        url,
        params=params,
        headers={"Authorization": f"Bearer {api_key}"},
        timeout=30,
    )
    if resp.status_code == 402:
        detail = resp.json()
        sys.exit(
            f"Insufficient credits (HTTP 402): required={detail.get('credits_required')}, "
            f"balance={detail.get('balance')}. Top up at {detail.get('topup_url', BASE_URL + '/dashboard')}"
        )
    if resp.status_code == 401:
        sys.exit("Authentication failed (HTTP 401): check ALTDATAFEED_API_KEY.")
    resp.raise_for_status()
    return resp.json(), resp.headers


def fmt_bytes(num_bytes: int) -> str:
    if num_bytes >= 1_000_000_000:
        return f"{num_bytes / 1e9:.2f} GB"
    if num_bytes >= 1_000_000:
        return f"{num_bytes / 1e6:.1f} MB"
    if num_bytes >= 1_000:
        return f"{num_bytes / 1e3:.1f} KB"
    return f"{num_bytes} B"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="List AltDataFeed verticals and query a live Parquet table via DuckDB."
    )
    parser.add_argument(
        "--slug",
        default="us-utility-power-outages",
        help="Vertical slug to query (default: us-utility-power-outages).",
    )
    parser.add_argument(
        "--table",
        default="outage_events",
        help="Live table name inside the vertical (default: outage_events).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Preview row limit for the DuckDB query (default: 5).",
    )
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="Only list the 15 verticals without requesting a Parquet download.",
    )
    args = parser.parse_args()
    api_key = get_api_key()

    # 1. List all 15 verticals (1 credit)
    catalog, list_headers = api_get("/api/v1/datasets", api_key)
    print(
        f"AltDataFeed Catalog (snapshot {catalog['snapshot_date']}): "
        f"{catalog['vertical_count']} verticals | "
        f"{catalog['total_rows']:,} total rows | {fmt_bytes(catalog['total_bytes'])}"
    )
    print(
        f"  [GET /api/v1/datasets] X-Credits-Cost={list_headers.get('X-Credits-Cost')} | "
        f"X-Credits-Remaining={list_headers.get('X-Credits-Remaining')}\n"
    )

    print(f"{'SLUG':<45} {'TABLES':>6} {'TOTAL ROWS':>16} {'SIZE':>10}")
    print("-" * 82)
    for ds in catalog["datasets"]:
        print(
            f"{ds['slug']:<45} {ds['live_tables_count']:>6} "
            f"{ds['total_rows']:>16,} {fmt_bytes(ds['total_bytes']):>10}"
        )

    if args.list_only:
        return

    # 2. Request a 15-minute presigned S3 Parquet URL
    print(f"\nRequesting presigned Parquet URL for {args.slug} / {args.table} ...")
    dl, dl_headers = api_get(
        f"/api/v1/datasets/{args.slug}/download",
        api_key,
        params={"table": args.table},
    )
    print(
        f"  Key: {dl['key']} ({fmt_bytes(dl['bytes'])}, expires in {dl['expires_in_sec']}s)\n"
        f"  [GET /download] X-Credits-Cost={dl_headers.get('X-Credits-Cost')} | "
        f"X-Credits-Remaining={dl_headers.get('X-Credits-Remaining')}\n"
    )

    # 3. Query directly over HTTPS in DuckDB (zero local temp files)
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")

    url = dl["url"]
    total_rows = con.execute("SELECT COUNT(*) FROM read_parquet(?)", [url]).fetchone()[0]
    schema_rows = con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [url]).fetchall()

    print(f"DuckDB Summary for `{args.table}`: {total_rows:,} rows, {len(schema_rows)} columns")
    print("Columns:", ", ".join(f"{col[0]} ({col[1]})" for col in schema_rows))

    print(f"\nFirst {args.limit} rows:")
    preview = con.execute(
        f"SELECT * FROM read_parquet(?) LIMIT {int(args.limit)}",
        [url],
    )
    col_names = [desc[0] for desc in preview.description]
    print(" | ".join(col_names[:8]) + (" | ..." if len(col_names) > 8 else ""))
    for row in preview.fetchall():
        rendered = [str(v) if v is not None else "NULL" for v in row[:8]]
        print(" | ".join(rendered))


if __name__ == "__main__":
    main()
