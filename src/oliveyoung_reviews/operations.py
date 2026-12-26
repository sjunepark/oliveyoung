from __future__ import annotations

from typing import Any, Dict, Optional

from .auth import resolve_auth_cookie
from .client import CurlCffiOliveYoungReviewsClient
from .contracts import (
    COUNT_MAX,
    COUNT_MIN,
    COVERAGE_CURSOR,
    COVERAGE_EXPANDED_PUBLIC,
    COVERAGE_MODES,
    DEFAULT_DELAY_MS,
    DEFAULT_FETCH_COUNT,
    DEFAULT_PAGE_SIZE,
    DEFAULT_REVIEW_TYPE,
    DEFAULT_SORT_TYPE,
    DELAY_MS_MAX,
    DELAY_MS_MIN,
    FETCH_REVIEWS_COMMAND,
    PAGE_SIZE_MAX,
    PAGE_SIZE_MIN,
)
from .errors import RecoveryAction, ValidationError, command_recovery, safe_actual, serialize_error
from .product import product_reference, resolve_product_identifier


def validate_range(operation: str, input_data: Dict[str, Any], name: str, minimum: int, maximum: int) -> None:
    if name not in input_data:
        return
    value = input_data[name]
    if not isinstance(value, bool) and isinstance(value, int) and minimum <= value <= maximum:
        return
    raise ValidationError(
        f"{name} must be an integer from {minimum} to {maximum}.",
        code="invalid_parameter",
        operation_name=operation,
        parameter=name,
        reason="The value must be an integer within the accepted range.",
        expected=f"{minimum}..{maximum}",
        actual=safe_actual(value),
        recovery_hint=f"Run `oyreviews {operation} --help` and retry with a supported {name} value.",
        recovery_action=command_recovery(operation),
    )


def validate_bool(operation: str, input_data: Dict[str, Any], name: str) -> None:
    if name not in input_data:
        return
    value = input_data[name]
    if isinstance(value, bool):
        return
    raise ValidationError(
        f"{name} must be a boolean.",
        code="invalid_parameter",
        operation_name=operation,
        parameter=name,
        reason="The value must be true or false and cannot be coerced safely.",
        expected="Boolean true or false.",
        actual=safe_actual(value),
        recovery_hint=f"Use {name}: true or {name}: false, or remove {name} to use the default.",
        recovery_action=command_recovery(operation),
    )


def validate_string(operation: str, input_data: Dict[str, Any], name: str) -> None:
    if name not in input_data:
        return
    value = input_data[name]
    if isinstance(value, str):
        return
    raise ValidationError(
        f"{name} must be a string.",
        code="invalid_parameter",
        operation_name=operation,
        parameter=name,
        reason="The value must be text and cannot be coerced safely.",
        expected="String.",
        actual=safe_actual(value),
        recovery_hint=f"Use a string value for {name}, or remove {name} to use the default.",
        recovery_action=command_recovery(operation),
    )


def normalize_product_input(input_data: Dict[str, Any]) -> Dict[str, Any]:
    product = resolve_product_identifier(
        goods_number=input_data.get("goodsNumber"),
        product_url=input_data.get("productUrl"),
    )
    return {
        "goodsNumber": product.goods_number,
        "source": product.source,
        **({"productUrl": product.product_url} if product.product_url else {}),
    }


