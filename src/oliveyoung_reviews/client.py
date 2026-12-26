from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Set, Tuple

from curl_cffi import requests

from .auth import AUTH_LOGIN_REQUIRED_RECOVERY_GUIDANCE
from .errors import OliveYoungSourceError
from .product import product_reference
from .reviews import RawReview, normalize_review

DEFAULT_BASE_URL = "https://www.oliveyoung.co.kr"
DEFAULT_REVIEW_API_BASE_URL = "https://m.oliveyoung.co.kr/review/api/v2"
DEFAULT_API_URL = f"{DEFAULT_REVIEW_API_BASE_URL}/reviews/cursor"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

PUBLIC_COVERAGE_SORT_TYPES = [
    "DATETIME_DESC",
    "USEFUL_SCORE_DESC",
    "RATING_DESC",
    "RATING_ASC",
    "RECOMMENDED_DESC",
]
PUBLIC_COVERAGE_REVIEW_TYPES = ["ALL", "PHOTO", "MONTHLY", "REPURCHASE"]
PUBLIC_CURSOR_GATE_SIZE = 500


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


@dataclass(frozen=True)
class ReviewPartition:
    label: str
    sort_type: str
    review_type: str
    filters: Dict[str, Any]
    expected_count: Optional[int] = None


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


def _review_id(review: Dict[str, Any]) -> Optional[int]:
    value = review.get("reviewId")
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _round_percent(part: int, total: Optional[int]) -> Optional[float]:
    if not total:
        return None
    return round((part / total) * 100, 2)


def _stop_on_refusal(response: ResponseLike, url: str) -> None:
    if response.status_code in {401, 403, 407, 429, 451}:
        raise OliveYoungSourceError(
            f"Olive Young refused this request (HTTP {response.status_code}).",
            code="access_refused",
            source_url=url,
            status=response.status_code,
            retryable=False,
            recoverable=False,
            recovery_hint="Stop here and report any coverage gap. Leave sign-in to the user.",
        )
    # An explicit sign-in requirement takes precedence over a general API error.
    if response.status_code >= 400 and "json" in _header(response.headers, "content-type").lower():
        try:
            payload = response.json()
        except ValueError:
            return
        _check_login(payload, url)


_ACCESS_STOPS = {"access_refused", "login_required", "non_json_response"}


def _login_required(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    data = payload.get("data")
    return (
        payload.get("loginRequired") is True
        or payload.get("status") == "LOGIN_REQUIRED"
        or (isinstance(data, dict) and data.get("loginRequired") is True)
    )


def _check_login(payload: Any, url: str) -> None:
    if _login_required(payload):
        raise OliveYoungSourceError(
            "Olive Young requires sign-in.",
            code="login_required",
            source_url=url,
            retryable=False,
            recoverable=False,
            recovery_hint=AUTH_LOGIN_REQUIRED_RECOVERY_GUIDANCE,
        )


def _coverage(
    mode: str,
    returned: int,
    total: Optional[int],
    login_required: bool,
    refused: bool,
    warnings: List[str],
) -> Dict[str, Any]:
    inconsistent = total is not None and returned > total
    reason = None
    if login_required:
        reason = "The source requires sign-in. Public coverage is incomplete."
    elif refused:
        reason = "The source refused further access. Coverage is incomplete."
    elif total is None:
        reason = "Reported review total was unavailable, so completeness cannot be verified."
    elif inconsistent:
        reason = "The returned count exceeds the reported total. Coverage cannot be verified."
        warnings.append(reason)
    elif returned < total:
        reason = (
            "Primary cursor stopped before matching the reported review total."
            if mode == "cursor"
            else "Expanded public endpoint coverage did not match the reported review total."
        )
    return {
        "mode": mode,
        "reportedTotal": total,
        "returnedCount": returned,
        "complete": reason is None,
        "coveragePercent": None if inconsistent else _round_percent(returned, total),
        "missingCount": None if total is None or inconsistent else total - returned,
        "missingReason": reason,
        "loginRequired": login_required,
    }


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
        login_required=_login_required(payload),
    )


