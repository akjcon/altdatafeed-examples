# AltDataFeed — Examples & MCP Server

Official Python + DuckDB examples and Model Context Protocol (MCP) server for **[AltDataFeed](https://altdatafeed.com)** — **75.27B+ rows / 559.86 GB** of compressed Apache Parquet across **15 self-healing physical-world alternative data verticals** (59 live tables, 39 historical backfill archives).

Coverage spans **Energy & Power** (US ISOs, utility outages, natural gas EBBs, refinery upsets, hosting capacity/interconnection), **Logistics & Mobility** (freight corridors, CBP border waits, USACE river locks, urban transit/bikeshare, aviation ADS-B & FAA TFRs, EV fast charging), **Real Estate & Civic** (CRE property rolls & tax appeals, 911 emergency dispatch CAD, EPA/state stormwater construction permits), and **Climate & Risk** (US wildfire perimeters, USACE dams & NASA OPERA satellite deformation).

- **Website & Catalog**: https://altdatafeed.com
- **API Documentation**: https://altdatafeed.com/docs
- **OpenAPI Spec**: https://altdatafeed.com/openapi.json
- **LLM Discovery (`llms.txt`)**: https://altdatafeed.com/llms.txt
- **Research & Methodology**: https://altdatafeed.com/research

---

## 30-Second Quickstart

All datasets are served as direct, 15-minute presigned Apache Parquet URLs via REST v1. Stream straight into DuckDB over HTTPS with zero local temp files.

```bash
pip install -r requirements.txt
export ALTDATAFEED_API_KEY="adf_your_api_key_here"
```

```python
import os
import duckdb
import requests

API_KEY = os.environ["ALTDATAFEED_API_KEY"]
HEADERS = {"Authorization": f"Bearer {API_KEY}"}

# 1. Request a 15-minute presigned Parquet URL (metered at ceil(bytes / 10 MiB) credits)
resp = requests.get(
    "https://altdatafeed.com/api/v1/datasets/us-utility-power-outages/download",
    params={"table": "outage_events"},
    headers=HEADERS,
    timeout=30,
)
resp.raise_for_status()
payload = resp.json()
print(
    f"Credits cost: {resp.headers.get('X-Credits-Cost')} | "
    f"Remaining: {resp.headers.get('X-Credits-Remaining')}"
)

# 2. Query directly over HTTPS in DuckDB
con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")
rows = con.execute(
    """
    SELECT utility_name, state_name, COUNT(*) AS events, SUM(peak_meters_affected) AS peak_meters
    FROM read_parquet(?)
    GROUP BY 1, 2
    ORDER BY peak_meters DESC NULLS LAST
    LIMIT 10
    """,
    [payload["url"]],
).fetchall()
for row in rows:
    print(row)
```

---

## 15-Vertical Dataset Catalog

Snapshot metrics as of `2026-12-23` (**75,274,037,638 rows** / **559.86 GB** compressed Parquet across **59 live tables** and **39 historical backfill archives**):

| Vertical | Slug | Live Tables | Total Rows | Compressed Size |
| :--- | :--- | :--- | ---: | ---: |
| [US Power Grid & ISO Markets](https://altdatafeed.com/datasets/us-power-grid-iso) | `us-power-grid-iso` | `iso_fuel_mix`, `iso_lmp_prices`, `iso_load_reserves` | 947.0M | 3.26 GB |
| [US Utility Power Outages](https://altdatafeed.com/datasets/us-utility-power-outages) | `us-utility-power-outages` | `outage_observations`, `outage_events` | 249.4M | 789.8 MB |
| [Natural Gas Pipelines & EBB Notices](https://altdatafeed.com/datasets/natural-gas-pipelines-ebb) | `natural-gas-pipelines-ebb` | `natgas_ebb_notice_revisions`, `natgas_ebb_active_notices` | 6.4M | 43.2 MB |
| [Refinery Upsets & Industrial Flaring](https://altdatafeed.com/datasets/us-refinery-upsets-emissions) | `us-refinery-upsets-emissions` | `refinery_upset_revisions`, `refinery_open_incidents` | 6.8M | 211.7 MB |
| [Utility Hosting Capacity & Interconnection](https://altdatafeed.com/datasets/utility-interconnection-queues) | `utility-interconnection-queues` | `ica_load_queue_revisions`, `ica_feeder_revisions`, `ica_substation_revisions` | 7.7M | 445.7 MB |
| [EV Fast-Charging Availability & Growth](https://altdatafeed.com/datasets/ev-fast-charging-utilization) | `ev-fast-charging-utilization` | `dcfc_status_transitions`, `dcfc_evse_registry`, `dcfc_evse_current_state` | 386.8M | 1.03 GB |
| [Freight Corridors, Rail & Border Waits](https://altdatafeed.com/datasets/us-freight-corridors-border-waits) | `us-freight-corridors-border-waits` | `freight_event_transitions`, `freight_toll_prices`, `freight_road_events`, `freight_rail_delays`, `freight_truck_parking_obs`, `freight_border_waits`, `freight_rail_current_state`, `freight_chain_controls`, `freight_border_current_state`, `freight_truck_parking_sites` | 106.7M | 708.7 MB |
| [USACE Inland Waterways & Lock Outages](https://altdatafeed.com/datasets/usace-inland-waterways-locks) | `usace-inland-waterways-locks` | `hydrology_forecasts`, `lpms_lockages`, `usaspending_contracts`, `lpms_queue_snapshots`, `hydrology_daily`, `ntni_extracted`, `ntni_notices`, `ntni_snapshot_obs`, `locks_ref` | 13.3M | 70.3 MB |
| [Urban Transit, Ridership & Bikeshare](https://altdatafeed.com/datasets/urban-transit-bikeshare-mobility) | `urban-transit-bikeshare-mobility` | `mobility_transit_delay_snapshots`, `mobility_gbfs_station_obs`, `mobility_transit_alert_transitions`, `mobility_gbfs_station_current`, `mobility_gbfs_stations`, `mobility_gbfs_system_snapshots`, `mobility_transit_alerts` | 72.26B | 501.95 GB |
| [Aviation Airspace, ADS-B & FAA TFRs](https://altdatafeed.com/datasets/aviation-airspace-adsb-tfrs) | `aviation-airspace-adsb-tfrs` | `airspace_gnss_grid`, `airspace_theater_sorties`, `faa_nas_delay_events`, `faa_tfr_events`, `faa_nas_active_state` | 674.3M | 14.94 GB |
| [Commercial Real Estate Rolls & Tax Appeals](https://altdatafeed.com/datasets/commercial-real-estate-assessments-appeals) | `commercial-real-estate-assessments-appeals` | `cre_appeal_revisions`, `cre_assessment_rolls` | 322.3M | 12.61 GB |
| [US 911 Emergency Dispatch (CAD)](https://altdatafeed.com/datasets/us-911-emergency-dispatch-cad) | `us-911-emergency-dispatch-cad` | `dispatch_transitions`, `dispatch_incidents` | 288.5M | 23.42 GB |
| [Stormwater & Construction Activity Permits](https://altdatafeed.com/datasets/epa-stormwater-construction-permits) | `epa-stormwater-construction-permits` | `stormwater_enoi_revisions`, `stormwater_permit_fingerprints` | 2.2M | 217.5 MB |
| [Dam Infrastructure & Satellite Deformation](https://altdatafeed.com/datasets/dam-infrastructure-satellite-subsidence) | `dam-infrastructure-satellite-subsidence` | `opera_asset_coverage`, `opera_granule_revisions`, `nid_asset_revisions`, `opera_footprints` | 2.2M | 45.5 MB |
| [US Wildfire Perimeters & Incidents](https://altdatafeed.com/datasets/us-wildfire-perimeters-incidents) | `us-wildfire-perimeters-incidents` | `wildfire_incident_revisions`, `wildfire_active_state`, `wildfire_perimeter_revisions` | 2.8M | 112.8 MB |

> **Cumulative Snapshot Guidance:** Each `dt=YYYY-MM-DD/data.parquet` partition is a **full cumulative snapshot** of the table as of that date (not a daily incremental delta). Always read `latest.parquet` (returned by `?table=<table_name>`) or a single point-in-time `dt=YYYY-MM-DD` partition — do not glob `dt=*`.

---

## Python & DuckDB Examples

Run any script after setting `ALTDATAFEED_API_KEY`:

| Script | Verticals / Tables | What It Computes |
| :--- | :--- | :--- |
| [`examples/01_list_and_query_duckdb.py`](examples/01_list_and_query_duckdb.py) | Any `--slug` / `--table` | Lists all 15 verticals, fetches a presigned Parquet URL, prints credit headers, and runs an instant DuckDB schema + preview query. |
| [`examples/02_power_outages_benchmark.py`](examples/02_power_outages_benchmark.py) | `us-utility-power-outages` (`outage_events`) | Ranks top US utilities and states by outage event count and `peak_meters_affected`. |
| [`examples/03_cre_tax_appeals_screen.py`](examples/03_cre_tax_appeals_screen.py) | `commercial-real-estate-assessments-appeals` (`cre_appeal_revisions`) | Computes property tax appeal win rates and median reduction percentages by `source_id` and `tax_year`. |
| [`examples/04_usace_river_lock_delays.py`](examples/04_usace_river_lock_delays.py) | `usace-inland-waterways-locks` (`lpms_lockages`, `ntni_extracted`) | Summarizes barge lock traffic and wait times by `river_name` & `lock_name`, plus active lock restrictions. |
| [`examples/05_grid_iso_lmp_and_ev_dcfc.py`](examples/05_grid_iso_lmp_and_ev_dcfc.py) | `us-power-grid-iso` (`iso_lmp_prices`) & `ev-fast-charging-utilization` (`dcfc_evse_registry`) | Counts negative-LMP intervals (`lmp_usd_mwh < 0`) by ISO and summarizes DC fast-charging port counts by country. |

```bash
python3 examples/01_list_and_query_duckdb.py --slug us-utility-power-outages --table outage_events
python3 examples/02_power_outages_benchmark.py
python3 examples/03_cre_tax_appeals_screen.py
python3 examples/04_usace_river_lock_delays.py
python3 examples/05_grid_iso_lmp_and_ev_dcfc.py
```

---

## REST API v1 & Credit Pricing

- **Base URL:** `https://altdatafeed.com/api/v1`
- **Authentication:** `Authorization: Bearer adf_...`
- **Metering Headers:** Every response returns `X-Credits-Cost` and `X-Credits-Remaining`. Requests exceeding your credit balance return HTTP `402 Payment Required` with zero deduction and a `topup_url`.

### Endpoints

| Endpoint | Cost | Description |
| :--- | :--- | :--- |
| `GET /api/v1/datasets` | 1 credit | List all 15 verticals with live row counts, byte sizes, and endpoint links. |
| `GET /api/v1/datasets/:slug` | 1 credit | Full live table schemas, download credit estimates, sample rows, and backfill manifests (`?include_backfill_files=1` lists individual partition keys). |
| `GET /api/v1/datasets/:slug/download` | `max(1, ceil(bytes / 10 MiB))` credits | Returns a 15-minute presigned S3 HTTPS URL for `?table=<table_name>` or `?key=<s3_key>`. |

### Paid-Only Credit Pricing (All 15 Verticals Included)

No free tier — full SQL schemas and 8-row live production previews are published upfront on every dataset page.

| Monthly Plan | Price | Monthly Credits | Highlights |
| :--- | ---: | ---: | :--- |
| **Starter** | $49 / mo | 5,000 | All 15 verticals, REST API + signed Parquet downloads, self-serve top-ups |
| **Pro** | $199 / mo | 25,000 | Full 75B+ row historical archive backfills, higher concurrency |
| **Scale** | $499 / mo | 75,000 | Multi-strategy daily archive pulls, multiple scoped API keys, direct support |

**Non-Expiring Top-Up Packs:**
- **2,000 credits** — $25 ($12.50 / 1k)
- **10,000 credits** — $99 ($9.90 / 1k)
- **35,000 credits** — $299 ($8.54 / 1k)

---

## MCP Server (`altdatafeed-mcp`)

Give **Claude Desktop**, **Claude Code**, or **Cursor** direct access to discover datasets, inspect schemas, and generate presigned Parquet URLs + ready-to-run DuckDB SQL.

### Build Locally

```bash
cd mcp-server
npm install && npm run build
```

### Exposed Tools

1. `list_datasets` — Calls `GET /api/v1/datasets` and returns all 15 verticals with credit usage headers.
2. `inspect_dataset` — Takes `{ slug, include_backfill_files? }`, calls `GET /api/v1/datasets/{slug}`, returns schemas, row counts, byte sizes, and download credit estimates.
3. `get_download_url` — Takes `{ slug, table?, key? }`, calls `GET /api/v1/datasets/{slug}/download`, returns the 15-minute presigned S3 Parquet URL, ready-to-run DuckDB SQL, and remaining credits (with clear `402` top-up guidance if balance is low).

### Claude Desktop / Claude Code / Cursor Config

Add to `claude_desktop_config.json`, `.mcp.json` (Claude Code), or `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "altdatafeed": {
      "command": "node",
      "args": ["/absolute/path/to/altdatafeed-examples/mcp-server/dist/index.js"],
      "env": {
        "ALTDATAFEED_API_KEY": "adf_your_api_key_here"
      }
    }
  }
}
```

See [`mcp-server/README.md`](mcp-server/README.md) for optional `ALTDATAFEED_BASE_URL` configuration and tool argument details.

---

## License

MIT License — see [`LICENSE`](LICENSE).
