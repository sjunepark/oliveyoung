# Review coverage and agent-friendly auth

## Goal

Make review collection semantics clear for agent users and support the best practical paths for high-coverage Olive Young review exports without implying that unauthenticated public access can always return every displayed review.

The CLI should distinguish between:

- fetching reviews from the primary cursor API until the source stops the current session;
- exact/full collection when an authenticated session is provided non-interactively;
- best-effort expanded public collection with explicit coverage metrics when no auth is available.

## Handoff summary

Live debugging showed that the current primary cursor endpoint is working as implemented, but Olive Young gates unauthenticated sessions. For product `A000000239676`, Olive Young reports `2,112` reviews via public product stats/options APIs, while the unauthenticated cursor chain returns `10 x 50 = 500` reviews and then `loginRequired: true` with an empty next page. Olive Young's own review web component uses the same cursor endpoint and stops loading more when `loginRequired` appears.

Further probing suggests the block is a per-cursor-chain/session exposure gate, not a simple absolute cutoff by review age. Arbitrary older `cursorId` values can seek into older windows, but shipping cursor-id probing as a bypass of `loginRequired` is not recommended. Public endpoint fan-out can improve coverage: option partitions, related option partitions, sort/review type variants, and the photo-review + detail endpoints reached about `2,022 / 2,112` unique reviews in one test, but still missed `90`. Therefore public-only collection can be useful but should be reported as incomplete/best-effort.

The users of this CLI are often agents and may not have browser access. Browser-driven login should not be the primary auth story. Prefer non-interactive secret injection (`--cookie`, `OLIVEYOUNG_COOKIE`, planned `--cookie-file`, planned `--from-curl`) over opening a browser. A managed browser login flow may be optional later, but should not be required or used as the core robust path.

Current working tree note: earlier work added `--all` and `--cookie`/`authCookie` support in `src/oliveyoung_reviews/client.py`, `src/oliveyoung_reviews/cli.py`, `src/oliveyoung_reviews/mcp_server.py`, tests, and `README.md`. Before implementing this plan, inspect the current diff and decide whether to keep, rename, or deprecate `--all` in favor of clearer wording.

## Decisions already made

- Do not promise exact “all reviews” from unauthenticated public APIs.
- Do support exact/full collection when the caller supplies legitimate authenticated session material non-interactively.
- Do not make “open default browser and steal/read its cookies” a supported path; it is brittle and crosses a sensitive browser-profile privacy boundary.
- Do not make cursor-id seek probing the official workaround for `loginRequired`; it may bypass source gating and can miss boundary reviews.
- Public expanded collection, if implemented, must report `reportedTotal`, `returnedCount`, `coveragePercent`, `complete`, and a clear missing/gating reason.
- Help text should be written for agents: avoid ambiguous names like `--all` when the source can stop before the displayed total.
- Preferred replacement for current unbounded cursor behavior is `--until-source-stop`; keep `--all` only as a deprecated alias if compatibility matters.
- Expanded public collection should use `--coverage expanded-public`, with default `--coverage cursor`.
- Implement expanded public coverage in the next implementation pass, not only auth/help cleanup.

## Scope

### In scope

- Rename or clarify the unbounded cursor option so it means “follow until Olive Young stops this session,” not “guaranteed all reviews.”
- Add or refine auth options suitable for non-interactive agents:
  - keep `--cookie` / `OLIVEYOUNG_COOKIE` if already present;
  - add `--cookie-file` if useful;
  - add `--from-curl` / `--headers-from-curl` to import a copied authenticated request if useful.
- Design a clear API for best-effort public expansion without confusing it with exact all-review export.
- Add coverage metadata and warnings when the reported total is greater than returned unique reviews.
- Update CLI help, README, and MCP tool descriptions so agents understand what each mode guarantees.
- Add unit tests for option parsing, redaction, coverage metadata, and warning/help text.

### Out of scope

- Browser automation/login as the primary auth mechanism.
- Reading cookies from a user's default browser profile.
- Shipping arbitrary cursor-id jumping as a `loginRequired` bypass.
- Guaranteeing 100% public unauthenticated coverage.
- Committing, pushing, or publishing packages unless explicitly requested.

## Implementation plan

- [x] Inspect current working tree diffs from the prior `--all`/auth work and decide whether to preserve, rename, or deprecate existing flags.
- [x] Update the public CLI surface:
  - [x] Keep default `fetch-reviews --count N` for a bounded primary-cursor fetch.
  - [x] Use `--until-source-stop` for unbounded current-session cursor fetching.
  - [x] Keep `--all` as a deprecated alias that maps to `--until-source-stop` and help-documents clearer semantics.
  - [x] Add `--coverage <cursor|expanded-public>`, defaulting to `cursor`.
  - [x] Ensure `--coverage expanded-public` says it is best-effort public coverage, not exact all reviews.
