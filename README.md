# Olive Young Reviews

Python CLI for fetching Olive Young product reviews from the observed mobile cursor JSON API using `curl-cffi` Chrome impersonation.

The CLI is `oyreviews`. It warms up an Olive Young session, POSTs to `https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor`, paginates with returned cursors, deduplicates by `reviewId`, and returns normalized review rows.

## Install

This project uses `uv`.

```sh
uv sync
```

## CLI

Inspect help before running live fetches:

```sh
uv run oyreviews --help
uv run oyreviews fetch-reviews --help
```

Validate or extract a product id without network access:

```sh
uv run oyreviews normalize-product --product-url 'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676' --pretty
```

`--product-url` is intentionally strict: it accepts Olive Young hosts only. If you have only the id, use `--goods-number` instead.

Fetch reviews as JSON on stdout:

```sh
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 50 --pretty
```

Fetch every review exposed to the current session by following cursors until Olive Young returns no next page. Public unauthenticated sessions can stop before the displayed total review count when the source returns `loginRequired`:

```sh
uv run oyreviews fetch-reviews --goods-number A000000239676 --all --page-size 50 --pretty
```

If you need authenticated coverage, provide a raw `Cookie` header copied from a legitimate logged-in Olive Young browser session you are authorized to use. The cookie is sent on warmup and review API requests and is redacted from CLI/MCP output:

```sh
uv run oyreviews fetch-reviews --goods-number A000000239676 --all --page-size 50 --cookie 'OYSESSIONID=...; other=...'
# or
OLIVEYOUNG_COOKIE='OYSESSIONID=...; other=...' uv run oyreviews fetch-reviews --goods-number A000000239676 --all
```

Fetch 500 reviews with the empirically verified default page size of 50:

```sh
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 500 --page-size 50 --pretty
```

Write Excel-friendly UTF-8-BOM CSV while keeping stdout as a JSON status envelope:

```sh
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 200 --format csv --out reviews.csv
```

Use an optional delay if Olive Young rejects short sequential systematic requests:

```sh
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 500 --delay-ms 250 --pretty
```

## MCP server

The package also exposes a stdio MCP server for agent hosts:

```sh
uv run oyreviews-mcp
```

Register it in an MCP client with command `uv` and args `run --directory /path/to/oliveyoung oyreviews-mcp` (or run the installed `oyreviews-mcp` executable directly). The server provides two read-only tools:

- `oliveyoung_normalize_product` — validate `goodsNumber` or extract it from `productUrl` without network access.
- `oliveyoung_fetch_reviews` — fetch normalized cursor-paginated review rows from Olive Young. It accepts `count` for bounded fetches, `all` for every review exposed to the current session, and optional `authCookie` for a user-provided legitimate logged-in session; the cookie value is redacted from results.

MCP tool results mirror the CLI JSON envelope in `structuredContent` and as JSON text content. Validation failures are returned as tool errors with the same structured recovery fields used by the CLI.

## Output contract

Commands print exactly one structured JSON object to stdout on success and failure. Help text is the only non-JSON stdout mode. Stderr is reserved for diagnostics and should not be needed for normal machine parsing.

Success envelopes include:

- `ok: true`
- `command`
- normalized `input`
- operation `result`
- `metadata`
- top-level `references`
- top-level `warnings`

Failure envelopes include:

- `ok: false`
- `command`
- structured `error` with retry/recovery guidance when available
- `metadata`
- `warnings`

## Tests

Run normal tests without live network requests:

```sh
uv run pytest
```

Run opt-in live tests that make actual Olive Young requests:

```sh
LIVE_OLIVEYOUNG_TESTS=1 uv run pytest
```

## Source and risk notes

- `curl-cffi` is used because plain Node/Bun `fetch` returned `403 text/html` from the live review cursor API in this environment, while `curl-cffi` with Chrome impersonation returned `200 application/json`.
- Use `--all` when you want every review exposed to the current session; it cannot be combined with `--count` because `--count` is an explicit maximum.
- Page size is source-sensitive. Testing showed `--page-size 50` reached 500 reviews cleanly for `A000000239676`, `20` stopped at 200, and `100` returned no reviews in the smoke script.
- For `A000000239676`, Olive Young reported 2,112 total reviews through its product stats/options APIs, while the unauthenticated cursor endpoint returned 10 pages of 50 and then `loginRequired`. The official review web component uses the same cursor endpoint and stops loading more once `loginRequired` is set, so this is a source session gate rather than a local pagination-loop bug.
- `DATETIME_DESC` and `ALL` are verified. Other `sortType` and `reviewType` values are passed through but unverified.
- Check Olive Young's terms, robots guidance, rate limits, and compliance requirements before scaling collection.
