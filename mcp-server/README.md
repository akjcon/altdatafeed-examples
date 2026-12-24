# `altdatafeed-mcp`

Model Context Protocol (MCP) server for the **[AltDataFeed](https://altdatafeed.com)** REST v1 API over stdio transport.

Gives AI coding and research assistants (Claude Desktop, Claude Code, Cursor) structured access to list all 15 physical-world alternative data verticals, inspect Parquet table schemas and download credit costs, and generate 15-minute presigned S3 Parquet URLs with ready-to-run DuckDB SQL.

## Build

Requires Node.js >= 18.

```bash
npm install
npm run build
```

## Configuration

| Environment Variable | Required | Default | Description |
| :--- | :--- | :--- | :--- |
| `ALTDATAFEED_API_KEY` | Yes | — | Paid AltDataFeed API key (`adf_...`) from https://altdatafeed.com/dashboard |
| `ALTDATAFEED_BASE_URL` | No | `https://altdatafeed.com` | Override API origin for local testing or custom proxies |

### Claude Desktop / Claude Code / Cursor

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

## Tools

### 1. `list_datasets`
Calls `GET /api/v1/datasets` (1 credit) and returns all 15 verticals with live table counts, row counts, byte sizes, and `credits_cost` / `credits_remaining`.

### 2. `inspect_dataset`
Calls `GET /api/v1/datasets/{slug}` (1 credit) and returns exact SQL schemas, row counts, compressed sizes, download credit estimates, sample rows, and historical backfill manifests.

Arguments:
- `slug` (`string`, required) — e.g. `us-power-grid-iso`
- `include_backfill_files` (`boolean`, optional) — enumerate individual historical backfill partition keys and credit costs

### 3. `get_download_url`
Calls `GET /api/v1/datasets/{slug}/download` (`max(1, ceil(bytes / 10 MiB))` credits) and returns a 15-minute presigned S3 Parquet URL, ready-to-run DuckDB SQL, and remaining credit balance. If your credit balance is too low, surfaces a clear `402 Payment Required` message with the top-up link.

Arguments:
- `slug` (`string`, required) — vertical slug
- `table` (`string`, optional) — live table name (resolves to `latest.parquet`)
- `key` (`string`, optional) — explicit S3 object key under `silver/<asset>/...` (provide either `table` or `key`)
