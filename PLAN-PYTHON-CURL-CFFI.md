# Python curl-cffi Olive Young reviews migration

## Goal

Migrate the current Olive Young reviews project from the TypeScript/Bun direct-fetch implementation to a Python project that uses `curl-cffi` for live Olive Young review retrieval. The migration is needed because plain Node/Bun `fetch` receives `403 text/html` from the live review cursor API, while `curl-cffi` with Chrome impersonation successfully retrieves JSON reviews.

## Handoff summary

The current repository contains a committed TypeScript/Bun implementation with an `oyreviews` CLI, a runtime-neutral TypeScript `./toolset` export, product normalization, cursor pagination, review normalization, CSV output, tests, and README docs. It was committed as `96a3d02 feat: add Olive Young reviews tool`.

Live testing showed that the built TypeScript CLI fails against Olive Young's cursor review API with a structured `OliveYoungSourceError`: HTTP `403`, `text/html`, source URL `https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor`. This appears to be a transport/TLS-fingerprint issue rather than a cursor or JSON parsing bug.

A temporary `curl-cffi` proof of concept in `.tmp/` succeeded using `requests.Session(impersonate="chrome")`, warmup GETs to the Olive Young homepage and product page, then POSTing JSON to the cursor endpoint. Tests against goods number `A000000239676` returned `200 application/json` reliably.

Important live observations:

- 3 fresh `curl-cffi` sessions each returned 20 reviews on the first page.
- 3-page pagination in one session returned 60 reviews with no duplicate review IDs.
- Fetching 500 reviews with page size `50` succeeded both with delay and without delay:
  - delay `0.25s`: 10 pages, 500 unique reviews, 0 duplicates, 0 errors, about 4.87s.
  - delay `0s`: 10 pages, 500 unique reviews, 0 duplicates, 0 errors, about 1.86s.
- Page size matters:
  - `size=20` stopped at 200 reviews for this product even though earlier pages had `hasNext=true`.
  - `size=50` paginated past 200 and reached 500 cleanly.
  - `size=100` returned 0 reviews in the smoke script.

The user now explicitly wants to migrate to a Python project using `curl-cffi`, and wants a delay flag only as optional. CLI help/description should explain using delay when the server rejects short sequential systematic requests.

## Decisions already made

- Use Python as the project implementation language going forward.
- Retire the original runtime-neutral TypeScript `./toolset` SDK requirement.
- Remove the TypeScript/Bun implementation entirely during the migration rather than keeping a compatibility wrapper.
- Use `uv` for Python project/dependency tooling.
- Use `curl-cffi` as the live HTTP transport.
- Use Chrome impersonation via `curl_cffi.requests.Session(impersonate="chrome")` unless implementation evidence suggests a better impersonation target.
- Keep a warmup flow before cursor API calls:
  - GET `https://www.oliveyoung.co.kr/`
  - GET `https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=<GOODS_NUMBER>`
  - POST `https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor`
- Keep delay optional, not required by default.
- Add CLI help text for the delay flag explaining that it can be used when the server rejects short sequential systematic requests.
- Prefer page size `50` for bulk fetching based on live tests; expose page size as an optional CLI flag with default `50`, and avoid `100` unless revalidated.
- Gate live tests behind an environment variable so normal test runs do not make real Olive Young requests.
- Tighten `--product-url` validation to Olive Young hosts; users with only an ID should use `--goods-number`.
- Preserve structured failure output and recovery guidance from the current CLI behavior where practical, with clear retry guidance when validation or source requests fail.
- Keep generated/runtime artifacts ignored. Current `.gitignore` already ignores `.tmp/`, `dist/`, `node_modules/`, env files, logs, CSV outputs, `.pi/`, and `skills-lock.json`.

## Scope

### In scope

- Replace the current TypeScript/Bun implementation with a Python project structure.
- Implement product URL / goods number normalization equivalent to the current behavior.
- Implement `curl-cffi` session warmup and cursor pagination.
- Implement review normalization equivalent to the current output fields where practical.
- Implement CLI commands equivalent to the current public behavior:
  - `normalize-product`
  - `fetch-reviews`
- Support JSON output to stdout as one structured object for success and failure.
- Support CSV export behavior if preserving the existing CLI contract; stdout should remain a structured JSON envelope when writing CSV to a file.
- Add an optional delay flag, likely `--delay-ms`, with help text recommending it for server rejection of short sequential systematic requests.
- Add tests for validation, CLI JSON envelopes, client pagination using mocked transport, and normalization.
- Update README and package metadata/build/test instructions for Python.

