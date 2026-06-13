import { normalizeReview, type OliveYoungNormalizedReview, type OliveYoungRawReview } from "./reviews.ts";

const defaultBaseUrl = "https://www.oliveyoung.co.kr";
const defaultApiUrl = "https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor";
const defaultUserAgent =
  "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/126.0 Safari/537.36";

export type OliveYoungFetch = typeof fetch;

export type OliveYoungReviewSortType = "DATETIME_DESC" | string;
export type OliveYoungReviewType = "ALL" | string;

export type OliveYoungClientOptions = {
  readonly fetch?: OliveYoungFetch;
  readonly baseUrl?: string;
  readonly apiUrl?: string;
  readonly userAgent?: string;
};

export type OliveYoungReviewFetchOptions = {
  readonly goodsNumber: string;
  readonly count: number;
  readonly size: number;
  readonly sortType: OliveYoungReviewSortType;
  readonly reviewType: OliveYoungReviewType;
  readonly delayMs: number;
  readonly includeRaw: boolean;
  readonly signal?: AbortSignal;
};

export type OliveYoungRawPageData = {
  readonly goodsReviewList: readonly OliveYoungRawReview[];
  readonly hasNext: boolean;
  readonly nextCursorId: number | null;
  readonly nextCursorScore: number | null;
  readonly nextCursorCount: number | null;
  readonly loginRequired?: boolean;
};

export type OliveYoungFetchReviewsResult = {
  readonly goodsNumber: string;
  readonly reviews: readonly OliveYoungNormalizedReview[];
  readonly rawReviews?: readonly OliveYoungRawReview[];
  readonly pagination: {
    readonly requestedCount: number;
    readonly returnedCount: number;
    readonly pageCount: number;
    readonly hasNext: boolean;
    readonly nextCursorId: number | null;
    readonly nextCursorScore: number | null;
    readonly nextCursorCount: number | null;
    readonly duplicateCount: number;
  };
  readonly metadata: {
    readonly source: "oliveyoung-review-cursor-api";
    readonly apiUrl: string;
    readonly sortType: string;
    readonly reviewType: string;
    readonly pageSize: number;
    readonly warmedUp: boolean;
  };
  readonly references: readonly { readonly label: string; readonly url: string }[];
  readonly warnings: readonly string[];
};

export class OliveYoungSourceError extends Error {
  override readonly name = "OliveYoungSourceError";
  readonly code: string;
  readonly retryable: boolean;
  readonly recoverable: boolean;
  readonly sourceUrl: string;
  readonly status: number | undefined;
  readonly contentType: string | undefined;
  readonly recoveryHint: string | undefined;

  constructor(input: {
    readonly code: string;
    readonly message: string;
    readonly sourceUrl: string;
    readonly retryable: boolean;
    readonly recoverable: boolean;
    readonly status?: number;
    readonly contentType?: string;
    readonly recoveryHint?: string;
  }) {
    super(input.message);
    this.code = input.code;
    this.retryable = input.retryable;
    this.recoverable = input.recoverable;
    this.sourceUrl = input.sourceUrl;
    this.status = input.status;
    this.contentType = input.contentType;
    this.recoveryHint = input.recoveryHint;
  }
}

type Cursor = {
  readonly id: number | null;
  readonly score: number | null;
  readonly count: number | null;
};

const sleep = (ms: number, signal?: AbortSignal): Promise<void> => {
  if (ms <= 0) {
    return Promise.resolve();
  }

  return new Promise((resolve, reject) => {
    const onAbort = () => {
      clearTimeout(timer);
      reject(new DOMException("Operation aborted.", "AbortError"));
    };
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", onAbort);
      resolve();
    }, ms);

    if (signal?.aborted) {
      onAbort();
      return;
    }

    signal?.addEventListener("abort", onAbort, { once: true });
  });
};

const splitSetCookieHeader = (value: string): readonly string[] =>
  value.split(/,(?=\s*[^;,\s]+=)/).map((cookie) => cookie.trim()).filter(Boolean);