- [x] Implement non-interactive auth ergonomics:
  - [x] keep/pass raw cookie via `--cookie` and `OLIVEYOUNG_COOKIE`;
  - [x] add `--cookie-file <path>` for secrets managed by agents or CI;
  - [x] add `--from-curl <path>` to parse a copied authenticated request and extract only relevant cookie/header values.
- [x] Ensure auth material is redacted in all success/failure envelopes, MCP `structuredContent`, logs, and tests.
- [x] Implement expanded public coverage collection behind `--coverage expanded-public`:
  - [x] fetch reported total from stats/options endpoints;
  - [x] collect primary cursor results;
  - [x] collect per-option and related-option partitions where public counts are below the gate;
  - [x] collect useful sort/reviewType variants for primary and large related-option partitions;
  - [x] collect photo-review coverage through observed `reviewType=PHOTO` cursor partitions; the review-detail helper exists for future dedicated photo endpoint hydration if a stable photo overview endpoint is added;
  - [x] dedupe by `reviewId` and report coverage.
- [x] Update warnings so unauthenticated `loginRequired` says coverage is incomplete and recommends auth secret injection, not browser login.
- [x] Update README, CLI help, and MCP schema descriptions with examples for bounded fetch, source-stop fetch, authenticated fetch, and expanded public coverage.
- [x] Add/update tests for parsing conflicts, env/file/curl auth precedence, redaction, coverage reporting, and help text.
- [x] Run validation.

## Likely files and areas

- `src/oliveyoung_reviews/client.py`: cursor request loop, session headers/cookie handling, warnings, pagination metadata, possible expanded collection helpers.
- `src/oliveyoung_reviews/cli.py`: flag names, parsing, validation, env/file/curl auth sources, redaction, help text.
- `src/oliveyoung_reviews/mcp_server.py`: MCP argument allowlist/schema/descriptions for agent-facing use.
- `tests/test_client.py`: cursor loop, auth header propagation, loginRequired warnings, coverage metadata.
- `tests/test_cli.py`: CLI parsing, flag conflicts, help text, redaction, env/file auth behavior.
- `tests/test_mcp_server.py`: MCP schema and structured output redaction.
- `README.md`: user/agent examples and honest explanation of source gating.
- `tests/test_live.py`: optional live coverage smoke tests if existing live-test conventions are extended.

## Validation

Run normal tests without live network requests:

```bash
uv run pytest
```

Run focused tests during iteration:

```bash
uv run pytest tests/test_cli.py tests/test_client.py tests/test_mcp_server.py
```

Optional live tests, only when intentionally making real Olive Young requests:

```bash
LIVE_OLIVEYOUNG_TESTS=1 uv run pytest
```

## Risks and edge cases

- The term “all” is misleading for agents because Olive Young can stop unauthenticated sessions before the displayed total; prefer source-stop/coverage wording.
- Auth cookies may expire or be bound to device/session/user-agent details. The CLI should surface `loginRequired` even when auth is provided.
- `--from-curl` parsing can accidentally ingest sensitive unrelated headers; parse minimally and redact aggressively.
- Public expanded mode may be slow and source-sensitive; it must include delay/rate-limit guidance and should be opt-in.
- Public endpoint shapes may change; expanded coverage should degrade with warnings instead of silently claiming success.
- Cursor-id seeking can retrieve older windows but is not a robust or recommended official bypass of login gating.
- Agents may run in CI or sandboxed environments; avoid browser dependencies in the primary path.

## Open questions

None. `--all` remains as a deprecated compatibility alias for `--until-source-stop`.

## Progress notes

- Implemented `--until-source-stop`, `--coverage <cursor|expanded-public>`, `--cookie-file`, and `--from-curl` in the CLI.
- Updated MCP schema/argument allowlist/descriptions for `untilSourceStop`, `coverage`, `authCookieFile`, and `authFromCurl`; `all` remains as a deprecated alias.
- Added expanded public coverage in the client using stats/options endpoints, primary cursor, option/related-option partitions, observed sort/review-type variants, global `reviewId` dedupe, and coverage metadata (`reportedTotal`, `returnedCount`, `coveragePercent`, `complete`, `missingCount`, `missingReason`).
- Updated warnings and README/help text to recommend non-interactive auth secret injection rather than browser login.
- Added/updated tests for source-stop naming, expanded coverage, auth file/cURL import, redaction, MCP schema, and client coverage reporting.
- Validation: `uv run pytest tests/test_client.py tests/test_cli.py tests/test_mcp_server.py` passed (`33 passed`).
- Validation: `uv run pytest` passed (`38 passed, 1 skipped`).
- Commits created: none.
- Status: plan complete; no known blockers.

## Next command

```text
/progress-run PLAN-REVIEW-COVERAGE.md
```