def normalize_fetch_reviews_input(input_data: Dict[str, Any], *, public_only: bool = False) -> Dict[str, Any]:
    if public_only and {"authCookie", "authCookieFile", "authFromCurl"}.intersection(input_data):
        raise ValidationError(
            "Public requests cannot include session inputs.",
            code="invalid_request",
            operation_name=FETCH_REVIEWS_COMMAND,
            recovery_hint="Remove private inputs and request only public data.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        )
    validate_bool(FETCH_REVIEWS_COMMAND, input_data, "all")
    validate_bool(FETCH_REVIEWS_COMMAND, input_data, "untilSourceStop")
    validate_bool(FETCH_REVIEWS_COMMAND, input_data, "includeRaw")
    validate_string(FETCH_REVIEWS_COMMAND, input_data, "sortType")
    validate_string(FETCH_REVIEWS_COMMAND, input_data, "reviewType")
    validate_string(FETCH_REVIEWS_COMMAND, input_data, "coverage")
    validate_string(FETCH_REVIEWS_COMMAND, input_data, "authCookie")
    validate_string(FETCH_REVIEWS_COMMAND, input_data, "authCookieFile")
    validate_string(FETCH_REVIEWS_COMMAND, input_data, "authFromCurl")

    coverage = input_data.get("coverage", COVERAGE_CURSOR)
    if coverage not in COVERAGE_MODES:
        raise ValidationError(
            "--coverage must be cursor or expanded-public.",
            code="invalid_parameter",
            operation_name=FETCH_REVIEWS_COMMAND,
            parameter="coverage",
            reason="The coverage mode controls whether the CLI uses only the primary cursor or public fan-out.",
            expected="cursor or expanded-public",
            actual=safe_actual(coverage),
            recovery_hint="Use --coverage cursor for normal fetches or --coverage expanded-public for best-effort public expansion.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        )

    until_source_stop = input_data.get("untilSourceStop") is True or input_data.get("all") is True
    if until_source_stop and "count" in input_data:
        raise ValidationError(
            "Provide either --until-source-stop or --count, not both.",
            code="invalid_request",
            operation_name=FETCH_REVIEWS_COMMAND,
            parameter="untilSourceStop",
            reason="--until-source-stop has no count limit, while --count sets an explicit maximum.",
            expected="Use --until-source-stop by itself, or remove it and keep --count <n>.",
            recovery_hint="Run `oyreviews fetch-reviews --help` and choose one review limit mode.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        )
    if coverage == COVERAGE_EXPANDED_PUBLIC and "count" in input_data:
        raise ValidationError(
            "--coverage expanded-public cannot be combined with --count.",
            code="invalid_request",
            operation_name=FETCH_REVIEWS_COMMAND,
            parameter="coverage",
            reason="Expanded public coverage tries to maximize deduplicated public reviews and reports completeness instead of honoring a count cap.",
            expected="Use --coverage expanded-public without --count, or use --coverage cursor with --count <n>.",
            recovery_hint="Remove --count for expanded public coverage.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        )

    validate_range(FETCH_REVIEWS_COMMAND, input_data, "count", COUNT_MIN, COUNT_MAX)
    validate_range(FETCH_REVIEWS_COMMAND, input_data, "pageSize", PAGE_SIZE_MIN, PAGE_SIZE_MAX)
    validate_range(FETCH_REVIEWS_COMMAND, input_data, "delayMs", DELAY_MS_MIN, DELAY_MS_MAX)
    product = resolve_product_identifier(
        goods_number=input_data.get("goodsNumber"),
        product_url=input_data.get("productUrl"),
    )
    auth_cookie = None if public_only else resolve_auth_cookie(input_data)

    result = {
        "goodsNumber": product.goods_number,
        "productSource": product.source,
        **({"productUrl": product.product_url} if product.product_url else {}),
        "coverage": coverage,
        "pageSize": input_data.get("pageSize", DEFAULT_PAGE_SIZE),
        "sortType": input_data.get("sortType", DEFAULT_SORT_TYPE),
        "reviewType": input_data.get("reviewType", DEFAULT_REVIEW_TYPE),
        "delayMs": input_data.get("delayMs", DEFAULT_DELAY_MS),
        "includeRaw": input_data.get("includeRaw") is True,
        **({"authCookie": auth_cookie} if auth_cookie else {}),
    }
    if until_source_stop:
        result["untilSourceStop"] = True
    elif coverage != COVERAGE_EXPANDED_PUBLIC:
        result["count"] = input_data.get("count", DEFAULT_FETCH_COUNT)
    return result


def normalize_product_operation(operation_input: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "goodsNumber": operation_input["goodsNumber"],
        "source": operation_input["source"],
        **({"productUrl": operation_input["productUrl"]} if operation_input.get("productUrl") else {}),
        "references": [product_reference(operation_input["goodsNumber"])],
        "warnings": [],
    }


def fetch_reviews_operation(operation_input: Dict[str, Any]) -> Dict[str, Any]:
    client = CurlCffiOliveYoungReviewsClient(auth_cookie=operation_input.get("authCookie"))
    return client.fetch_reviews(
        goods_number=operation_input["goodsNumber"],
        count=(
            None
            if operation_input.get("untilSourceStop") is True or operation_input["coverage"] == COVERAGE_EXPANDED_PUBLIC
            else operation_input["count"]
        ),
        page_size=operation_input["pageSize"],
        sort_type=operation_input["sortType"],
        review_type=operation_input["reviewType"],
        delay_ms=operation_input["delayMs"],
        include_raw=operation_input["includeRaw"],
        coverage=operation_input["coverage"],
    )


def redact_input(input_data: Dict[str, Any]) -> Dict[str, Any]:
    if "authCookie" not in input_data:
        return input_data
    redacted = dict(input_data)
    redacted["authCookie"] = "<redacted>"
    return redacted


def success_envelope(
    command: str,
    input_data: Dict[str, Any],
    result: Dict[str, Any],
    *,
    source: str,
    metadata: Optional[Dict[str, Any]] = None,
    response_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    envelope_metadata: Dict[str, Any] = {"source": source}
    if metadata:
        envelope_metadata.update(metadata)

    return {
        "ok": True,
        "command": command,
        "input": redact_input(input_data),
        "result": result if response_result is None else response_result,
        "metadata": envelope_metadata,
        "references": result.get("references", []),
        "warnings": result.get("warnings", []),
    }


def failure_envelope(command: str, error: BaseException, *, source: str) -> Dict[str, Any]:
    return {
        "ok": False,
        "command": command,
        "error": serialize_error(error),
        "metadata": {"source": source},
        "warnings": [],
    }


def unknown_command_error(command: str) -> ValidationError:
    return ValidationError(
        f"{command} is not a known command.",
        code="invalid_request",
        actual=command,
        expected="normalize-product or fetch-reviews",
        recovery_hint="Run `oyreviews --help` to inspect available commands.",
        recovery_action=RecoveryAction(kind="inspect_tool_help"),
    )
