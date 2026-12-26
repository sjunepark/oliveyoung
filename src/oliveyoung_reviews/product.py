from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional
from urllib.parse import parse_qs, urlparse

from .errors import ProductIdentifierError

GOODS_NUMBER_PATTERN = re.compile(r"^A\d{12}$")
OLIVE_YOUNG_PRODUCT_HOSTS = {"www.oliveyoung.co.kr", "m.oliveyoung.co.kr", "oliveyoung.co.kr"}
PRODUCT_URL_EXAMPLE = "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676"


@dataclass(frozen=True)
class ProductIdentifier:
    goods_number: str
    source: str
    product_url: Optional[str] = None


def normalize_goods_number(value: str) -> str:
    return value.strip()


def is_olive_young_goods_number(value: str) -> bool:
    return bool(GOODS_NUMBER_PATTERN.fullmatch(normalize_goods_number(value)))


def parse_goods_number_from_product_url(value: str) -> Optional[str]:
    parsed = urlparse(value)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc:
        return None

    host = parsed.hostname.lower() if parsed.hostname else ""
    if host not in OLIVE_YOUNG_PRODUCT_HOSTS:
        return None

    goods_values = parse_qs(parsed.query).get("goodsNo")
    if not goods_values:
        return None

    goods_number = normalize_goods_number(goods_values[0])
    return goods_number if is_olive_young_goods_number(goods_number) else None


def resolve_product_identifier(*, goods_number: Optional[str] = None, product_url: Optional[str] = None) -> ProductIdentifier:
    if goods_number is not None and product_url is not None:
        raise ProductIdentifierError(
            "goodsNumber",
            {"goodsNumber": goods_number, "productUrl": "<redacted>"},
            "Provide only one product identifier: goodsNumber or productUrl.",
            reason="goodsNumber and productUrl are mutually exclusive.",
            expected="Exactly one of --goods-number or --product-url.",
            recovery_hint="Remove one product identifier and retry.",
        )

    if goods_number is not None:
        normalized = normalize_goods_number(goods_number)
        if not is_olive_young_goods_number(normalized):
            raise ProductIdentifierError(
                "goodsNumber",
                goods_number,
                "goodsNumber must be an Olive Young product id like A000000239676.",
                reason="Expected A followed by 12 digits.",
                expected="A000000239676",
                recovery_hint="Copy the goodsNo value from an Olive Young product URL and retry with --goods-number.",
            )
        return ProductIdentifier(goods_number=normalized, source="goodsNumber")

    if product_url is not None:
        parsed = urlparse(product_url)
        host = parsed.hostname.lower() if parsed.hostname else ""
        goods_number_from_url = parse_goods_number_from_product_url(product_url)
        if goods_number_from_url is None:
            if host and host not in OLIVE_YOUNG_PRODUCT_HOSTS:
                reason = "The URL host is not an Olive Young product host."
                message = "productUrl must be an Olive Young product URL."
            else:
                reason = "Could not extract a goodsNo value shaped like A000000239676."
                message = "productUrl must include a valid goodsNo query parameter."
            raise ProductIdentifierError(
                "productUrl",
                "<redacted>",
                message,
                reason=reason,
                expected=PRODUCT_URL_EXAMPLE,
                recovery_hint=(
                    "Copy the Olive Young product detail URL containing goodsNo=..., "
                    "or retry with --goods-number A000000239676 if you only have the product id."
                ),
            )
        # Keep tracking parameters and other private URL components out of envelopes.
        return ProductIdentifier(
            goods_number=goods_number_from_url,
            source="productUrl",
            product_url=product_reference(goods_number_from_url)["url"],
        )

    raise ProductIdentifierError(
        "goodsNumber",
        None,
        "Provide goodsNumber or productUrl.",
        expected="--goods-number A000000239676 or --product-url with goodsNo=A000000239676.",
        recovery_hint="Run `oyreviews normalize-product --help` and retry with one product identifier.",
    )


def product_reference(goods_number: str) -> dict:
    return {
        "label": "Olive Young product page",
        "url": f"https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo={goods_number}",
    }
