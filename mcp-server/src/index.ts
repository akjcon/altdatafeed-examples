#!/usr/bin/env node

import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const SERVER_NAME = "altdatafeed-mcp";
const SERVER_VERSION = "0.1.0";
const DEFAULT_BASE_URL = "https://altdatafeed.com";

if (process.argv.includes("--help") || process.argv.includes("-h")) {
  console.log(`${SERVER_NAME} v${SERVER_VERSION} — MCP server for AltDataFeed REST API v1

Usage:
  ALTDATAFEED_API_KEY="adf_..." node dist/index.js

Environment Variables:
  ALTDATAFEED_API_KEY   Required. Paid AltDataFeed API key (prefix: adf_).
  ALTDATAFEED_BASE_URL  Optional. API origin (default: ${DEFAULT_BASE_URL}).

Exposed MCP Tools (stdio transport):
  - list_datasets       List all 15 verticals + credit headers (1 credit)
  - inspect_dataset     Inspect table schemas, row counts & download credit costs (1 credit)
  - get_download_url    Get a 15-min presigned Parquet URL + DuckDB SQL (ceil(bytes / 10 MiB) credits)
`);
  process.exit(0);
}

function getBaseUrl(): string {
  return (process.env.ALTDATAFEED_BASE_URL || DEFAULT_BASE_URL).replace(
    /\/+$/,
    "",
  );
}

function getApiKey(): string | null {
  const key =
    process.env.ALTDATAFEED_API_KEY?.trim() ||
    process.env.ADF_API_KEY?.trim() ||
    "";
  return key.length > 0 ? key : null;
}

interface ApiCallResult<T> {
  ok: true;
  data: T;
  creditsCost: string | null;
  creditsRemaining: string | null;
}

interface ApiCallError {
  ok: false;
  message: string;
}

async function apiGet<T = Record<string, unknown>>(
  path: string,
  params?: Record<string, string | undefined>,
): Promise<ApiCallResult<T> | ApiCallError> {
  const apiKey = getApiKey();
  const baseUrl = getBaseUrl();

  if (!apiKey) {
    return {
      ok: false,
      message:
        "ALTDATAFEED_API_KEY is not set. Configure ALTDATAFEED_API_KEY in your MCP server env " +
        `(create or manage keys at ${baseUrl}/dashboard).`,
    };
  }

  const url = new URL(`${baseUrl}${path}`);
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      if (v !== undefined && v !== "") {
        url.searchParams.set(k, v);
      }
    }
  }

  let response: Response;
  try {
    response = await fetch(url, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        Accept: "application/json",
        "User-Agent": `${SERVER_NAME}/${SERVER_VERSION}`,
      },
    });
  } catch (err) {
    const detail = err instanceof Error ? err.message : String(err);
    return {
      ok: false,
      message: `Network error calling ${url.toString()}: ${detail}`,
    };
  }

  const creditsCost = response.headers.get("x-credits-cost");
  const creditsRemaining = response.headers.get("x-credits-remaining");

  let body: Record<string, unknown> | null = null;
  try {
    body = (await response.json()) as Record<string, unknown>;
  } catch {
    body = null;
  }

  if (response.status === 402) {
    const required = body?.credits_required ?? "unknown";
    const balance = body?.balance ?? creditsRemaining ?? "0";
    const topupUrl =
      typeof body?.topup_url === "string"
        ? body.topup_url
        : `${baseUrl}/dashboard`;
    return {
      ok: false,
      message:
        `Insufficient AltDataFeed credits (HTTP 402 Payment Required). ` +
        `Credits required: ${required}, current balance: ${balance}. ` +
        `No credits were deducted. Purchase a non-expiring top-up pack or upgrade your plan at: ${topupUrl}`,
    };
  }

  if (response.status === 401) {
    return {
      ok: false,
      message:
        `Authentication failed (HTTP 401). Verify that ALTDATAFEED_API_KEY is a valid paid key ` +
        `(prefix adf_) at ${baseUrl}/dashboard.`,
    };
  }

  if (!response.ok || !body) {
    const errText =
      typeof body?.error === "string"
        ? body.error
        : `HTTP ${response.status} ${response.statusText}`;
    return {
      ok: false,
      message: `AltDataFeed API error (${response.status}): ${errText}`,
    };
  }

  return {
    ok: true,
    data: body as T,
    creditsCost,
    creditsRemaining,
  };
}

const server = new McpServer({
  name: SERVER_NAME,
  version: SERVER_VERSION,
});