### Out of scope

- Browser automation fallback as the normal path.
- Further Node/Bun TLS impersonation research.
- Publishing or packaging decisions beyond making the local Python CLI/test workflow usable.
- Aggressive retry/backoff behavior unless needed to preserve structured recovery from source failures.
- Bypassing site protections beyond using `curl-cffi` as the selected transport.

## Implementation plan

- [x] Create a `uv`-managed Python project, with `pyproject.toml` and a console script entry point for `oyreviews`.
- [x] Remove the TypeScript/Bun files outright; do not keep a compatibility wrapper or the `./toolset` SDK.
- [x] Create Python package modules for product parsing, review normalization, cursor client, error types, and CLI rendering.
- [x] Add `curl-cffi` as a runtime dependency.
- [x] Port product normalization from `src/product.ts`, including goods number format `A` + 12 digits and strict Olive Young product URL host validation.
- [x] Implement a `CurlCffiOliveYoungReviewsClient` with Chrome impersonation, warmup requests, cursor POSTs, timeout handling, deduplication, and pagination.
- [x] Add an optional page-size CLI flag, likely `--page-size`, defaulting to `50`; document that `50` is the empirically verified default and larger values should be used cautiously.
- [x] Add an optional CLI delay flag, likely `--delay-ms`, defaulting to `0`; help text should say to use it if the server rejects short sequential systematic requests.
- [x] Preserve JSON stdout envelopes for CLI success/failure and stderr only for diagnostics.
- [x] Preserve structured errors for non-JSON responses, HTTP failures, validation failures, and exhausted/rejected source responses.
- [x] Preserve CSV export behavior if keeping the current CLI contract: require `--out` for CSV so stdout remains JSON.
- [x] Port tests from the TypeScript implementation to Python tests with mocked transport/session behavior.
- [x] Add a gated live test or documented smoke command for `A000000239676`, including 500-review smoke guidance.
- [x] Update `README.md` to describe Python setup, CLI usage, optional delay guidance, and the `curl-cffi` transport rationale.
- [x] Run local validation and a live smoke test.

## Likely files and areas

- `package.json`: current TypeScript/Bun package metadata; likely replaced or removed during Python migration.
- `bun.lock`: current Bun lockfile; likely removed if fully migrating away from Bun.
- `tsconfig.json`, `tsconfig.build.json`: current TypeScript config; likely removed if fully migrating away from TypeScript.
- `scripts/build-cli.ts`: current TypeScript build script; likely removed or replaced by Python packaging commands.
- `src/cli.ts`: current CLI behavior and JSON envelope contract to port.
- `src/client.ts`: current warmup, cursor payload, pagination, dedupe, and source error behavior to port.
- `src/product.ts`: current goods number and product URL parsing behavior to port and possibly tighten.
- `src/reviews.ts`: current review normalization and CSV behavior to port.
- `src/toolset.ts`: current neutral TypeScript toolset surface; remove it as part of retiring the TypeScript SDK requirement.
- `test/cli.test.ts`, `test/client.test.ts`, `test/toolset.test.ts`: current behavior coverage to translate into Python tests.
- `README.md`: update for Python setup, CLI commands, `curl-cffi`, and optional delay guidance.
- `.gitignore`: already suitable for temp files and generated artifacts; revisit if Python build/cache paths need adding, such as `.venv/`, `__pycache__/`, `.pytest_cache/`, `*.egg-info/`, `build/`, and `dist/`.
- New Python project files to identify during implementation: likely `pyproject.toml`, package directory such as `oliveyoung_reviews/`, and Python tests under `tests/`.

## Validation

Current known validation commands from the TypeScript project:

```bash
bun run typecheck
bun test
bun run build
node dist/cli.js normalize-product --product-url 'https://example.com/item?goodsNo=A000000239676' --pretty
node dist/cli.js fetch-reviews --goods-number A000000239676 --count 1 --delay-ms 0 --pretty
```

For the migrated Python project, define `uv`-based validation during implementation. Expected validation should include:

```bash
uv run pytest
uv run oyreviews normalize-product --product-url 'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676' --pretty
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 1 --pretty
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 500 --pretty
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 500 --delay-ms 250 --pretty
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 500 --page-size 50 --pretty
LIVE_OLIVEYOUNG_TESTS=1 uv run pytest
```

## Risks and edge cases

