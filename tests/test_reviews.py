from oliveyoung_reviews.reviews import normalize_review, reviews_to_csv


def sample_review():
    return {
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
    }


def test_normalizes_review_fields():
    assert normalize_review(sample_review()) == {
        "reviewId": 1,
        "date": "2026-06-13",
        "score": 5,
        "nickname": "torim****",
        "reviewerRank": 464,
        "isTopReviewer": True,
        "isShutterbrity": False,
        "skinType": "A03",
        "skinTone": "B03",
        "skinTrouble": ["C08", "C11"],
        "optionName": "트리트먼트 200ml 더블기획",
        "recommendCount": 2,
        "usefulPoint": 88,
        "hasPhoto": True,
        "photoCount": 1,
        "isRepurchase": True,
        "isMonthUseReview": False,
        "isMonthOverReview": False,
        "reviewType": "OFFLINE",
        "content": "좋아요\r\n재구매합니다",
    }


def test_csv_is_excel_friendly_and_quoted():
    csv_text = reviews_to_csv([normalize_review(sample_review())])

    assert csv_text.startswith("\ufeffreviewId,date")
    assert '"좋아요\r\n재구매합니다"' in csv_text
    assert "C08;C11" in csv_text
