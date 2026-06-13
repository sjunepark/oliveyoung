import pytest

from oliveyoung_reviews.product import parse_goods_number_from_product_url, resolve_product_identifier
from oliveyoung_reviews.errors import ProductIdentifierError


def test_resolves_goods_number():
    product = resolve_product_identifier(goods_number=" A000000239676 ")

    assert product.goods_number == "A000000239676"
    assert product.source == "goodsNumber"


def test_extracts_goods_number_from_strict_olive_young_url():
    goods_number = parse_goods_number_from_product_url(
        "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676"
    )

    assert goods_number == "A000000239676"


def test_rejects_foreign_product_url_with_retry_guidance():
    with pytest.raises(ProductIdentifierError) as error:
        resolve_product_identifier(product_url="https://example.com/item?goodsNo=A000000239676")

    assert error.value.parameter == "productUrl"
    assert "Olive Young" in str(error.value)
    assert "--goods-number" in error.value.recovery_hint