class CurlCffiOliveYoungReviewsClient:
    def __init__(
        self,
        *,
        session: Optional[SessionLike] = None,
        base_url: str = DEFAULT_BASE_URL,
        api_url: str = DEFAULT_API_URL,
        review_api_base_url: str = DEFAULT_REVIEW_API_BASE_URL,
        user_agent: str = DEFAULT_USER_AGENT,
        timeout: float = 20,
        auth_cookie: Optional[str] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_url = api_url
        self.review_api_base_url = review_api_base_url.rstrip("/")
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

            _stop_on_refusal(response, url)
            if response.status_code < 400 and "json" in _header(response.headers, "content-type").lower():
                try:
                    payload = response.json()
                except ValueError as error:
                    raise OliveYoungSourceError(
                        "The initial page did not contain readable JSON.",
                        code="non_json_response",
                        source_url=url,
                        retryable=False,
                        recovery_hint="Stop here and report the unreadable response.",
                    ) from error
                _check_login(payload, url)
            if response.status_code >= 400:
                raise OliveYoungSourceError(
                    f"Olive Young warmup request returned HTTP {response.status_code}.",
                    code="warmup_http_error",
                    source_url=url,
                    status=response.status_code,
                    content_type=_header(response.headers, "content-type"),
                    retryable=response.status_code >= 500,
                    recovery_hint="Retry later, lower request volume, or verify the product URL opens in a browser.",
                )
        self.warmed_up = True

    def _get_json(self, url: str, *, goods_number: str) -> Any:
        if not self.warmed_up:
            self.warmup(goods_number)
        try:
            response = self.session.get(url, timeout=self.timeout)
        except Exception as exc:
            raise OliveYoungSourceError(
                "Olive Young API request failed before a response was received.",
                code="request_failed",
                source_url=url,
                retryable=True,
                recovery_hint="Retry later, add --delay-ms, or lower request volume if the source is throttling.",
            ) from exc

        _stop_on_refusal(response, url)
        content_type = _header(response.headers, "content-type")
        if response.status_code >= 400:
            raise OliveYoungSourceError(
                f"Olive Young API returned HTTP {response.status_code}.",
                code="http_error",
                source_url=url,
                status=response.status_code,
                content_type=content_type,
                retryable=response.status_code >= 500,
                recovery_hint="Retry later, add --delay-ms, or lower request volume if the source is throttling.",
            )
        if "application/json" not in content_type.lower():
            raise OliveYoungSourceError(
                f"Olive Young returned {content_type or 'an unknown content type'} instead of JSON.",
                code="non_json_response",
                source_url=url,
                status=response.status_code,
                content_type=content_type,
                retryable=False,
                recovery_hint="Stop here. Report that the source did not return JSON.",
            )
        try:
            payload = response.json()
        except Exception as exc:
            raise OliveYoungSourceError(
                "Olive Young response could not be parsed as JSON.",
                code="json_parse_error",
                source_url=url,
                status=response.status_code,
                content_type=content_type,
                retryable=True,
                recovery_hint="Retry the request; if it repeats, inspect the source response shape.",
            ) from exc

        _check_login(payload, url)
        return payload

    def fetch_page(
        self,
        *,
        goods_number: str,
        cursor: Cursor,
        page_size: int,
        sort_type: str,
        review_type: str,
        filters: Optional[Dict[str, Any]] = None,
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
        if filters:
            body.update(filters)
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
        _stop_on_refusal(response, self.api_url)
        content_type = _header(response.headers, "content-type")
        if "application/json" not in content_type.lower():
            raise OliveYoungSourceError(
                f"Olive Young returned {content_type or 'an unknown content type'} instead of JSON.",
                code="non_json_response",
                source_url=self.api_url,
                status=response.status_code,
                content_type=content_type,
                retryable=False,
                recovery_hint="Stop here. Report that no review data was returned.",
            )

        if response.status_code >= 400:
            raise OliveYoungSourceError(
                f"Olive Young review API returned HTTP {response.status_code}.",
                code="http_error",
                source_url=self.api_url,
                status=response.status_code,
                content_type=content_type,
                retryable=response.status_code >= 500,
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

        # A successful sign-in-gated page may still contain public rows.
        # Keep those rows, but stop even when the response offers another cursor.
        if isinstance(payload, dict) and (
            payload.get("status") not in (None, "SUCCESS") or not isinstance(payload.get("data"), dict)
        ):
            _check_login(payload, self.api_url)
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

    def fetch_reported_review_total(self, goods_number: str) -> Optional[int]:
        payload = self._get_json(f"{self.review_api_base_url}/reviews/{goods_number}/stats", goods_number=goods_number)
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            return None
        return _number_or_none(data.get("reviewCount"))

    def fetch_review_option_counts(self, goods_number: str) -> Dict[str, Any]:
        payload = self._get_json(f"{self.review_api_base_url}/reviews/options/{goods_number}/count", goods_number=goods_number)
        data = payload.get("data") if isinstance(payload, dict) else None
        return data if isinstance(data, dict) else {}

    def fetch_review_detail(self, *, goods_number: str, review_id: int) -> Optional[RawReview]:
        payload = self._get_json(f"{self.review_api_base_url}/reviews/{review_id}", goods_number=goods_number)
        data = payload.get("data") if isinstance(payload, dict) else None
        return data if isinstance(data, dict) else None

    def _login_required_warning(self) -> str:
        if self.auth_cookie:
            return "Olive Young marked this page as loginRequired even with the provided cookie; review coverage may be incomplete."
        return (
            "Olive Young marked this page as loginRequired; unauthenticated review coverage is incomplete. "
            f"{AUTH_LOGIN_REQUIRED_RECOVERY_GUIDANCE}"
        )

    def _fetch_cursor_chain(
        self,
        *,
        goods_number: str,
        count: Optional[int],
        page_size: int,
        sort_type: str,
        review_type: str,
        delay_ms: int,
        include_raw: bool,
        filters: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        reviews: List[Dict[str, Any]] = []
        raw_reviews: List[RawReview] = []
        seen: Set[int] = set()
        warnings: List[str] = []
        duplicate_count = 0
        page_count = 0
        cursor = Cursor()
        has_next = False
        login_required = False
        refused = False

        while count is None or len(reviews) < count:
            try:
                page = self.fetch_page(
                    goods_number=goods_number,
                    cursor=cursor,
                    page_size=page_size,
                    sort_type=sort_type,
                    review_type=review_type,
                    filters=filters,
                )
            except OliveYoungSourceError as error:
                if not reviews or error.code not in _ACCESS_STOPS:
                    raise
                warnings.append(str(error))
                login_required = error.code == "login_required"
                refused = not login_required
                has_next, cursor = False, Cursor()
                break
            page_count += 1
            has_next = page.has_next

            if page.login_required:
                login_required = True
                warning = self._login_required_warning()
                if warning not in warnings:
                    warnings.append(warning)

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

            if login_required:
                has_next = False
                cursor = Cursor()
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
                "loginRequired": login_required,
                **({"accessRefused": True} if refused else {}),
            },
            "metadata": {
                "source": "oliveyoung-review-cursor-api",
                "coverage": "cursor",
                "transport": "curl-cffi chrome impersonation",
                "apiUrl": self.api_url,
                "sortType": sort_type,
                "reviewType": review_type,
                "pageSize": page_size,
                "delayMs": delay_ms,
                "warmedUp": self.warmed_up,
                "authCookieProvided": self.auth_cookie is not None,
                **({"filters": filters} if filters else {}),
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

    def _partition_key(self, partition: ReviewPartition) -> Tuple[str, str, str]:
        return (partition.sort_type, partition.review_type, repr(sorted(partition.filters.items())))

    def _append_option_partitions(
        self,
        partitions: List[ReviewPartition],
        *,
        label: str,
        sort_type: str,
        filters: Dict[str, Any],
        expected_count: Optional[int],
    ) -> None:
        partitions.append(ReviewPartition(label, sort_type, "ALL", filters, expected_count))
        if expected_count is not None and expected_count <= PUBLIC_CURSOR_GATE_SIZE:
            return

        for extra_sort in PUBLIC_COVERAGE_SORT_TYPES:
            if extra_sort != sort_type:
                partitions.append(
                    ReviewPartition(f"{label} sorted {extra_sort}", extra_sort, "ALL", filters, expected_count)
                )
        for extra_review_type in PUBLIC_COVERAGE_REVIEW_TYPES:
            if extra_review_type != "ALL":
                partitions.append(
                    ReviewPartition(
                        f"{label} reviewType {extra_review_type}",
                        sort_type,
                        extra_review_type,
                        filters,
                        expected_count,
                    )
                )

    def _expanded_public_partitions(
        self,
        *,
        goods_number: str,
        sort_type: str,
        review_type: str,
        option_counts: Dict[str, Any],
    ) -> List[ReviewPartition]:
        partitions: List[ReviewPartition] = [ReviewPartition("primary cursor", sort_type, review_type, {})]

        product_items = option_counts.get("productItemReviewCountList")
        if isinstance(product_items, list):
            for item in product_items:
                if not isinstance(item, dict) or not isinstance(item.get("itemNumber"), str):
                    continue
                self._append_option_partitions(
                    partitions,
                    label=f"product option {item['itemNumber']}",
                    sort_type=sort_type,
                    filters={"itemNumberList": [item["itemNumber"]]},
                    expected_count=_number_or_none(item.get("reviewCount")),
                )

        related_items = option_counts.get("relatedProductReviewCountList")
        if isinstance(related_items, list):
            for item in related_items:
                if not isinstance(item, dict) or not isinstance(item.get("goodsNumber"), str) or not isinstance(item.get("itemNumber"), str):
                    continue
                self._append_option_partitions(
                    partitions,
                    label=f"related option {item['goodsNumber']}:{item['itemNumber']}",
                    sort_type=sort_type,
                    filters={
                        "relateGoodsList": [{"goodsNumber": item["goodsNumber"], "itemNumber": item["itemNumber"]}]
                    },
                    expected_count=_number_or_none(item.get("reviewCount")),
                )

        for extra_sort in PUBLIC_COVERAGE_SORT_TYPES:
            if extra_sort != sort_type:
                partitions.append(ReviewPartition(f"primary sorted {extra_sort}", extra_sort, "ALL", {}))
        for extra_review_type in PUBLIC_COVERAGE_REVIEW_TYPES:
            if extra_review_type != review_type:
                partitions.append(ReviewPartition(f"primary reviewType {extra_review_type}", sort_type, extra_review_type, {}))

        unique: List[ReviewPartition] = []
        seen: Set[Tuple[str, str, str]] = set()
        for partition in partitions:
            key = self._partition_key(partition)
            if key in seen:
                continue
            seen.add(key)
            unique.append(partition)
        return unique

    def _fetch_expanded_public_reviews(
        self,
        *,
        goods_number: str,
        page_size: int,
        sort_type: str,
        review_type: str,
        delay_ms: int,
        include_raw: bool,
    ) -> Dict[str, Any]:
        warnings: List[str] = []
        reported_total: Optional[int] = None
        option_counts: Dict[str, Any] = {}

        try:
            reported_total = self.fetch_reported_review_total(goods_number)
        except OliveYoungSourceError as error:
            if error.code in _ACCESS_STOPS:
                raise
            warnings.append(f"Could not fetch Olive Young reported review total for coverage metadata: {error}")

        try:
            option_counts = self.fetch_review_option_counts(goods_number)
        except OliveYoungSourceError as error:
            if error.code in _ACCESS_STOPS:
                raise
            warnings.append(f"Could not fetch Olive Young option review counts; expanded public coverage will be limited: {error}")

        partitions = self._expanded_public_partitions(
            goods_number=goods_number,
            sort_type=sort_type,
            review_type=review_type,
            option_counts=option_counts,
        )

        reviews: List[Dict[str, Any]] = []
        raw_reviews: List[RawReview] = []
        seen: Set[int] = set()
        duplicate_count = 0
        page_count = 0
        login_required_seen = False
        refused = False
        partition_summaries: List[Dict[str, Any]] = []

        for partition in partitions:
            try:
                chain = self._fetch_cursor_chain(
                    goods_number=goods_number,
                    count=None,
                    page_size=page_size,
                    sort_type=partition.sort_type,
                    review_type=partition.review_type,
                    delay_ms=delay_ms,
                    include_raw=include_raw,
                    filters=partition.filters,
                )
            except OliveYoungSourceError as error:
                if not reviews or error.code not in _ACCESS_STOPS:
                    raise
                warnings.append(str(error))
                login_required_seen = error.code == "login_required"
                refused = not login_required_seen
                break
            pagination = chain["pagination"]
            page_count += pagination["pageCount"]
            duplicate_count += pagination["duplicateCount"]
            login_required_seen = pagination["loginRequired"]
            refused = pagination.get("accessRefused", False)
            for warning in chain.get("warnings", []):
                if warning not in warnings:
                    warnings.append(warning)

            added_count = 0
            chain_raw = chain.get("rawReviews", []) if include_raw else []
            raw_by_id = {_review_id(raw): raw for raw in chain_raw if isinstance(raw, dict)}
            for review in chain.get("reviews", []):
                review_id = _review_id(review)
                if review_id is None:
                    continue
                if review_id in seen:
                    duplicate_count += 1
                    continue
                seen.add(review_id)
                reviews.append(review)
                added_count += 1
                if include_raw and review_id in raw_by_id:
                    raw_reviews.append(raw_by_id[review_id])

            partition_summaries.append(
                {
                    "label": partition.label,
                    "sortType": partition.sort_type,
                    "reviewType": partition.review_type,
                    "filters": partition.filters,
                    "expectedCount": partition.expected_count,
                    "returnedCount": len(chain.get("reviews", [])),
                    "addedCount": added_count,
                    "pageCount": chain.get("pagination", {}).get("pageCount"),
                    "loginRequired": chain.get("pagination", {}).get("loginRequired") is True,
                }
            )

            if refused or login_required_seen or (reported_total is not None and len(reviews) >= reported_total):
                break

        returned_count = len(reviews)
        coverage = _coverage(
            "expanded-public", returned_count, reported_total, login_required_seen, refused, warnings
        )
        coverage["partitionCount"] = len(partition_summaries)
        if not coverage["complete"] and not warnings:
            warnings.append(coverage["missingReason"])

        result: Dict[str, Any] = {
            "goodsNumber": goods_number,
            "reviews": reviews,
            "pagination": {
                "requestedCount": None,
                "returnedCount": returned_count,
                "pageCount": page_count,
                "hasNext": False,
                "nextCursorId": None,
                "nextCursorScore": None,
                "nextCursorCount": None,
                "duplicateCount": duplicate_count,
                "loginRequired": login_required_seen,
                **({"accessRefused": True} if refused else {}),
            },
            "coverage": coverage,
            "coveragePartitions": partition_summaries,
            "metadata": {
                "source": "oliveyoung-expanded-public-review-apis",
                "coverage": "expanded-public",
                "transport": "curl-cffi chrome impersonation",
                "apiUrl": self.api_url,
                "reviewApiBaseUrl": self.review_api_base_url,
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
                {"label": "Olive Young mobile review stats API", "url": f"{self.review_api_base_url}/reviews/{goods_number}/stats"},
                {
                    "label": "Olive Young mobile review option counts API",
                    "url": f"{self.review_api_base_url}/reviews/options/{goods_number}/count",
                },
            ],
            "warnings": warnings,
        }
        if include_raw:
            result["rawReviews"] = raw_reviews
        return result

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
        coverage: str = "cursor",
    ) -> Dict[str, Any]:
        if coverage == "expanded-public":
            return self._fetch_expanded_public_reviews(
                goods_number=goods_number,
                page_size=page_size,
                sort_type=sort_type,
                review_type=review_type,
                delay_ms=delay_ms,
                include_raw=include_raw,
            )
        result = self._fetch_cursor_chain(
            goods_number=goods_number,
            count=count,
            page_size=page_size,
            sort_type=sort_type,
            review_type=review_type,
            delay_ms=delay_ms,
            include_raw=include_raw,
        )
        pagination = result["pagination"]
        login_required = pagination["loginRequired"]
        refused = pagination.get("accessRefused", False)
        if count is None or login_required or refused:
            total = None
            if not login_required and not refused:
                try:
                    total = self.fetch_reported_review_total(goods_number)
                except OliveYoungSourceError as error:
                    # A missing optional total must not discard the public rows.
                    result["warnings"].append(f"Review total unavailable. {error}")
                    if error.code == "login_required":
                        login_required = pagination["loginRequired"] = True
                    elif error.code == "access_refused":
                        refused = pagination["accessRefused"] = True
            if login_required or refused:
                pagination.update(hasNext=False, nextCursorId=None, nextCursorScore=None, nextCursorCount=None)
            result["coverage"] = _coverage(
                "cursor", len(result["reviews"]), total, login_required, refused, result["warnings"]
            )
        return result
