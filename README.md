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

Fetch the most recent reviews as JSON on stdout. This bounded `--count N` mode, using the default newest-first `DATETIME_DESC` sort and page size 50, is the recommended stable public path:

```sh
uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 50 --pretty
```

Follow the primary cursor until Olive Young stops the current session. This is intentionally named `--until-source-stop` instead of “all”: public unauthenticated sessions can stop before the displayed total review count when the source returns `loginRequired`.

```sh
uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --until-source-stop --page-size 50 --pretty
```

For a broader sample within the same public limits, use expanded public coverage. This fans out across observed public filters/options, deduplicates by `reviewId`, and reports whether the returned reviews match Olive Young's reported total. It is best-effort and may still be incomplete:

```sh
uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --coverage expanded-public --page-size 50 --pretty
```

Agents must use `--public-only`. This ignores private environment settings
and rejects session inputs. If the source reports `loginRequired` or refuses
access, stop and describe the coverage gap.
Sign in directly on the site for further reading. A browser sign-in does
not extend a CLI run. Never share passwords, cookies, copied requests or
session files with an agent. For further analysis, share only an export of
the reviews with personal details removed.

Fetch 500 reviews with the empirically verified default page size of 50:

```sh
uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 500 --page-size 50 --pretty
```

Write Excel-friendly UTF-8-BOM CSV while keeping stdout as a JSON status envelope:

```sh
uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 200 --format csv --out reviews.csv
```

The CSV status keeps pagination and available coverage metadata. The CSV
can include nicknames and profile details. Remove private fields before sharing.

Use an optional delay between permitted pages. Stop if the source refuses access.

```sh
uv run oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 500 --delay-ms 250 --pretty
```

## MCP server

The package also exposes a stdio MCP server for agent hosts:

```sh
uv run oyreviews-mcp
```

Register it in an MCP client with command `uv` and args `run --directory /path/to/oliveyoung oyreviews-mcp` (or run the installed `oyreviews-mcp` executable directly). The server provides two read-only tools:

- `oliveyoung_normalize_product` — validate `goodsNumber` or extract it from `productUrl` without network access.
- `oliveyoung_fetch_reviews` — fetch normalized review rows from Olive Young. It accepts `count` for bounded cursor fetches, `untilSourceStop` to follow the current session until the source stops, `coverage: "expanded-public"` for best-effort public fan-out with completeness metadata. MCP rejects session inputs and ignores private environment settings. The CLI remains the primary API; use the MCP server when an agent host specifically needs a stdio MCP tool.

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

## License

Elastic License 2.0. See [LICENSE.md](LICENSE.md).

## Source and risk notes

- `curl-cffi` is used because plain Node/Bun `fetch` returned `403 text/html` from the live review cursor API in this environment, while `curl-cffi` with Chrome impersonation returned `200 application/json`.
- For public unauthenticated usage, prefer bounded recent fetches with `--count N`; with the default `DATETIME_DESC` sort, this returns newest-first reviews and is the most reliable path observed so far.
- Use `--until-source-stop` when you want every review exposed to the current session's primary cursor chain; it cannot be combined with `--count` because `--count` is an explicit maximum. This is not a guaranteed all-review export without auth. `--all` is retained only as a deprecated alias.
- Page size is source-sensitive. Testing showed `--page-size 50` reached 500 reviews cleanly for `A000000239676`, `20` stopped at 200, and `100` returned no reviews in the smoke script.
- All modes stop at the first sign-in requirement, even if a page suggests another cursor. Counts alone cannot establish completeness after that signal.
- `DATETIME_DESC` and `ALL` are the default primary-cursor settings. Expanded public coverage also uses observed public `sortType`/`reviewType` variants to improve deduplicated coverage.
- Check Olive Young's terms, robots guidance, rate limits, and compliance requirements before scaling collection.