- Olive Young may still reject requests depending on IP, rate, cookie state, TLS/client fingerprint, or server-side bot controls.
- Live tests should be opt-in, likely with `LIVE_OLIVEYOUNG_TESTS=1`, because they make actual requests to Olive Young and can be slower/flakier than unit tests.
- Page size is source-sensitive. Live testing showed `50` works for 500 reviews, `20` stopped at 200 for the tested product, and `100` returned 0 reviews.
- Sequential no-delay requests worked in a small 500-review test, but the delay flag should remain available for rejection or throttling cases.
- Review cursor fields must be carried exactly enough for pagination: `nextCursorId`, `nextCursorScore`, and `nextCursorCount`.
- Duplicate review IDs should be deduplicated defensively.
- CSV output must not corrupt machine-readable stdout if preserving the current CLI contract.
- Migrating to Python intentionally retires the original reusable TypeScript `./toolset` SDK requirement, so downstream users of that SDK would need a new integration path.
- Product URL host validation was previously identified as weak: the current TS parser accepts any host with a valid `goodsNo` query. Fix this during the port by accepting only Olive Young hosts and returning clear validation errors that suggest retrying with `--goods-number` when appropriate.
- CLI success envelopes currently may drop operation warnings/references; decide whether to improve this while porting.

## Open questions

None currently. Product URL validation is strict, page size is an optional flag defaulting to `50`, and live tests are opt-in behind `LIVE_OLIVEYOUNG_TESTS=1`.

## Progress notes

2026-06-13:

- Migrated the project to a `uv`-managed Python package with `pyproject.toml`, `uv.lock`, and console script `oyreviews = oliveyoung_reviews.cli:main`.
- Removed the tracked TypeScript/Bun implementation files, build script, Bun lockfile, TypeScript tests, and TypeScript package metadata.
- Added Python modules under `src/oliveyoung_reviews/`:
  - `cli.py` for JSON-envelope CLI parsing/rendering.
  - `client.py` for `curl-cffi` Chrome-impersonated warmup, cursor POSTs, pagination, dedupe, and source errors.
  - `product.py` for goods number parsing and strict Olive Young host URL validation.
  - `reviews.py` for normalization and UTF-8-BOM CSV output.
  - `errors.py` for structured validation/source error serialization.
- Added Python tests under `tests/`, including mocked client coverage, CLI envelope checks, strict foreign-host URL rejection, CSV behavior, and an opt-in live test gated by `LIVE_OLIVEYOUNG_TESTS=1`.
- Updated `README.md` for Python/uv setup, optional `--delay-ms`, optional `--page-size` defaulting to `50`, strict product URL validation, CSV export, and curl-cffi rationale.
- Updated `.gitignore` for Python artifacts such as `.venv/`, `__pycache__/`, `.pytest_cache/`, `*.egg-info/`, `build/`, and `dist/`.

Validation completed:

```bash
uv sync
uv run pytest
uv run oyreviews normalize-product --product-url 'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676' --pretty
uv run oyreviews normalize-product --product-url 'https://example.com/item?goodsNo=A000000239676' --pretty
uv run oyreviews fetch-reviews --help | grep -E -- '--page-size|--delay-ms'
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 1 --pretty
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 500 --page-size 50
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 500 --page-size 50 --delay-ms 250
LIVE_OLIVEYOUNG_TESTS=1 uv run pytest
uv run oyreviews fetch-reviews --goods-number A000000239676 --count 2 --format csv --out .tmp/reviews.csv --pretty
uv build
```

Results:

- `uv run pytest`: 12 passed, 1 skipped; live test skipped by default.
- `LIVE_OLIVEYOUNG_TESTS=1 uv run pytest`: 13 passed.
- Live `fetch-reviews --count 1`: passed with `200 application/json`, one review, page size `50`, delay `0`.
- Live 500-review no-delay smoke: passed with 500 returned, 10 pages, 0 duplicates, page size `50`, delay `0`.
- Live 500-review delayed smoke: passed with 500 returned, 10 pages, 0 duplicates, page size `50`, delay `250`.
- CSV smoke wrote `.tmp/reviews.csv` with UTF-8 BOM and returned a JSON status envelope.
- `uv build`: built source distribution and wheel successfully.

Commits created during this run:

- `feat: migrate reviews CLI to Python curl-cffi` (this migration commit; see `git log -1` for the current hash)

Remaining blockers or follow-up work: none identified for this plan.

## Next command

```text
# Plan complete; no further /progress-run command is needed.
```
