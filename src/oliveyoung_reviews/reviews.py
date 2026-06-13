from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

RawReview = Dict[str, Any]

CSV_COLUMNS = [
    "reviewId",
    "date",
    "score",
    "nickname",
    "reviewerRank",
    "isTopReviewer",
    "isShutterbrity",
    "skinType",
    "skinTone",
    "skinTrouble",
    "optionName",
    "recommendCount",
    "usefulPoint",
    "hasPhoto",
    "photoCount",
    "isRepurchase",
    "reviewType",
    "content",
]


def _record(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _number(value: Any) -> Optional[float]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    return None


def _string(value: Any) -> Optional[str]:
    return value if isinstance(value, str) else None


def _string_array(value: Any) -> List[str]:
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _date_only(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if len(text) >= 10 and text[4:5] == "-" and text[7:8] == "-":
        return text[:10]
    for fmt in ("%Y.%m.%d", "%Y/%m/%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(text[:19], fmt).date().isoformat()
        except ValueError:
            pass
    return text


def normalize_review(review: RawReview) -> Dict[str, Any]:
    review_id = _number(review.get("reviewId"))
    if review_id is None:
        raise ValueError("Review is missing numeric reviewId.")

    goods_dto = _record(review.get("goodsDto"))
    profile_dto = _record(review.get("profileDto"))
    photo_review_list = review.get("photoReviewList") if isinstance(review.get("photoReviewList"), list) else []

    return {
        "reviewId": int(review_id),
        "date": _date_only(review.get("createdDateTime")),
        "score": _number(review.get("reviewScore")),
        "nickname": _string(profile_dto.get("memberNickname")),
        "reviewerRank": _number(profile_dto.get("reviewerRank")),
        "isTopReviewer": profile_dto.get("isTopReviewer") is True,
        "isShutterbrity": profile_dto.get("isShutterbrity") is True,
        "skinType": _string(profile_dto.get("skinType")),
        "skinTone": _string(profile_dto.get("skinTone")),
        "skinTrouble": _string_array(profile_dto.get("skinTrouble")),
        "optionName": _string(goods_dto.get("optionName")),
        "recommendCount": _number(review.get("recommendCount")),
        "usefulPoint": _number(review.get("usefulPoint")),
        "hasPhoto": review.get("hasPhoto") is True,
        "photoCount": len(photo_review_list),
        "isRepurchase": review.get("isRepurchase") is True,
        "isMonthUseReview": review.get("isMonthUseReview") is True,
        "isMonthOverReview": review.get("isMonthOverReview") is True,
        "reviewType": _string(review.get("reviewType")),
        "content": _string(review.get("content")) or "",
    }


def reviews_to_csv(reviews: Iterable[Dict[str, Any]]) -> str:
    output = io.StringIO()
    output.write("\ufeff")
    writer = csv.DictWriter(output, fieldnames=CSV_COLUMNS, extrasaction="ignore", lineterminator="\r\n")
    writer.writeheader()
    for review in reviews:
        row = dict(review)
        if isinstance(row.get("skinTrouble"), list):
            row["skinTrouble"] = ";".join(row["skinTrouble"])
        writer.writerow(row)
    return output.getvalue()
