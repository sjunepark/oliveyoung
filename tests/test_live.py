import os

import pytest

from oliveyoung_reviews.client import CurlCffiOliveYoungReviewsClient


pytestmark = pytest.mark.skipif(
    os.environ.get("LIVE_OLIVEYOUNG_TESTS") != "1",
    reason="set LIVE_OLIVEYOUNG_TESTS=1 to make actual Olive Young requests",
)


def test_live_fetches_one_review_with_curl_cffi():
    client = CurlCffiOliveYoungReviewsClient()

    result = client.fetch_reviews(goods_number="A000000239676", count=1, page_size=50, delay_ms=0)

    assert result["goodsNumber"] == "A000000239676"
    assert result["pagination"]["returnedCount"] == 1
    assert result["reviews"][0]["reviewId"]
    assert result["metadata"]["transport"] == "curl-cffi chrome impersonation"
