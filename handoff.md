# Handoff — Olive Young Reviews Client (yfinance-style)

> **Authored by Claude, 2026-06-13.** Everything marked **[verified]** was observed
> directly this session by intercepting and replaying oliveyoung.co.kr's own network
> requests in a browser. Items marked **[assumed]** / **[to verify]** are inferences that
> have **not** been tested and should be confirmed before you rely on them.
> Source of all API facts: live capture from `www.oliveyoung.co.kr` /
> `m.oliveyoung.co.kr` on 2026-06-13.

---

## 1. Goal

Build a small, standalone Python library/CLI — think `yfinance` but for Olive Young
(올리브영) product reviews — that pulls reviews for a given product directly from the
site's JSON API, with **no browser dependency**, and outputs clean structured data
(CSV / DataFrame / JSON).

## 2. TL;DR (read this first)

- **A browser is almost certainly not needed.** The CORS workaround that a browser forces
  on you is irrelevant server-side; CORS is a browser-only mechanism.
- The reviews come from **one cursor-paginated JSON endpoint** (Section 4).
- The endpoint is **session-gated**: a request with no cookies returns an HTML page, not
  JSON. **[verified]**
- **No bot-protection vendor detected** (no Akamai / Cloudflare / Imperva / DataDome
  cookies). It's gated by Olive Young's *own* session cookies only. **[verified]** This is
  the "lightly protected" profile that makes a programmatic client realistic.
- Architecture: `requests.Session` → **warmup GET** to pick up cookies → **POST** the
  cursor endpoint → paginate on `nextCursorId` → normalize → write. (Section 7.)
- **The single most important thing to test first:** does a plain `requests` call (with
  warmup cookies + browser-like headers) get JSON back? If yes, you're done. If it gets
  HTML/403, escalate to TLS-fingerprint impersonation via `curl_cffi` (Section 8). This
  was **not** verifiable from the handoff environment — it needs a real local test.

## 3. What already exists (in this folder)

- `oliveyoung_reviews_A000000239676_2026-06-13.csv` — 57 real reviews, validated. Use as a
  **known-good fixture / regression baseline** (Section 10).
- `skills/oliveyoung-reviews/` + `oliveyoung-reviews.skill` — the **browser-based**
  gatherer (Chrome + cursor API from the `m.` origin). Keep as a **fallback** for the day
  the site adds real bot-protection. The new project replaces it for normal use.

## 4. API contract  **[verified]**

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
| `hasNext` | bool | continue paginating while true |
| `nextCursorId` | int | feed into next request's `cursorId` |
| `nextCursorScore` | num \| null | feed into next `cursorScore` (ranked sorts) |
| `nextCursorCount` | num \| null | feed into next `cursorCount` (ranked sorts) |
| `loginRequired` | bool | was `false` for public reviews |

Pagination loop: start with all cursors `null`; after each page, copy
`nextCursorId/Score/Count` into the next request; stop when `hasNext` is `false` or you
hit your target. **Dedupe by `reviewId`** (pages can overlap by one near boundaries).

## 5. Auth model  **[verified, except where noted]**

- `credentials: include` (i.e. send cookies) → **JSON**. `credentials: omit` (no cookies)
  → **HTML error page**. So a session cookie is required.
- Cookies present on the site (names only): `RB_PCID`, `RB_SSID`, `EG_GUID`,
  `oliveyoung_CID`, `oliveyoung_FIRSTDATE`, `oliveyoung_LASTDATE`, `_fwb`, plus analytics
  (`_ga*`, `_gcl*`, `_hackle_*`, `AMP_*`). The gating cookie is one of Olive Young's own
  session/identity cookies (most likely `RB_SSID` / `RB_PCID` / `EG_GUID`) — **[assumed]**,
  confirm which by trial.
- **No** `_abck` / `bm_sz` (Akamai), `cf_clearance` / `__cf_bm` (Cloudflare),
  `incap_ses`/`visid_incap` (Imperva), or DataDome cookies → no detectable JS-challenge
  bot-manager. **[verified]**
- Practical implication: a `requests.Session` that first does a **warmup GET** to an
  oliveyoung page should receive the needed cookies via `Set-Cookie`, after which the POST
  works. No login needed for public reviews.

## 6. Review object schema  **[verified field names]**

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
internal taxonomy. The legend is loaded dynamically and was **not** captured — decoding it
is a separate task (Section 9).

## 7. Recommended architecture

A thin client, roughly:

```text
oliveyoung_reviews/
  __init__.py
  client.py        # session, warmup, low-level POST, pagination
  models.py        # Review dataclass + normalize()
  export.py        # to_csv / to_dataframe / to_json
  cli.py           # `oyreviews A000000239676 --count 200 --out reviews.csv`
```

Core flow:

1. `Session.warmup()` — `GET https://www.oliveyoung.co.kr/` (or the product page) with a
   browser-like `User-Agent`; keep the cookie jar.
2. `fetch_page(goods_number, cursor, size, sort)` — `POST` the cursor endpoint with the
   jar + headers `Content-Type: application/json`, `Referer`/`Origin` =
   `https://www.oliveyoung.co.kr`, browser `User-Agent`.
3. `iter_reviews(goods_number, ...)` — generator that loops pages on `nextCursorId`,
   dedupes by `reviewId`, yields normalized `Review` objects until `count` or `hasNext` is
   false.
4. `export` — DataFrame/CSV (UTF-8 **with BOM** so Excel renders Korean) / JSON.

Reference sketch (starting point, not production):

