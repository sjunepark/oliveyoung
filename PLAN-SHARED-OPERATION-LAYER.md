# Shared operation layer for CLI and MCP

This completed design predates the public-only agent interface.
[Current usage](README.md) and [the skill](skills/oliveyoung-reviews/SKILL.md)
govern agent calls. MCP rejects private inputs. Agent CLI calls must use
`--public-only`, which ignores private environment settings.

## Goal

Refactor the Olive Young reviews package so the CLI and MCP server are thin adapters over one shared operation contract. The project should keep one implementation of product validation, fetch input normalization, auth material resolution, operation execution, redaction, and result envelope construction, while preserving the different UX/protocol behavior required by CLI flags/help and MCP JSON-RPC/tool responses.

## Handoff summary

The project currently exposes a Python CLI (`oyreviews`) and a stdio MCP server (`oyreviews-mcp`). The core source-fetching logic is already shared through `client.py`, `product.py`, `reviews.py`, and `errors.py`; however, the reusable operation layer currently lives inside `src/oliveyoung_reviews/cli.py`, and `src/oliveyoung_reviews/mcp_server.py` imports functions such as `normalize_fetch_reviews_input`, `fetch_reviews_operation`, and `success_envelope` from `cli.py`.

That avoids duplicating the actual review-fetching logic, but the dependency direction is wrong: MCP should not depend on CLI internals. This matters more now because the CLI/MCP feature surface includes `untilSourceStop`, deprecated `all`, `coverage=expanded-public`, `authCookie`, `authCookieFile`, `authFromCurl`, `OLIVEYOUNG_COOKIE`, strict primitive validation, and secret redaction. The target design is `cli.py -> operations.py <- mcp_server.py`, with adapter-specific UX/protocol code kept outside the shared layer.

Current known validation before this handoff: `uv run pytest` reported `43 passed, 1 skipped`.

## Decisions already made

- Do not maintain separate CLI and MCP implementations of the core logic.
- Keep `client.py` as the owner of Olive Young HTTP/session behavior, pagination, auth cookie use, and expanded public coverage fetching.
- Keep `product.py` as the owner of strict product identifier parsing and validation.
- Keep `reviews.py` as the owner of normalized review rows and CSV conversion.
- Keep `errors.py` as the owner of typed errors, structured recovery metadata, and secret-safe `actual` serialization.
- Extract a shared operation layer from `cli.py` instead of making MCP import from CLI.
- Keep CLI-only behavior in `cli.py`: help text, flag parsing, `--pretty`, `--format`, `--out`, CSV/file writing, and process exit codes.
- Keep MCP-only behavior in `mcp_server.py`: JSON-RPC handling, MCP tool names, tool schemas, annotations, and `content`/`structuredContent` wrapping.
- Preserve current public names unless a separate product decision is made:
  - CLI commands: `normalize-product`, `fetch-reviews`
  - MCP tools: `oliveyoung_normalize_product`, `oliveyoung_fetch_reviews`
- Preserve current output contract: one structured JSON envelope for CLI success/failure and the same envelope mirrored into MCP `structuredContent` plus JSON text content.
- Preserve cookie/auth redaction in both CLI and MCP outputs.
- The project currently supports Python `>=3.9`; do not add a dependency that requires a higher Python version unless explicitly changing that project constraint.

## Scope

### In scope

- Create a shared operation layer for input normalization, operation execution, and pure envelope construction.
- Keep input validation shared and session handling limited to the personal CLI.
- Centralize shared constants/defaults/ranges/allowed argument names enough to prevent CLI/MCP drift.
- Update CLI and MCP adapters to import from the shared layer instead of MCP importing from CLI.
- Update tests to reflect the new module boundaries while preserving existing behavior.
- Add a test or static check that guards against `mcp_server.py` importing from `cli.py` again.

### Out of scope

- Adding new Olive Young review-fetching features.
- Changing the CLI command names, MCP tool names, output envelope shape, or public option names.
- Rewriting the MCP server to use an external MCP SDK.
- Raising the Python version requirement.
- Changing live-network behavior, rate limits, or expanded-public coverage algorithms except as needed to preserve existing behavior.
- Deleting unrelated tracked or untracked files.

## Implementation plan

- [x] Re-read the current `cli.py`, `mcp_server.py`, tests, and relevant helpers to confirm exact current behavior before editing.
- [x] Add `src/oliveyoung_reviews/contracts.py` for shared operation constants such as command names, coverage modes, default values, integer ranges, and MCP/operation allowed argument names.
- [x] Add `src/oliveyoung_reviews/auth.py` and move shared auth helpers there:
  - file reading for cookie/cURL sources
  - cURL Cookie header extraction
  - auth cookie resolution precedence: direct cookie, cookie file, copied cURL, `OLIVEYOUNG_COOKIE`
  - empty/non-string cookie validation and recovery metadata
- [x] Add `src/oliveyoung_reviews/operations.py` and move shared operation behavior there:
  - `normalize_product_input`
  - `normalize_fetch_reviews_input`
  - `normalize_product_operation`
  - `fetch_reviews_operation`
  - shared redaction of normalized operation input
  - pure success/failure envelope builders that accept an adapter source such as `cli` or `mcp`
