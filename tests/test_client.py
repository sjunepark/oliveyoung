import pytest

from oliveyoung_reviews.client import CurlCffiOliveYoungReviewsClient
from oliveyoung_reviews.errors import OliveYoungSourceError, serialize_error


class FakeResponse:
    def __init__(self, payload=None, *, status_code=200, headers=None, text=""):
        self._payload = payload
        self.status_code = status_code
        self.headers = headers or {"content-type": "application/json"}
        self.text = text

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.gets = []
        self.posts = []

    def get(self, url, *, timeout):
        self.gets.append((url, timeout))
        return FakeResponse(headers={"content-type": "text/html;charset=UTF-8"}, text="ok")

    def post(self, url, *, json, headers, timeout):
        self.posts.append((url, json, headers, timeout))
        return FakeResponse(
            {
                "data": {
                    "goodsReviewList": [
                        {
                            "reviewId": 1,
                            "content": "좋아요\r\n재구매합니다",
                            "reviewScore": 5,
                            "createdDateTime": "2026-06-13T10:20:30",
                            "reviewType": "OFFLINE",
                            "hasPhoto": True,
                            "photoReviewList": [{"url": "https://example.test/photo.jpg"}],
                            "isRepurchase": True,
                            "recommendCount": 2,
                            "usefulPoint": 88,
                            "goodsDto": {"optionName": "트리트먼트 200ml 더블기획"},
                            "profileDto": {
                                "memberNickname": "torim****",
                                "reviewerRank": 464,
                                "isTopReviewer": True,
                                "isShutterbrity": False,
                                "skinType": "A03",
                                "skinTone": "B03",
                                "skinTrouble": ["C08", "C11"],
                            },
                        },
                        {"reviewId": 1, "content": "duplicate"},
                    ],
                    "hasNext": False,
                    "nextCursorId": None,
                    "nextCursorScore": None,
                    "nextCursorCount": None,
                    "loginRequired": False,
                }
            }
        )


class AllPagesSession:
    def __init__(self):
        self.headers = {}
        self.posts = []

    def get(self, url, *, timeout):
        return FakeResponse(headers={"content-type": "text/html;charset=UTF-8"}, text="ok")

    def post(self, url, *, json, headers, timeout):
        self.posts.append(json)
        if len(self.posts) == 1:
            return FakeResponse(
                {
                    "data": {
                        "goodsReviewList": [{"reviewId": 1, "content": "first"}],
                        "hasNext": True,
                        "nextCursorId": 1,
                        "nextCursorScore": None,
                        "nextCursorCount": 1,
                    }
                }
            )
        return FakeResponse(
            {
                "data": {
                    "goodsReviewList": [{"reviewId": 2, "content": "second"}],
                    "hasNext": False,
                    "nextCursorId": None,
                    "nextCursorScore": None,
                    "nextCursorCount": None,
                }
            }
        )


class CursorCoverageSession(AllPagesSession):
    def get(self, url, *, timeout):
        if url.endswith("/stats"):
            return FakeResponse({"data": {"reviewCount": 3}})
        return FakeResponse(headers={"content-type": "text/html;charset=UTF-8"}, text="ok")

    def post(self, url, *, json, headers, timeout):
        self.posts.append(json)
        if len(self.posts) == 1:
            return FakeResponse(
                {
                    "data": {
                        "goodsReviewList": [{"reviewId": 1, "content": "first"}],
                        "hasNext": True,
                        "nextCursorId": 1,
                        "nextCursorScore": None,
                        "nextCursorCount": 1,
                        "loginRequired": False,
                    }
                }
            )
        return FakeResponse(
            {
                "data": {
                    "goodsReviewList": [{"reviewId": 2, "content": "second"}],
                    "hasNext": False,
                    "nextCursorId": None,
                    "nextCursorScore": None,
                    "nextCursorCount": None,
                    "loginRequired": True,
                }
            }
        )


class FailingWarmupSession:
    def __init__(self):
        self.headers = {}

    def get(self, url, *, timeout):
        raise TimeoutError("timed out")

    def post(self, url, *, json, headers, timeout):  # pragma: no cover - warmup fails first
        raise AssertionError("not reached")