```python
import time
import requests  # swap for curl_cffi.requests if TLS-fingerprinted (see Section 8)

BASE = "https://www.oliveyoung.co.kr"
API = "https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

class OliveYoungReviews:
    def __init__(self, session=None):
        self.s = session or requests.Session()
        self.s.headers.update({"User-Agent": UA})
        self._warm = False

    def warmup(self):
        # acquire RB_SSID / EG_GUID / oliveyoung_* cookies
        self.s.get(BASE + "/", timeout=10)
        self._warm = True

    def _page(self, goods_number, cursor, size, sort):
        if not self._warm:
            self.warmup()
        body = {
            "goodsNumber": goods_number, "size": size, "sortType": sort,
            "reviewType": "ALL",
            "cursorId": cursor.get("id"),
            "cursorScore": cursor.get("score"),
            "cursorCount": cursor.get("count"),
        }
        r = self.s.post(API, json=body, headers={
            "Content-Type": "application/json",
            "Referer": BASE + "/", "Origin": BASE,
        }, timeout=10)
        ct = r.headers.get("content-type", "")
        if "application/json" not in ct:
            raise RuntimeError(f"Non-JSON response ({r.status_code}, {ct}). "
                               "Likely cookie/WAF gating — see handoff Section 8.")
        return r.json()["data"]

    def reviews(self, goods_number, count=50, size=20, sort="DATETIME_DESC", delay=0.25):
        cursor, seen, n = {"id": None, "score": None, "count": None}, set(), 0
        while True:
            d = self._page(goods_number, cursor, size, sort)
            for rv in d.get("goodsReviewList", []):
                rid = rv["reviewId"]
                if rid in seen:
                    continue
                seen.add(rid); n += 1
                yield rv                      # or normalize() it
                if n >= count:
                    return
            if not d.get("hasNext"):
                return
            cursor = {"id": d.get("nextCursorId"),
                      "score": d.get("nextCursorScore"),
                      "count": d.get("nextCursorCount")}
            time.sleep(delay)
```

## 8. The one real risk: TLS fingerprinting

Cookies say "lightly protected," but a WAF can still fingerprint the **TLS handshake**
(JA3/JA4) and block default `requests` even with valid cookies. I could not test this from
the handoff environment.

- **First test, locally:** run the sketch above. If you get JSON → ship it.
- **If you get HTML or 403 despite cookies:** switch the transport to
  [`curl_cffi`](https://github.com/lexiforest/curl_cffi):

  ```python
  from curl_cffi import requests as creq
  session = creq.Session(impersonate="chrome")   # matches Chrome's TLS fingerprint
  ```

  Same cookie/header logic; this defeats JA3-based blocking without a real browser.
- **Only if that also fails** do you fall back to the browser skill in this folder.

## 9. Open questions / verify before scaling

1. **Plain `requests` vs. `curl_cffi`** — does the unspoofed client get JSON? (Section 8.) — the gating question.
2. **Which cookie actually gates** — strip cookies one at a time after warmup to find the minimal set.
3. **Other `sortType` values** and how `cursorScore`/`cursorCount` page for ranked sorts.
4. **`reviewType` filter values** (photo-only? store-only?).
5. **Max `size`** the server honors per page.
6. **A real total-count source** (`totalCnt` was null; the product page header showed "리뷰 2,112건" — find where that number comes from).
7. **`photoReviewList` item shape** + photo URL pattern (for image download).
8. **`recommendCount` vs `usefulPoint` semantics** — confirm which is the user-facing 도움돼요 count.
9. **`skinType/skinTone/skinTrouble` legend** — the `A0x/B0x/C0x` → label map (loaded dynamically on the review widget).
10. **Rate limits** — find the comfortable requests/min before throttling.

## 10. Known-good fixture (for tests)

Product `A000000239676` ("프롬랩스 단백질 흡착 트리트먼트 200ml 더블기획"), captured 2026-06-13,
`DATETIME_DESC`:

- Header showed **~2,112** total reviews; `hasNext` stayed true across pages → endpoint can
  page deep.
- Newest review at capture: nickname `torim****`, score `5`, date `2026-06-13`,
  `reviewType` `OFFLINE`, content begins "손상머리라 마니 건조하고…".
- First 50 newest: score distribution **5★×45, 4★×3, 3★×2**; 11 of 50 had photos.
- 50 reviews fetched in **3 requests** at `size=20`.
- Full 57-row sample is in `oliveyoung_reviews_A000000239676_2026-06-13.csv`. CSV gotchas to
  preserve: UTF-8 **BOM**, RFC-4180 quoting (≈13/57 contents contain embedded newlines),
  `\r\n` line endings.

## 11. Suggested milestones

1. **MVP** — `client.py` + pagination + `to_csv`, validated against the fixture (Section 10). Resolve Q1/Q8.
2. **Robustness** — `curl_cffi` fallback, retry/backoff, cookie refresh, typed `Review` model, error surfacing on non-JSON.
3. **Ergonomics** — CLI, `to_dataframe`, accept full product URLs, optional photo download.
4. **Nice-to-have** — decode skin/hair attribute codes (Q9), other sorts (Q3), caching layer, scheduled pulls.

## 12. Legal / ToS note

Direct API access at volume is more exposed than casual browsing and is more likely to
draw rate-limiting or blocking. Check `robots.txt` and the site Terms before scaling beyond
modest, throttled pulls; keep the inter-request delay and a conservative rate. This is a
business/compliance call, not a technical one — flagging it, not advising on it.
