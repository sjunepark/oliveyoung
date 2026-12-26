# Olive Young reviews client design notes

This historical snapshot documents response fields and the original fixture.
Use [current usage](README.md) and [the agent skill](skills/oliveyoung-reviews/SKILL.md)
for current commands, supported inputs and coverage limits.

Agent requests use public data only. Use `--public-only` in the CLI. MCP
enforces the same boundary. Stop at a sign-in prompt or access refusal,
report any public rows already collected and leave sign-in to the user.
Never ask for session data. Test with synthetic reviews and keep profile
details out of shared examples.

The original goal was a standalone Python client for structured review data
with JSON and Excel-friendly CSV output. The current client validates product
identifiers in `product.py`, handles source responses in `client.py` and
normalizes rows and exports in `reviews.py`. The CLI and MCP adapters share
`operations.py`.

## Original API contract

```text
POST https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor
Content-Type: application/json
```

Request body:

```json
{
  "goodsNumber": "A000000239676",
  "size": 20,
  "sortType": "DATETIME_DESC",
  "reviewType": "ALL",
  "cursorId": null,
  "cursorScore": null,
  "cursorCount": null
}
```

Request fields:

| field | type | notes |
|---|---|---|
| `goodsNumber` | string | product id, e.g. `A000000239676`. From the `goodsNo` URL param. |
| `size` | int | page size. `20` works well; larger may be capped server-side **[to verify]**. |
| `sortType` | string | `DATETIME_DESC` = 최신순 (newest first) **[verified]**. Ranked sorts presumably exist and use `cursorScore`/`cursorCount` — names **[to verify]** (likely something like `RECOMMEND_*` / `SCORE_*`). |
| `reviewType` | string | `ALL` **[verified]**. Other filters (e.g. photo-only) **[to verify]**. |
| `cursorId` | int \| null | `null` on first page; then echo back `nextCursorId`. |
| `cursorScore` | num \| null | `null` for `DATETIME_DESC`; used by ranked sorts **[assumed]**. |
| `cursorCount` | num \| null | `null` for `DATETIME_DESC`; used by ranked sorts **[assumed]**. |

Response (top-level keys): `status`, `code`, `message`, `pagination`, `data`, `totalCnt`,
`pageData`. (`totalCnt` came back `null` in capture — don't rely on it for a total; derive
counts yourself.) **[verified]**

`response.data` keys **[verified]**:

| key | type | notes |
|---|---|---|
| `goodsReviewList` | array | the reviews for this page |
| `hasNext` | bool | the response indicated another page might exist |
| `nextCursorId` | int | feed into next request's `cursorId` |
| `nextCursorScore` | num \| null | feed into next `cursorScore` (ranked sorts) |
| `nextCursorCount` | num \| null | feed into next `cursorCount` (ranked sorts) |
| `loginRequired` | bool | stop immediately if true |

Pages can overlap, so count unique `reviewId` values. A sign-in requirement
or refusal always ends the run, even when a response also offers a cursor.

## Original response fields

One element of `goodsReviewList`:

```jsonc
{
  "reviewId": 61385735,             // int, stable id — dedupe key
  "content": "…review text…",       // may contain \r\n; quote carefully for CSV
  "reviewScore": 5,                 // int 1–5 — AUTHORITATIVE rating (do NOT scrape stars)
  "createdDateTime": "…",           // datetime; reformat to YYYY-MM-DD (raw value can trip
                                    //   some output filters — normalize on read)
  "reviewType": "NORMAL",           // "NORMAL" (online) | "OFFLINE" (in-store/매장) | other [to verify]
  "hasPhoto": true,
  "photoReviewList": [ /* … */ ],   // length = photo count; item shape [to verify]
  "isRepurchase": false,
  "isMonthUseReview": false,        // "한 달 사용" review flags
  "isMonthOverReview": false,
  "recommendCount": 0,              // matches the UI "도움돼요/👍 0" count [assumed]
  "usefulPoint": 88,                // internal weighting (values like 8/12/24/…/1512);
                                    //   NOT the helpful-count. Likely a ranking signal. [assumed]
  "isMyReview": false,
  "isRecommended": false,
  "goodsDto": {
    "goodsNumber": "A000000239676",
    "itemNumber": "…",
    "legacyGoodsNumber": "…",
    "goodsName": "…",
    "optionName": "트리트먼트 200ml 더블기획"   // the purchased option
  },
  "profileDto": {
    "memberNickname": "torim****",  // masked by the site
    "profileImageUrl": "…",
    "reviewerRank": null,           // e.g. 464 for ranked reviewers
    "isTopReviewer": false,
    "isShutterbrity": false,        // "셔터" creator badge
    "profileKey": "…",
    "skinType": "A03",              // coded attribute (for hair products: hair/scalp type) [legend to verify]
    "skinTone": "B03",              // coded attribute [legend to verify]
    "skinTrouble": ["C08","C11"],   // coded list [legend to verify]
    "isSkinTypeMatched": false,
    "isSkinToneMatched": false
  }
}
```

Suggested flattened output columns (the validated CSV uses exactly these):

```text
reviewId, date, score, nickname, reviewerRank, isTopReviewer, isShutterbrity,
skinType, skinTone, skinTrouble, optionName, recommendCount, usefulPoint,
hasPhoto, photoCount, isRepurchase, reviewType, content
```

The `skinType`/`skinTone`/`skinTrouble` codes (`A0x`, `B0x`, `C0x`) are Olive Young's
internal taxonomy. The original capture did not include the legend.

## Original fixture

A public sample for product `A000000239676` on 2026-06-13 contained 57 rows.
Of the 50 newest reviews, 45 gave five stars, three gave four stars and two
gave three stars. Eleven included photos. The displayed total was about
2,112, so this was a partial sample.

Use synthetic fixtures in tests. Include Korean text and embedded newlines.
The CSV writer uses a UTF-8 BOM, CSV quoting and CRLF line endings.

## Usage limits

Respect the site's terms, robots guidance and rate limits. A refusal ends
collection. Report the available data and the coverage gap.
