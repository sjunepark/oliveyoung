from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol

from curl_cffi import requests

from .errors import OliveYoungSourceError
from .product import product_reference
from .reviews import RawReview, normalize_review

DEFAULT_BASE_URL = "https://www.oliveyoung.co.kr"
DEFAULT_API_URL = "https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)


class ResponseLike(Protocol):
    status_code: int
    headers: Dict[str, str]
    text: str

    def json(self) -> Any: ...


class SessionLike(Protocol):
    headers: Dict[str, str]

    def get(self, url: str, *, timeout: float) -> ResponseLike: ...

    def post(self, url: str, *, json: Dict[str, Any], headers: Dict[str, str], timeout: float) -> ResponseLike: ...


@dataclass(frozen=True)
class Cursor:
    id: Optional[int] = None
    score: Optional[int] = None
    count: Optional[int] = None


@dataclass(frozen=True)
class PageData:
    goods_review_list: List[RawReview]
    has_next: bool
    next_cursor_id: Optional[int]
    next_cursor_score: Optional[int]
    next_cursor_count: Optional[int]
    login_required: bool = False


def _header(headers: Dict[str, str], name: str) -> str:
    target = name.lower()
    for key, value in headers.items():
        if key.lower() == target:
            return value
    return ""


def _number_or_none(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def parse_page_data(payload: Any) -> PageData:
    if not isinstance(payload, dict):
        raise ValueError("Olive Young response was not a JSON object.")
    status = payload.get("status")
    if status is not None and status != "SUCCESS":
        message = payload.get("message") if isinstance(payload.get("message"), str) else "unknown source failure"
        raise ValueError(f"Olive Young returned {status}: {message}")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("Olive Young response did not contain a data object.")

    raw_reviews = data.get("goodsReviewList")
    reviews = [item for item in raw_reviews if isinstance(item, dict)] if isinstance(raw_reviews, list) else []
    return PageData(
        goods_review_list=reviews,
        has_next=data.get("hasNext") is True,
        next_cursor_id=_number_or_none(data.get("nextCursorId")),
        next_cursor_score=_number_or_none(data.get("nextCursorScore")),
        next_cursor_count=_number_or_none(data.get("nextCursorCount")),
        login_required=data.get("loginRequired") is True,
    )


class CurlCffiOliveYoungReviewsClient:
    def __init__(
        self,
        *,
        session: Optional[SessionLike] = None,
        base_url: str = DEFAULT_BASE_URL,
        api_url: str = DEFAULT_API_URL,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 20,
        auth_cookie: Optional[str] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_url = api_url
        self.user_agent = user_agent
        self.timeout = timeout
        self.auth_cookie = auth_cookie.strip() if auth_cookie else None
        self.session: SessionLike = session if session is not None else requests.Session(impersonate="chrome")
        self.session.headers.update(
            {
                "User-Agent": self.user_agent,
                "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
            }
        )
        if self.auth_cookie:
            self.session.headers["Cookie"] = self.auth_cookie
        self.warmed_up = False

    def warmup(self, goods_number: str) -> None:
        product_url = f"{self.base_url}/store/goods/getGoodsDetail.do?goodsNo={goods_number}"
        for url in (f"{self.base_url}/", product_url):
            try:
                response = self.session.get(url, timeout=self.timeout)
            except Exception as exc:
                raise OliveYoungSourceError(
                    "Olive Young warmup request failed before a response was received.",
                    code="request_failed",
                    source_url=url,
                    retryable=True,
                    recovery_hint="Retry later, lower request volume, or verify the product URL opens in a browser.",
                ) from exc

            if response.status_code >= 400:
                raise OliveYoungSourceError(
                    f"Olive Young warmup request returned HTTP {response.status_code}.",
                    code="warmup_http_error",
                    source_url=url,
                    status=response.status_code,
                    content_type=_header(response.headers, "content-type"),
                    retryable=response.status_code >= 500 or response.status_code == 429,
                    recovery_hint="Retry later, lower request volume, or verify the product URL opens in a browser.",
                )
        self.warmed_up = True

    def fetch_page(
        self,
        *,
        goods_number: str,
        cursor: Cursor,
        page_size: int,
        sort_type: str,
        review_type: str,
    ) -> PageData:
        if not self.warmed_up:
            self.warmup(goods_number)

        product_url = f"{self.base_url}/store/goods/getGoodsDetail.do?goodsNo={goods_number}"
        body = {
            "goodsNumber": goods_number,
            "size": page_size,
            "sortType": sort_type,
            "reviewType": review_type,
            "cursorId": cursor.id,
            "cursorScore": cursor.score,
            "cursorCount": cursor.count,
        }
        headers = {
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": self.base_url,
            "Referer": product_url,
            "User-Agent": self.user_agent,
        }
        if self.auth_cookie:
            headers["Cookie"] = self.auth_cookie

        try:
            response = self.session.post(
                self.api_url,
                json=body,
                headers=headers,
                timeout=self.timeout,
            )
        except Exception as exc:
            raise OliveYoungSourceError(
                "Olive Young review API request failed before a response was received.",
                code="request_failed",
                source_url=self.api_url,
                retryable=True,
                recovery_hint="Retry later, add --delay-ms, or lower request volume if the source is throttling.",
            ) from exc
        content_type = _header(response.headers, "content-type")
        if "application/json" not in content_type.lower():
            raise OliveYoungSourceError(
                f"Olive Young returned {content_type or 'an unknown content type'} instead of JSON.",
                code="non_json_response",
                source_url=self.api_url,
                status=response.status_code,
                content_type=content_type,
                retryable=True,
                recovery_hint=(
                    "Retry with a delay between pages or lower request volume. "
                    "If this persists, the source may be rejecting this client session."
                ),
            )

        if response.status_code >= 400:
            raise OliveYoungSourceError(
                f"Olive Young review API returned HTTP {response.status_code}.",
                code="http_error",
                source_url=self.api_url,
                status=response.status_code,
                content_type=content_type,
                retryable=response.status_code >= 500 or response.status_code == 429,
                recovery_hint="Retry later, add --delay-ms, or lower request volume if the source is throttling.",
            )

        try:
            payload = response.json()
        except Exception as exc:  # pragma: no cover - exercised by source failures, not happy path
            raise OliveYoungSourceError(
                "Olive Young response could not be parsed as JSON.",
                code="json_parse_error",
                source_url=self.api_url,
                status=response.status_code,
                content_type=content_type,
                retryable=True,
                recovery_hint="Retry the request; if it repeats, inspect the source response shape.",
            ) from exc

        try:
            return parse_page_data(payload)
        except ValueError as exc:
            raise OliveYoungSourceError(
                "Olive Young response JSON did not match the expected review page shape.",
                code="unexpected_json_shape",
                source_url=self.api_url,
                status=response.status_code,
                content_type=content_type,
                retryable=True,
                recovery_hint="Retry later, add --delay-ms, or inspect whether Olive Young changed or rejected the cursor API response.",
            ) from exc

    def fetch_reviews(
        self,
        *,
        goods_number: str,
        count: Optional[int],
        page_size: int = 50,
        sort_type: str = "DATETIME_DESC",
        review_type: str = "ALL",
        delay_ms: int = 0,
        include_raw: bool = False,
    ) -> Dict[str, Any]:
        reviews: List[Dict[str, Any]] = []
        raw_reviews: List[RawReview] = []
        seen: set[int] = set()
        warnings: List[str] = []
        duplicate_count = 0
        page_count = 0
        cursor = Cursor()
        has_next = False

        while count is None or len(reviews) < count:
            page = self.fetch_page(
                goods_number=goods_number,
                cursor=cursor,
                page_size=page_size,
                sort_type=sort_type,
                review_type=review_type,
            )
            page_count += 1
            has_next = page.has_next

            if page.login_required:
                if self.auth_cookie:
                    warnings.append(
                        "Olive Young marked this page as loginRequired even with the provided cookie; review coverage may be incomplete."
                    )
                else:
                    warnings.append(
                        "Olive Young marked this page as loginRequired; public unauthenticated review coverage is incomplete. "
                        "Use a legitimate logged-in browser session via --cookie or OLIVEYOUNG_COOKIE if you need authenticated coverage."
                    )

            for raw_review in page.goods_review_list:
                normalized = normalize_review(raw_review)
                review_id = normalized["reviewId"]
                if review_id in seen:
                    duplicate_count += 1
                    continue
                seen.add(review_id)
                reviews.append(normalized)
                if include_raw:
                    raw_reviews.append(raw_review)
                if count is not None and len(reviews) >= count:
                    break

            cursor = Cursor(
                id=page.next_cursor_id,
                score=page.next_cursor_score,
                count=page.next_cursor_count,
            )

            if not page.has_next or not page.goods_review_list:
                break
            if delay_ms > 0:
                time.sleep(delay_ms / 1000)

        result: Dict[str, Any] = {
            "goodsNumber": goods_number,
            "reviews": reviews,
            "pagination": {
                "requestedCount": count,
                "returnedCount": len(reviews),
                "pageCount": page_count,
                "hasNext": has_next,
                "nextCursorId": cursor.id,
                "nextCursorScore": cursor.score,
                "nextCursorCount": cursor.count,
                "duplicateCount": duplicate_count,
            },
            "metadata": {
                "source": "oliveyoung-review-cursor-api",
                "transport": "curl-cffi chrome impersonation",
                "apiUrl": self.api_url,
                "sortType": sort_type,
                "reviewType": review_type,
                "pageSize": page_size,
                "delayMs": delay_ms,
                "warmedUp": self.warmed_up,
                "authCookieProvided": self.auth_cookie is not None,
            },
            "references": [
                product_reference(goods_number),
                {"label": "Olive Young mobile review cursor API", "url": self.api_url},
            ],
            "warnings": warnings,
        }
        if include_raw:
            result["rawReviews"] = raw_reviews
        return result