class ExpandedPublicSession:
    def __init__(self, *, reported_count=3):
        self.headers = {}
        self.gets = []
        self.posts = []
        self.reported_count = reported_count

    def get(self, url, *, timeout):
        self.gets.append(url)
        if url.endswith("/stats"):
            return FakeResponse({"data": {"reviewCount": self.reported_count}})
        if url.endswith("/count"):
            return FakeResponse(
                {
                    "data": {
                        "productItemReviewCountList": [
                            {"goodsNumber": "A000000239676", "itemNumber": "001", "reviewCount": 2}
                        ],
                        "relatedProductReviewCountList": [],
                    }
                }
            )
        return FakeResponse(headers={"content-type": "text/html;charset=UTF-8"}, text="ok")

    def post(self, url, *, json, headers, timeout):
        self.posts.append(json)
        if json.get("itemNumberList") == ["001"]:
            rows = [{"reviewId": 1, "content": "first"}, {"reviewId": 2, "content": "second"}]
        elif json.get("reviewType") == "PHOTO":
            rows = [{"reviewId": 3, "content": "photo", "hasPhoto": True}]
        else:
            rows = [{"reviewId": 1, "content": "first"}]
        return FakeResponse(
            {
                "data": {
                    "goodsReviewList": rows,
                    "hasNext": False,
                    "nextCursorId": None,
                    "nextCursorScore": None,
                    "nextCursorCount": None,
                    "loginRequired": False,
                }
            }
        )


class SourceFailurePayloadSession:
    def __init__(self):
        self.headers = {}

    def get(self, url, *, timeout):
        return FakeResponse(headers={"content-type": "text/html;charset=UTF-8"}, text="ok")

    def post(self, url, *, json, headers, timeout):
        return FakeResponse(
            {"status": "FAIL", "message": "blocked", "data": None},
            headers={"content-type": "application/json"},
            text='{"status":"FAIL"}',
        )


class FailingPostSession:
    def __init__(self):
        self.headers = {}

    def get(self, url, *, timeout):
        return FakeResponse(headers={"content-type": "text/html;charset=UTF-8"}, text="ok")

    def post(self, url, *, json, headers, timeout):
        raise TimeoutError("timed out")


def test_warms_product_page_posts_cursor_payload_dedupes_and_normalizes():
    session = FakeSession()
    client = CurlCffiOliveYoungReviewsClient(session=session)

    result = client.fetch_reviews(
        goods_number="A000000239676",
        count=10,
        page_size=50,
        sort_type="DATETIME_DESC",
        review_type="ALL",
        delay_ms=0,
        include_raw=False,
    )

    assert [url for url, _timeout in session.gets] == [
        "https://www.oliveyoung.co.kr/",
        "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676",
    ]
    assert session.posts[0][1] == {
        "goodsNumber": "A000000239676",
        "size": 50,
        "sortType": "DATETIME_DESC",
        "reviewType": "ALL",
        "cursorId": None,
        "cursorScore": None,
        "cursorCount": None,
    }
    assert session.posts[0][2]["Referer"].endswith("goodsNo=A000000239676")
    assert result["reviews"][0]["content"] == "좋아요\r\n재구매합니다"
    assert result["pagination"]["duplicateCount"] == 1
    assert result["metadata"]["pageSize"] == 50
    assert result["metadata"]["authCookieProvided"] is False


def test_auth_cookie_is_sent_on_warmup_session_and_review_post():
    session = FakeSession()
    client = CurlCffiOliveYoungReviewsClient(session=session, auth_cookie="OYSESSIONID=abc; other=def")

    result = client.fetch_reviews(goods_number="A000000239676", count=1)

    assert session.headers["Cookie"] == "OYSESSIONID=abc; other=def"
    assert session.posts[0][2]["Cookie"] == "OYSESSIONID=abc; other=def"
    assert result["metadata"]["authCookieProvided"] is True