class SimpleCookieJar {
  private readonly cookies = new Map<string, string>();

  addFromHeaders(headers: Headers): void {
    const headersWithGetSetCookie = headers as Headers & {
      readonly getSetCookie?: () => readonly string[];
    };
    const setCookieHeaders = headersWithGetSetCookie.getSetCookie?.() ??
      (headers.get("set-cookie") === null ? [] : splitSetCookieHeader(headers.get("set-cookie") ?? ""));

    for (const setCookie of setCookieHeaders) {
      const pair = setCookie.split(";", 1)[0];
      if (pair === undefined) {
        continue;
      }

      const separatorIndex = pair.indexOf("=");
      if (separatorIndex <= 0) {
        continue;
      }

      this.cookies.set(pair.slice(0, separatorIndex), pair.slice(separatorIndex + 1));
    }
  }

  toHeader(): string | undefined {
    if (this.cookies.size === 0) {
      return undefined;
    }

    return [...this.cookies.entries()].map(([name, value]) => `${name}=${value}`).join("; ");
  }
}

const numberOrNull = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

const parsePageData = (payload: unknown): OliveYoungRawPageData => {
  if (typeof payload !== "object" || payload === null || Array.isArray(payload)) {
    throw new Error("Olive Young response was not a JSON object.");
  }

  const root = payload as Record<string, unknown>;
  const data = root.data;
  if (typeof data !== "object" || data === null || Array.isArray(data)) {
    throw new Error("Olive Young response did not contain a data object.");
  }

  const page = data as Record<string, unknown>;
  const rawReviews = page.goodsReviewList;

  return {
    goodsReviewList: Array.isArray(rawReviews)
      ? rawReviews.filter((item): item is OliveYoungRawReview => typeof item === "object" && item !== null && !Array.isArray(item))
      : [],
    hasNext: page.hasNext === true,
    nextCursorId: numberOrNull(page.nextCursorId),
    nextCursorScore: numberOrNull(page.nextCursorScore),
    nextCursorCount: numberOrNull(page.nextCursorCount),
    loginRequired: page.loginRequired === true,
  };
};

export class OliveYoungReviewsClient {
  private readonly fetchImpl: OliveYoungFetch;
  private readonly baseUrl: string;
  private readonly apiUrl: string;
  private readonly userAgent: string;
  private readonly cookieJar = new SimpleCookieJar();
  private warmedUp = false;

  constructor(options: OliveYoungClientOptions = {}) {
    this.fetchImpl = options.fetch ?? fetch;
    this.baseUrl = options.baseUrl ?? defaultBaseUrl;
    this.apiUrl = options.apiUrl ?? defaultApiUrl;
    this.userAgent = options.userAgent ?? defaultUserAgent;
  }

  async warmup(signal?: AbortSignal): Promise<void> {
    const response = await this.fetchImpl(`${this.baseUrl}/`, {
      method: "GET",
      headers: { "User-Agent": this.userAgent },
      ...(signal === undefined ? {} : { signal }),
    });
    this.cookieJar.addFromHeaders(response.headers);
    this.warmedUp = true;
  }

