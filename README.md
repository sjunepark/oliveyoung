# Olive Young Reviews

Tool-friendly CLI and runtime-neutral TypeScript toolset for fetching Olive Young product reviews from the observed mobile cursor JSON API.

The package exposes two public surfaces:

- CLI: `oyreviews`
- SDK: `oliveyoung-reviews/toolset`

It is based on the API facts captured in `handoff.md`: warm up an Olive Young session to collect cookies, POST to `https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor`, paginate with the returned cursors, dedupe by `reviewId`, and return normalized rows.

## Install and build

```sh
bun install
bun run build
```

## CLI

Inspect help before running live fetches:

```sh
oyreviews --help
oyreviews fetch-reviews --help
```

Validate or extract a product id without network access:

```sh
oyreviews normalize-product --product-url 'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676' --pretty
```

Fetch reviews as JSON on stdout:

```sh
oyreviews fetch-reviews --goods-number A000000239676 --count 50 --pretty
```

Write Excel-friendly UTF-8-BOM CSV while keeping stdout as a JSON status envelope:

```sh
oyreviews fetch-reviews --goods-number A000000239676 --count 200 --format csv --out reviews.csv
```

## Toolset SDK

```ts
import { createOliveYoungReviewsToolset } from "oliveyoung-reviews/toolset";

const toolset = createOliveYoungReviewsToolset();
console.log(toolset.listOperations());

const validation = toolset.validateInput("fetch-reviews", {
  goodsNumber: "A000000239676",
  count: 50,
});

if (validation.ok) {
  const result = await toolset.execute("fetch-reviews", validation.input);
  console.log(result);
}
```

## Operations

- `normalize-product`: validates a `goodsNumber` or extracts one from a product URL. No network.
- `fetch-reviews`: warms up cookies, calls the cursor API, deduplicates by `reviewId`, and returns normalized review rows with pagination, metadata, references, and warnings.

## Source and risk notes

- `DATETIME_DESC` and `ALL` are verified from the handoff; other `sortType` and `reviewType` values are passed through but unverified.
- Plain Node/Bun `fetch` may fail if Olive Young starts enforcing TLS fingerprinting. If responses are HTML or 403 despite warmup cookies, use a browser fallback or a Chrome-impersonating transport outside this Node CLI.
- Check Olive Young's terms, robots guidance, rate limits, and compliance requirements before scaling collection.