def test_fetch_all_uses_cursors_until_source_has_no_next_page():
    session = AllPagesSession()
    client = CurlCffiOliveYoungReviewsClient(session=session)

    result = client.fetch_reviews(goods_number="A000000239676", count=None, page_size=50)

    assert [review["reviewId"] for review in result["reviews"]] == [1, 2]
    assert result["pagination"] == {
        "requestedCount": None,
        "returnedCount": 2,
        "pageCount": 2,
        "hasNext": False,
        "nextCursorId": None,
        "nextCursorScore": None,
        "nextCursorCount": None,
        "duplicateCount": 0,
        "loginRequired": False,
    }
    assert session.posts[1]["cursorId"] == 1
    assert session.posts[1]["cursorCount"] == 1


def test_cursor_login_stop_reports_partial_coverage_without_requesting_more_data():
    session = CursorCoverageSession()
    client = CurlCffiOliveYoungReviewsClient(session=session)

    result = client.fetch_reviews(goods_number="A000000239676", count=None, page_size=50)

    assert result["coverage"] == {
        "mode": "cursor",
        "reportedTotal": None,
        "returnedCount": 2,
        "complete": False,
        "coveragePercent": None,
        "missingCount": None,
        "missingReason": "The source requires sign-in. Public coverage is incomplete.",
        "loginRequired": True,
    }
    assert any("loginRequired" in warning for warning in result["warnings"])
    assert any("Leave sign-in to the user" in warning for warning in result["warnings"])
    assert all("--from-curl" not in warning for warning in result["warnings"])


def test_expanded_public_coverage_uses_stats_options_dedupes_and_reports_completeness():
    session = ExpandedPublicSession()
    client = CurlCffiOliveYoungReviewsClient(session=session)

    result = client.fetch_reviews(goods_number="A000000239676", count=None, coverage="expanded-public")

    assert [review["reviewId"] for review in result["reviews"]] == [1, 2, 3]
    assert result["coverage"] == {
        "mode": "expanded-public",
        "reportedTotal": 3,
        "returnedCount": 3,
        "complete": True,
        "coveragePercent": 100.0,
        "missingCount": 0,
        "missingReason": None,
        "partitionCount": len(result["coveragePartitions"]),
        "loginRequired": False,
    }
    assert any(post.get("itemNumberList") == ["001"] for post in session.posts)
    assert any(post.get("reviewType") == "PHOTO" for post in session.posts)
    assert result["pagination"]["duplicateCount"] >= 1
    assert result["pagination"]["hasNext"] is False
    assert result["metadata"]["coverage"] == "expanded-public"


def test_expanded_public_incomplete_coverage_does_not_claim_cursor_continuation():
    session = ExpandedPublicSession(reported_count=4)
    client = CurlCffiOliveYoungReviewsClient(session=session)

    result = client.fetch_reviews(goods_number="A000000239676", count=None, coverage="expanded-public")

    assert result["coverage"]["complete"] is False
    assert result["coverage"]["missingCount"] == 1
    assert result["coverage"]["missingReason"] == "Expanded public endpoint coverage did not match the reported review total."
    assert result["pagination"]["hasNext"] is False
    assert result["pagination"]["nextCursorId"] is None
    assert result["pagination"]["nextCursorScore"] is None
    assert result["pagination"]["nextCursorCount"] is None


def test_expanded_public_high_count_product_options_get_variant_partitions():
    client = CurlCffiOliveYoungReviewsClient(session=FakeSession())

    partitions = client._expanded_public_partitions(
        goods_number="A000000239676",
        sort_type="DATETIME_DESC",
        review_type="ALL",
        option_counts={
            "productItemReviewCountList": [
                {"goodsNumber": "A000000239676", "itemNumber": "001", "reviewCount": 999}
            ],
            "relatedProductReviewCountList": [],
        },
    )

    product_variants = [
        (partition.sort_type, partition.review_type)
        for partition in partitions
        if partition.filters.get("itemNumberList") == ["001"]
    ]
    assert product_variants == [
        ("DATETIME_DESC", "ALL"),
        ("USEFUL_SCORE_DESC", "ALL"),
        ("RATING_DESC", "ALL"),
        ("RATING_ASC", "ALL"),
        ("RECOMMENDED_DESC", "ALL"),
        ("DATETIME_DESC", "PHOTO"),
        ("DATETIME_DESC", "MONTHLY"),
        ("DATETIME_DESC", "REPURCHASE"),
    ]