- [x] Keep CLI output-file handling in `cli.py`; if an output file is requested, CLI should write the file and then call the shared envelope builder with the response result it wants on stdout.
- [x] Update `cli.py` to keep only CLI UX/adapter responsibilities and import shared validation/execution/envelope helpers from `operations.py`/`auth.py`/`contracts.py`.
- [x] Update `mcp_server.py` to import only from shared modules, never from `cli.py`; keep MCP protocol and schema rendering local to `mcp_server.py`.
- [x] Update MCP schema construction to use shared constants where practical, while keeping tool descriptions and annotations MCP-specific.
- [x] Update tests that monkeypatch operation execution so they patch the new module boundary.
- [x] Add/keep tests covering:
  - CLI and MCP normalized fetch input defaults match current behavior.
  - `untilSourceStop`, `all`, and `coverage=expanded-public` validation remains unchanged.
  - only the personal CLI retains its existing private input behavior.
  - cookie-like values are redacted in CLI and MCP errors/results.
  - MCP unknown argument validation still rejects before fetch.
  - MCP no longer imports from `oliveyoung_reviews.cli`.
- [x] Run the repository test suite and lightweight CLI/MCP smoke checks.

## Likely files and areas

- `src/oliveyoung_reviews/cli.py`: currently mixes CLI adapter code with shared operation/auth/envelope logic; should become thinner.
- `src/oliveyoung_reviews/mcp_server.py`: currently imports shared behavior from `cli.py`; should depend on shared operation modules instead.
- `src/oliveyoung_reviews/client.py`: should remain the source-fetching implementation; avoid unnecessary behavior changes here.
- `src/oliveyoung_reviews/errors.py`: structured error serialization and secret redaction already live here; reuse rather than duplicating.
- `src/oliveyoung_reviews/product.py`: product id/URL validation already lives here; keep shared.
- `src/oliveyoung_reviews/reviews.py`: review normalization and CSV output helpers already live here; keep shared.
- `src/oliveyoung_reviews/contracts.py`: new shared constants/defaults/ranges/argument names.
- `src/oliveyoung_reviews/auth.py`: new shared auth resolution helpers.
- `src/oliveyoung_reviews/operations.py`: new shared operation input normalization, execution, and envelope layer.
- `tests/test_cli.py`: update imports/monkeypatches and preserve CLI behavior coverage.
- `tests/test_mcp_server.py`: update imports/monkeypatches and add boundary regression coverage.
- `README.md`: likely no user-visible change is needed unless the refactor changes documented setup or behavior; update only if necessary.

## Validation

Run normal tests:

```bash
uv run pytest
```

Run lightweight smoke checks if relevant:

```bash
uv run oyreviews --help
uv run oyreviews fetch-reviews --help
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | uv run oyreviews-mcp
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"oliveyoung_normalize_product","arguments":{"goodsNumber":"A000000239676"}}}' | uv run oyreviews-mcp
```

Do not run live network tests unless explicitly requested:

```bash
LIVE_OLIVEYOUNG_TESTS=1 uv run pytest
```

## Risks and edge cases

- Secret leakage: unknown auth/cookie-like parameters and invalid auth values must continue to redact cookie/session/token content in both CLI and MCP paths.
- Environment coupling: `OLIVEYOUNG_COOKIE` can affect tests unless tests clear it with monkeypatching.
- CLI file output is adapter-specific; moving all envelope logic blindly could accidentally move `--out`/CSV behavior into the shared layer.
- MCP schema and operation validation can drift if constants are not shared or tests do not cover both surfaces.
- `all` is a deprecated alias for `untilSourceStop`; preserve compatibility but keep language clear that this is not guaranteed exact all-review export.
- `coverage=expanded-public` intentionally ignores `count`; preserve the current validation error when combined with `count`.
- Python version remains `>=3.9`; avoid modern syntax or dependencies that break that constraint.
- Keep source-sensitive behavior in `client.py` stable unless tests or explicit requirements justify changing it.

## Open questions

- None. MCP schema copy remains hand-authored, with shared constants used for names, ranges, defaults, coverage modes, and allowed argument sets.

## Progress notes

2026-06-13:

- Inspected the existing CLI, MCP server, tests, and relevant helpers before editing.
- Added `src/oliveyoung_reviews/contracts.py` for shared command names, coverage modes, defaults, numeric ranges, and allowed argument sets.
- Added `src/oliveyoung_reviews/auth.py` for shared auth file reading, copied-cURL Cookie extraction, `OLIVEYOUNG_COOKIE` fallback, auth precedence, empty auth rejection, and auth validation errors.
- Added `src/oliveyoung_reviews/operations.py` for shared product/fetch input normalization, operation execution, input redaction, success/failure envelope construction, and unknown-command error creation.
- Refactored `src/oliveyoung_reviews/cli.py` so it keeps CLI help/parsing/output-file concerns and delegates shared behavior to `operations.py`/`contracts.py`.
- Refactored `src/oliveyoung_reviews/mcp_server.py` so it imports shared contracts and the operations module, with no dependency on `cli.py`.
- Updated tests to patch the new `operations` boundary and added a regression test that `mcp_server.py` does not import the CLI adapter.
- Existing unrelated working tree deletions were present before implementation and were not touched: `PLAN-PYTHON-CURL-CFFI.md`, `PLAN-REVIEW-COVERAGE.md`.

Validation completed:

```bash
uv run pytest
uv run oyreviews --help
uv run oyreviews fetch-reviews --help
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | uv run oyreviews-mcp
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"oliveyoung_normalize_product","arguments":{"goodsNumber":"A000000239676"}}}' | uv run oyreviews-mcp
```

Results:

- `uv run pytest`: 44 passed, 1 skipped.
- CLI help smoke checks passed.
- MCP `tools/list` smoke check returned both tools with strict schemas.
- MCP `oliveyoung_normalize_product` smoke check returned an `ok: true` structured envelope with `metadata.source = "mcp"`.

Commits created during this run:

- `refactor: share CLI and MCP operation layer` (final commit for this implementation run; see `git log -1` for the current hash)

Remaining blockers or follow-up work: none identified for this plan; implementation is complete.

## Next command

```text
# Plan complete; no further /progress-run command is needed.
```
