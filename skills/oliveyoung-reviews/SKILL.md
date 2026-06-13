---
name: oliveyoung-reviews
description: Use when an agent needs to normalize Olive Young product identifiers, fetch or export Olive Young product reviews with the oyreviews CLI, retrieve broader authenticated review coverage with Cookie/cURL session material, or briefly configure the optional MCP server.
---

# Olive Young Reviews

Use the `oyreviews` CLI as the primary API. It prints one structured JSON envelope to stdout on success or failure, so agents should parse stdout JSON instead of scraping terminal prose.

## Getting the CLI

The canonical source is the public GitHub repository: <https://github.com/sjunepark/oliveyoung>.

If you are already inside a checkout of that repository, run the CLI through `uv run`:

```sh
uv run oyreviews --help
```

If the repository is not checked out locally, use `uvx` directly from GitHub:

```sh
uvx --from git+https://github.com/sjunepark/oliveyoung.git oyreviews --help
uvx --from git+https://github.com/sjunepark/oliveyoung.git oyreviews fetch-reviews --goods-number A000000239676 --count 50 --pretty
```

For a reusable local install:

```sh
uv tool install git+https://github.com/sjunepark/oliveyoung.git
oyreviews --help
```

## Workflow

1. Inspect current help first, especially before live fetches:
   ```sh
   uv run oyreviews --help
   uv run oyreviews fetch-reviews --help
   ```
2. Normalize or validate the product identifier without network access when starting from a URL:
   ```sh
   uv run oyreviews normalize-product --product-url 'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676' --pretty
   ```
3. Choose the smallest review fetch mode that satisfies the task. For public unauthenticated use, prefer bounded recent fetches with `--count N`; with the default `DATETIME_DESC` sort this returns newest-first reviews and is the most reliable path observed so far:
   - Bounded recent sample: `uv run oyreviews fetch-reviews --goods-number A000000239676 --count 50 --pretty`
   - Current-session cursor sweep, not guaranteed all-review export without auth: `uv run oyreviews fetch-reviews --goods-number A000000239676 --until-source-stop --page-size 50 --pretty`
   - Best-effort public fan-out: `uv run oyreviews fetch-reviews --goods-number A000000239676 --coverage expanded-public --page-size 50 --pretty`
   - CSV export: `uv run oyreviews fetch-reviews --goods-number A000000239676 --count 200 --format csv --out reviews.csv`
4. Treat `pageSize=50` as the known-good default. Add `--delay-ms 250` or another modest delay if Olive Young rejects short sequential requests.

## Authenticated coverage with user-supplied session material

Public unauthenticated sessions can stop before Olive Young's displayed total when the source returns `loginRequired`. For exact or broader authenticated coverage, provide user-supplied authorized session material non-interactively:

```sh
uv run oyreviews fetch-reviews --goods-number A000000239676 --until-source-stop --cookie-file cookies.txt
uv run oyreviews fetch-reviews --goods-number A000000239676 --until-source-stop --from-curl request.curl
OLIVEYOUNG_COOKIE='OYSESSIONID=...; other=...' uv run oyreviews fetch-reviews --goods-number A000000239676 --until-source-stop
```

Agents generally cannot extract Olive Young session cookies or authenticated cURL material from browser tools; browser MCPs commonly block cookie/query-string access by design. Do not ask the user for passwords or credentials, and do not ask the user to log in through an agent-controlled browser so the agent can capture cookies. Instead, give the user this manual instruction:

> Public coverage stopped because Olive Young required login. To collect the rest: in a browser already logged in to Olive Young, open DevTools → Network, scroll the reviews until a `reviews/cursor` request appears, right-click that request → Copy as cURL, save it to a local ignored file such as `request.curl`, and re-run with `--from-curl request.curl`.

Prefer `--from-curl` or `--cookie-file` over `--cookie` so secrets do not appear in command history or transcripts. Do not print, summarize, commit, or persist cookies longer than needed. Do not navigate an agent browser directly to the JSON review API or try cross-origin in-page fetches; those paths can trigger Olive Young abnormal-access blocks.

Before running a large authenticated export, do a small smoke check such as `--count 1 --from-curl request.curl`, then switch to `--until-source-stop`.

## Output and recovery

- Successful fetches return normalized reviews under `result.reviews`, plus pagination, coverage metadata, references, and warnings.
- Failures return `ok: false` with structured `error.code`, `parameter`, `recoverable`, `retryable`, and `recoveryAction` fields when available.
- Cookie values are redacted from CLI/MCP output, but still treat local files, environment variables, shell history, and transcripts as sensitive.
- If output warnings mention incomplete coverage or `loginRequired`, explain the manual `--from-curl` handoff and retry only after the user supplies authorized session material.

## Optional MCP server

The MCP server is secondary to the CLI. Use it only when the host specifically needs stdio MCP tools:

```sh
uv run oyreviews-mcp
```

Register command `uv` with args `run --directory /path/to/oliveyoung oyreviews-mcp`, or run the installed `oyreviews-mcp` executable directly. The MCP tools mirror the CLI's structured envelopes and accept the same auth concepts as `authCookie`, `authCookieFile`, and `authFromCurl`.