def test_wraps_warmup_request_failures_as_source_errors():
    client = CurlCffiOliveYoungReviewsClient(session=FailingWarmupSession())

    with pytest.raises(OliveYoungSourceError) as error:
        client.fetch_reviews(goods_number="A000000239676", count=1)

    serialized = serialize_error(error.value)
    assert serialized["code"] == "request_failed"
    assert serialized["recoverable"] is True
    assert serialized["retryable"] is True
    assert serialized["sourceUrl"] == "https://www.oliveyoung.co.kr/"
    assert "Retry" in serialized["recoveryHint"]


def test_wraps_post_request_failures_as_source_errors():
    client = CurlCffiOliveYoungReviewsClient(session=FailingPostSession())

    with pytest.raises(OliveYoungSourceError) as error:
        client.fetch_reviews(goods_number="A000000239676", count=1)

    serialized = serialize_error(error.value)
    assert serialized["code"] == "request_failed"
    assert serialized["recoverable"] is True
    assert serialized["retryable"] is True
    assert serialized["sourceUrl"] == "https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor"
    assert "--delay-ms" in serialized["recoveryHint"]


def test_wraps_source_failure_payloads_as_source_errors():
    client = CurlCffiOliveYoungReviewsClient(session=SourceFailurePayloadSession())

    with pytest.raises(OliveYoungSourceError) as error:
        client.fetch_reviews(goods_number="A000000239676", count=1)

    serialized = serialize_error(error.value)
    assert serialized["code"] == "unexpected_json_shape"
    assert serialized["recoverable"] is True
    assert serialized["retryable"] is True
    assert serialized["sourceUrl"] == "https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor"
    assert "cursor API response" in serialized["recoveryHint"]


@pytest.mark.parametrize("mode,count", [("cursor", 50), ("cursor", None), ("expanded-public", None)])
def test_login_signal_ends_all_requests_even_when_the_count_matches(mode, count):
    class Gated(ExpandedPublicSession):
        def get(self, url, *, timeout):
            assert not self.posts, "no metadata requests after a login gate"
            return super().get(url, timeout=timeout)

        def post(self, url, **kwargs):
            assert not self.posts, "no further pages or filters after a login gate"
            self.posts.append(url)
            return FakeResponse({"data": {
                "goodsReviewList": [{"reviewId": 1, "content": "public"}],
                "hasNext": True, "nextCursorId": 2, "nextCursorCount": 1, "nextCursorScore": 3,
                "loginRequired": True,
            }})

    session = Gated(reported_count=1)
    result = CurlCffiOliveYoungReviewsClient(session=session).fetch_reviews(
        goods_number="A000000239676", count=count, coverage=mode
    )
    assert len(session.posts) == 1
    assert len(result["reviews"]) == 1
    assert result["coverage"]["complete"] is False
    assert result["coverage"]["loginRequired"] is True
    assert result["pagination"]["hasNext"] is False
    for key in ("nextCursorId", "nextCursorCount", "nextCursorScore"):
        assert result["pagination"][key] is None


@pytest.mark.parametrize("status", [401, 403, 429])
def test_refused_metadata_stops_expansion(status):
    class Refused(ExpandedPublicSession):
        def get(self, url, *, timeout):
            if url.endswith("/stats"):
                return FakeResponse(status_code=status)
            return super().get(url, timeout=timeout)

    session = Refused()
    with pytest.raises(OliveYoungSourceError) as denied:
        CurlCffiOliveYoungReviewsClient(session=session).fetch_reviews(
            goods_number="A000000239676", count=None, coverage="expanded-public"
        )
    assert denied.value.status == status and not denied.value.retryable
    assert not session.posts and not any(url.endswith("/count") for url in session.gets)


