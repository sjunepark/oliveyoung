from __future__ import annotations

NORMALIZE_PRODUCT_COMMAND = "normalize-product"
FETCH_REVIEWS_COMMAND = "fetch-reviews"
COMMANDS = {NORMALIZE_PRODUCT_COMMAND, FETCH_REVIEWS_COMMAND}

COVERAGE_CURSOR = "cursor"
COVERAGE_EXPANDED_PUBLIC = "expanded-public"
COVERAGE_MODES = (COVERAGE_CURSOR, COVERAGE_EXPANDED_PUBLIC)

DEFAULT_FETCH_COUNT = 50
DEFAULT_PAGE_SIZE = 50
DEFAULT_SORT_TYPE = "DATETIME_DESC"
DEFAULT_REVIEW_TYPE = "ALL"
DEFAULT_DELAY_MS = 0

COUNT_MIN = 1
COUNT_MAX = 1000
PAGE_SIZE_MIN = 1
PAGE_SIZE_MAX = 100
DELAY_MS_MIN = 0
DELAY_MS_MAX = 10000

NORMALIZE_ALLOWED_ARGUMENTS = frozenset({"goodsNumber", "productUrl"})
FETCH_ALLOWED_ARGUMENTS = frozenset(
    {
        "goodsNumber",
        "productUrl",
        "count",
        "all",
        "untilSourceStop",
        "coverage",
        "pageSize",
        "sortType",
        "reviewType",
        "delayMs",
        "includeRaw",
        "authCookie",
        "authCookieFile",
        "authFromCurl",
    }
)