  async fetchPage(input: {
    readonly goodsNumber: string;
    readonly cursor: Cursor;
    readonly size: number;
    readonly sortType: string;
    readonly reviewType: string;
    readonly signal?: AbortSignal;
  }): Promise<OliveYoungRawPageData> {
    if (!this.warmedUp) {
      await this.warmup(input.signal);
    }

    const cookie = this.cookieJar.toHeader();
    const response = await this.fetchImpl(this.apiUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "User-Agent": this.userAgent,
        "Origin": this.baseUrl,
        "Referer": `${this.baseUrl}/`,
        ...(cookie === undefined ? {} : { Cookie: cookie }),
      },
      body: JSON.stringify({
        goodsNumber: input.goodsNumber,
        size: input.size,
        sortType: input.sortType,
        reviewType: input.reviewType,
        cursorId: input.cursor.id,
        cursorScore: input.cursor.score,
        cursorCount: input.cursor.count,
      }),
      ...(input.signal === undefined ? {} : { signal: input.signal }),
    });

    this.cookieJar.addFromHeaders(response.headers);
    const contentType = response.headers.get("content-type") ?? "";
    if (!contentType.toLowerCase().includes("application/json")) {
      throw new OliveYoungSourceError({
        code: "non_json_response",
        message: `Olive Young returned ${contentType || "an unknown content type"} instead of JSON.`,
        sourceUrl: this.apiUrl,
        status: response.status,
        contentType,
        retryable: true,
        recoverable: true,
        recoveryHint:
          "Retry with warmup cookies and browser-like headers. If this persists, use a TLS-fingerprint transport such as curl_cffi or the browser fallback described in handoff.md.",
      });
    }

    if (!response.ok) {
      throw new OliveYoungSourceError({
        code: "http_error",
        message: `Olive Young review API returned HTTP ${response.status}.`,
        sourceUrl: this.apiUrl,
        status: response.status,
        contentType,
        retryable: response.status >= 500 || response.status === 429,
        recoverable: true,
        recoveryHint: "Retry later or lower request volume if the source is throttling.",
      });
    }

    return parsePageData(await response.json());
  }

  async fetchReviews(options: OliveYoungReviewFetchOptions): Promise<OliveYoungFetchReviewsResult> {
    const reviews: OliveYoungNormalizedReview[] = [];
    const rawReviews: OliveYoungRawReview[] = [];
    const seen = new Set<number>();
    const warnings: string[] = [];
    let duplicateCount = 0;
    let pageCount = 0;
    let cursor: Cursor = { id: null, score: null, count: null };
    let hasNext = false;

    while (reviews.length < options.count) {
      const page = await this.fetchPage({
        goodsNumber: options.goodsNumber,
        cursor,
        size: options.size,
        sortType: options.sortType,
        reviewType: options.reviewType,
        ...(options.signal === undefined ? {} : { signal: options.signal }),
      });
      pageCount += 1;
      hasNext = page.hasNext;

      if (page.loginRequired === true) {
        warnings.push("Olive Young marked this page as loginRequired; public review coverage may be incomplete.");
      }

      for (const rawReview of page.goodsReviewList) {
        const normalized = normalizeReview(rawReview);
        if (seen.has(normalized.reviewId)) {
          duplicateCount += 1;
          continue;
        }

        seen.add(normalized.reviewId);
        reviews.push(normalized);
        if (options.includeRaw) {
          rawReviews.push(rawReview);
        }

        if (reviews.length >= options.count) {
          break;
        }
      }

      cursor = {
        id: page.nextCursorId,
        score: page.nextCursorScore,
        count: page.nextCursorCount,
      };

      if (!page.hasNext || page.goodsReviewList.length === 0) {
        break;
      }

      await sleep(options.delayMs, options.signal);
    }

    return {
      goodsNumber: options.goodsNumber,
      reviews,
      ...(options.includeRaw ? { rawReviews } : {}),
      pagination: {
        requestedCount: options.count,
        returnedCount: reviews.length,
        pageCount,
        hasNext,
        nextCursorId: cursor.id,
        nextCursorScore: cursor.score,
        nextCursorCount: cursor.count,
        duplicateCount,
      },
      metadata: {
        source: "oliveyoung-review-cursor-api",
        apiUrl: this.apiUrl,
        sortType: options.sortType,
        reviewType: options.reviewType,
        pageSize: options.size,
        warmedUp: this.warmedUp,
      },
      references: [
        {
          label: "Olive Young product page",
          url: `${this.baseUrl}/store/goods/getGoodsDetail.do?goodsNo=${encodeURIComponent(options.goodsNumber)}`,
        },
        { label: "Olive Young mobile review cursor API", url: this.apiUrl },
      ],
      warnings,
    };
  }
}
