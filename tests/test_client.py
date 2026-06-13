from oliveyoung_reviews.client import CurlCffiOliveYoungReviewsClient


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
