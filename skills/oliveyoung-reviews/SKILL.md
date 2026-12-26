---
name: oliveyoung-reviews
description: Use when an agent needs to normalize Olive Young product identifiers, fetch or export public product reviews with the oyreviews CLI, explain partial coverage, or configure the optional MCP server.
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
uvx --from git+https://github.com/sjunepark/oliveyoung.git oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 50 --pretty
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
3. Use `--public-only` on every fetch. If the flag is missing, stop and report
   the outdated CLI. Prefer a bounded sample with `--count N`. The default
   `DATETIME_DESC` sort gives the newest reviews first.
   - Bounded recent sample: `uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 50 --pretty`
   - Cursor sweep up to the source limit: `uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --until-source-stop --page-size 50 --pretty`
   - Best-effort public fan-out: `uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --coverage expanded-public --page-size 50 --pretty`
   - CSV export: `uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 200 --format csv --out reviews.csv`
4. Report the returned count, the displayed total if available, the collection
   mode, and any warnings. Only describe coverage as complete when the response
   establishes it. A cursor ending alone does not establish completeness.

## Incomplete results

Stop at `loginRequired` or an access refusal. Report the partial result and
leave sign-in to the user on Olive Young's website. A browser sign-in does
not authorize access to session data or guarantee further CLI coverage.
Do not ask for passwords, cookies, session files or copied requests. Do not
use browser tools to obtain them. Do not navigate an agent browser directly to the JSON review API.
If the user wants help with additional reviews, accept a review-only export
with private data removed.

Use `result.reviews` for JSON. For CSV, read `result.reviewCount`, pagination,
coverage when present and the envelope warnings. CSV rows can contain
nicknames and profile details. Remove private fields before sharing any export.

For failures, inspect
`error.code`, `parameter`, `recoverable`, `retryable` and `recoveryAction`.
Keep the same access boundary when following recovery advice.

## Optional MCP server

The MCP server is secondary to the CLI. Use it only when the host specifically needs stdio MCP tools:

```sh
uv run oyreviews-mcp
```

Register command `uv` with args `run --directory /path/to/oliveyoung oyreviews-mcp`, or run the installed `oyreviews-mcp` executable directly. Use only public, non-sensitive inputs. The same stop and reporting rules apply.