@pytest.mark.parametrize("http_status", [200, 400])
@pytest.mark.parametrize("stage", ["warmup", "stats", "options", "page"])
@pytest.mark.parametrize("gate", [
    {"loginRequired": True},
    {"status": "LOGIN_REQUIRED"},
    {"status": "FAIL", "data": {"loginRequired": True}},
])
def test_sign_in_messages_stop_every_response_path(stage, gate, http_status):
    class Gated(ExpandedPublicSession):
        blocked = False

        def get(self, url, *, timeout):
            assert not self.blocked
            if stage == "warmup" or (stage == "stats" and url.endswith("/stats")) or (
                stage == "options" and url.endswith("/count")
            ):
                self.blocked = True
                return FakeResponse(gate, status_code=http_status)
            return super().get(url, timeout=timeout)

        def post(self, url, **kwargs):
            assert not self.blocked
            self.blocked = True
            return FakeResponse(gate, status_code=http_status)

    client = CurlCffiOliveYoungReviewsClient(session=Gated())
    with pytest.raises(OliveYoungSourceError) as stopped:
        client.fetch_reviews(goods_number="A000000239676", count=None, coverage="expanded-public")
    assert stopped.value.code == "login_required"
    assert not stopped.value.retryable


@pytest.mark.parametrize("mode", ["cursor", "expanded-public"])
@pytest.mark.parametrize("status", [403, 400])
def test_refusal_on_second_page_keeps_rows_and_ends_coverage(mode, status):
    class Partial(ExpandedPublicSession):
        def post(self, url, **kwargs):
            self.posts.append(url)
            if len(self.posts) == 1:
                return FakeResponse({"data": {
                    "goodsReviewList": [{"reviewId": 1, "content": "first"}],
                    "hasNext": True, "nextCursorId": 1,
                }})
            return FakeResponse({"status": "LOGIN_REQUIRED"}, status_code=status)

    session = Partial()
    result = CurlCffiOliveYoungReviewsClient(session=session).fetch_reviews(
        goods_number="A000000239676", count=None, coverage=mode
    )
    assert len(session.posts) == 2
    assert len(result["reviews"]) == 1 and not result["pagination"]["hasNext"]
    assert not result["coverage"]["complete"]
    if status == 403:
        assert "403" in str(result["warnings"])
    else:
        assert result["coverage"]["loginRequired"]


def test_optional_total_can_require_sign_in_after_a_successful_cursor_page():
    class Partial(ExpandedPublicSession):
        def post(self, url, **kwargs):
            return FakeResponse({"data": {
                "goodsReviewList": [{"reviewId": 1}], "hasNext": False, "nextCursorId": 2,
            }})

        def get(self, url, *, timeout):
            if url.endswith("/stats"):
                return FakeResponse({"data": {"loginRequired": True}})
            return super().get(url, timeout=timeout)

    result = CurlCffiOliveYoungReviewsClient(session=Partial()).fetch_reviews(
        goods_number="A000000239676", count=None
    )
    assert len(result["reviews"]) == 1
    assert result["coverage"]["loginRequired"] and not result["coverage"]["complete"]
    assert result["pagination"]["nextCursorId"] is None


@pytest.mark.parametrize("mode", ["cursor", "expanded-public"])
def test_a_reported_total_smaller_than_the_unique_count_is_inconsistent(mode):
    class Excess(ExpandedPublicSession):
        def post(self, url, **kwargs):
            return FakeResponse({"data": {"goodsReviewList": [
                {"reviewId": 1}, {"reviewId": 1}, {"reviewId": 2},
            ]}})

    result = CurlCffiOliveYoungReviewsClient(session=Excess(reported_count=1)).fetch_reviews(
        goods_number="A000000239676", count=None, coverage=mode
    )
    assert result["pagination"]["duplicateCount"] == 1
    assert not result["coverage"]["complete"]
    assert result["coverage"]["coveragePercent"] is None
    assert result["coverage"]["missingCount"] is None
    assert result["warnings"]