server.tool(
  "list_datasets",
  "List all 15 AltDataFeed physical-world alternative data verticals with live table counts, row counts, byte sizes, and API credit metering headers (costs 1 credit).",
  {},
  async () => {
    const res = await apiGet<Record<string, unknown>>("/api/v1/datasets");
    if (!res.ok) {
      return {
        isError: true,
        content: [{ type: "text", text: res.message }],
      };
    }

    const output = {
      credits_cost: res.creditsCost ? Number(res.creditsCost) : 1,
      credits_remaining: res.creditsRemaining
        ? Number(res.creditsRemaining)
        : null,
      ...res.data,
    };

    return {
      content: [{ type: "text", text: JSON.stringify(output, null, 2) }],
    };
  },
);

server.tool(
  "inspect_dataset",
  "Inspect a single AltDataFeed vertical by slug to see exact SQL table schemas, row counts, compressed byte sizes, download credit estimates, sample rows, and historical backfill manifests (costs 1 credit).",
  {
    slug: z
      .string()
      .min(1)
      .describe(
        "Dataset vertical slug (e.g. 'us-power-grid-iso', 'us-utility-power-outages', 'usace-inland-waterways-locks').",
      ),
    include_backfill_files: z
      .boolean()
      .optional()
      .describe(
        "Set true to enumerate individual historical backfill partition S3 keys and per-file download credit costs.",
      ),
  },
  async ({ slug, include_backfill_files }) => {
    const res = await apiGet<Record<string, unknown>>(
      `/api/v1/datasets/${encodeURIComponent(slug.trim())}`,
      include_backfill_files ? { include_backfill_files: "1" } : undefined,
    );

    if (!res.ok) {
      return {
        isError: true,
        content: [{ type: "text", text: res.message }],
      };
    }

    const output = {
      credits_cost: res.creditsCost ? Number(res.creditsCost) : 1,
      credits_remaining: res.creditsRemaining
        ? Number(res.creditsRemaining)
        : null,
      ...res.data,
    };

    return {
      content: [{ type: "text", text: JSON.stringify(output, null, 2) }],
    };
  },
);

server.tool(
  "get_download_url",
  "Generate a 15-minute presigned S3 Apache Parquet download URL and ready-to-run DuckDB SQL for a live table or explicit backfill S3 key. Metered at max(1, ceil(bytes / 10 MiB)) credits.",
  {
    slug: z
      .string()
      .min(1)
      .describe("Dataset vertical slug (e.g. 'us-utility-power-outages')."),
    table: z
      .string()
      .min(1)
      .optional()
      .describe(
        "Live table name (e.g. 'outage_events'). Resolves to the latest cumulative Parquet snapshot. Provide either `table` or `key`.",
      ),
    key: z
      .string()
      .min(1)
      .optional()
      .describe(
        "Explicit S3 object key under silver/<asset>/... (for dated snapshots or backfill partitions). Provide either `table` or `key`.",
      ),
  },
  async ({ slug, table, key }) => {
    const trimmedTable = table?.trim();
    const trimmedKey = key?.trim();

    if (!trimmedTable && !trimmedKey) {
      return {
        isError: true,
        content: [
          {
            type: "text",
            text: "Invalid arguments: provide either `table` (a live table name) or `key` (an explicit S3 Parquet key).",
          },
        ],
      };
    }

    const res = await apiGet<{
      url: string;
      expires_in_sec: number;
      key: string;
      bytes: number;
      credits_cost: number;
      credits_remaining: number;
    }>(`/api/v1/datasets/${encodeURIComponent(slug.trim())}/download`, {
      table: trimmedTable,
      key: trimmedKey,
    });

    if (!res.ok) {
      return {
        isError: true,
        content: [{ type: "text", text: res.message }],
      };
    }

    const signedUrl = res.data.url;
    const escapedUrl = signedUrl.replace(/'/g, "''");
    const duckdbSql = [
      "INSTALL httpfs;",
      "LOAD httpfs;",
      `SELECT * FROM read_parquet('${escapedUrl}') LIMIT 20;`,
    ].join("\n");

    const output = {
      url: signedUrl,
      expires_in_sec: res.data.expires_in_sec,
      key: res.data.key,
      bytes: res.data.bytes,
      credits_cost:
        res.data.credits_cost ??
        (res.creditsCost ? Number(res.creditsCost) : null),
      credits_remaining:
        res.data.credits_remaining ??
        (res.creditsRemaining ? Number(res.creditsRemaining) : null),
      duckdb_sql: duckdbSql,
      read_guidance:
        "Each dt=YYYY-MM-DD/data.parquet file is a full cumulative snapshot (not a daily delta). Read latest.parquet or a single dated partition; do not glob dt=*.",
    };

    return {
      content: [{ type: "text", text: JSON.stringify(output, null, 2) }],
    };
  },
);

async function main(): Promise<void> {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch((err) => {
  console.error(`[${SERVER_NAME}] Fatal startup error:`, err);
  process.exit(1);
});
