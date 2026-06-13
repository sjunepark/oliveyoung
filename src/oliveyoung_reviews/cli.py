from __future__ import annotations

import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .client import CurlCffiOliveYoungReviewsClient
from .errors import ProductIdentifierError, RecoveryAction, ValidationError, command_recovery, safe_actual, serialize_error
from .product import PRODUCT_URL_EXAMPLE, product_reference, resolve_product_identifier
from .reviews import reviews_to_csv

COMMANDS = {"normalize-product", "fetch-reviews"}

ROOT_HELP = """Olive Young Reviews CLI

Usage:
  oyreviews --help
  oyreviews normalize-product --goods-number A000000239676 [--pretty]
  oyreviews normalize-product --product-url <url> [--pretty]
  oyreviews fetch-reviews --goods-number A000000239676 [--count 50] [--page-size 50] [--pretty]
  oyreviews fetch-reviews --goods-number A000000239676 --until-source-stop [--page-size 50] [--cookie-file cookies.txt]
  oyreviews fetch-reviews --goods-number A000000239676 --coverage expanded-public [--page-size 50]
  oyreviews fetch-reviews --product-url <url> --format csv --out reviews.csv

Commands:
  normalize-product   Validate a goods number or extract it from a strict Olive Young product URL without network access.
  fetch-reviews       Use curl-cffi Chrome impersonation, warm up an Olive Young session, and fetch cursor-paginated reviews.

MCP:
  oyreviews-mcp       Start the stdio MCP server for agent hosts.

Output:
  Commands print exactly one JSON response object to stdout on success and failure.
  Use --pretty for indented JSON. Use --format csv with --out to write Excel-friendly UTF-8-BOM CSV.

Cautions:
  The review endpoint is session-gated and may reject short sequential systematic requests. Public unauthenticated sessions may stop before the displayed total review count. Use authorized session material through --cookie, --cookie-file, --from-curl, or OLIVEYOUNG_COOKIE when exact authenticated coverage is required.
"""

NORMALIZE_HELP = f"""Normalize Olive Young product id

Validate a goods number or extract it from an Olive Young product URL without network access.

Usage:
  oyreviews normalize-product --goods-number A000000239676 [--pretty]
  oyreviews normalize-product --product-url '{PRODUCT_URL_EXAMPLE}' [--pretty]

Options:
  --goods-number <id>       Olive Young goodsNo value, e.g. A000000239676.
  --product-url <url>       Strict Olive Young product detail URL on www.oliveyoung.co.kr or m.oliveyoung.co.kr containing goodsNo=... .
  --pretty                  Pretty-print the JSON response envelope.
  -h, --help                Display this help.

Result:
  Returns the normalized Olive Young goodsNumber, source, references, and warnings.
"""

FETCH_HELP = f"""Fetch Olive Young product reviews

Use curl-cffi Chrome impersonation, warm up an Olive Young session, call the mobile cursor review JSON API, deduplicate by reviewId, and return normalized review rows.

Usage:
  oyreviews fetch-reviews --goods-number A000000239676 --count 50 [--page-size 50]
  oyreviews fetch-reviews --goods-number A000000239676 --until-source-stop [--page-size 50] [--cookie '<Cookie header>']
  oyreviews fetch-reviews --goods-number A000000239676 --coverage expanded-public [--page-size 50]
  oyreviews fetch-reviews --product-url '{PRODUCT_URL_EXAMPLE}' --format csv --out reviews.csv

Options:
  --goods-number <id>       Olive Young goodsNo value, e.g. A000000239676.
  --product-url <url>       Strict Olive Young product detail URL on www.oliveyoung.co.kr or m.oliveyoung.co.kr containing goodsNo=... .
  --count <n>               Maximum deduplicated reviews to return (1..1000, default 50 with --coverage cursor). Cannot be combined with --until-source-stop or --coverage expanded-public.
  --until-source-stop       Follow the primary cursor until Olive Young stops the current session. This is not guaranteed to match the displayed total without auth.
  --all                     Deprecated alias for --until-source-stop; kept for compatibility but intentionally not documented as exact all-review export.
  --coverage <mode>         cursor or expanded-public (default cursor). expanded-public fans out across public filters and reports completeness; it is best-effort, not authenticated exact coverage.
  --page-size <n>           Cursor page size (1..100, default 50). 50 is empirically verified for public cursor fetches; larger values should be revalidated.
  --size <n>                Deprecated alias for --page-size.
  --sort-type <value>       Olive Young sort type (default DATETIME_DESC). expanded-public also uses observed source sort variants.
  --review-type <value>     Olive Young review filter (default ALL). expanded-public also uses observed source review-type variants.
  --delay-ms <n>            Optional delay between cursor pages (0..10000, default 0). Use this if the server rejects short sequential systematic requests.
  --cookie <cookie>         Raw Cookie header from an authorized logged-in Olive Young session. Overrides --cookie-file, --from-curl, and OLIVEYOUNG_COOKIE. Redacted from output.
  --cookie-file <path>      Read a raw Cookie header from a local file managed by the user, agent, or CI secret store. Redacted from output.
  --from-curl <path>        Read a copied authenticated cURL request and extract its Cookie header. Redacted from output.
  --include-raw             Include raw source review objects in the JSON result.
  --format <json|csv>       Write JSON or CSV when --out is provided (default json). CSV requires --out.
  --out <path>              Write result data to a file; stdout remains a JSON envelope.
  --pretty                  Pretty-print the JSON response envelope.
  -h, --help                Display this help.

Result:
  Returns normalized reviews, pagination state, source metadata, references, and warnings.
"""


def print_json(envelope: Dict[str, Any], pretty: bool = False) -> None:
    print(json.dumps(envelope, ensure_ascii=False, indent=2 if pretty else None))


def failure_envelope(command: str, error: BaseException, pretty: bool = False) -> None:
    print_json(
        {
            "ok": False,
            "command": command,
            "error": serialize_error(error),
            "metadata": {"source": "cli"},
            "warnings": [],
        },
        pretty,
    )


def _parse_int(flag: str, value: str) -> int:
    try:
        return int(value)
    except ValueError as exc:
        raise ValidationError(
            f"{flag} must be an integer.",
            code="invalid_parameter",
            parameter=flag.lstrip("-").replace("-", ""),
            actual=value,
            expected="Integer.",
            recovery_hint="Run command-level help and retry with an integer value.",
        ) from exc


def parse_options(command: str, args: List[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    input_data: Dict[str, Any] = {}
    cli = {"pretty": False, "format": "json", "out": None}
    index = 0
    while index < len(args):
        arg = args[index]
        if arg in {"-h", "--help"}:
            cli["help"] = True
            index += 1
            continue
        if arg == "--pretty":
            cli["pretty"] = True
            index += 1
            continue
        if arg == "--include-raw" and command == "fetch-reviews":
            input_data["includeRaw"] = True
            index += 1
            continue
        if arg in {"--until-source-stop", "--all"} and command == "fetch-reviews":
            input_data["untilSourceStop"] = True
            if arg == "--all":
                input_data["all"] = True
            index += 1
            continue
        if arg in {"--all", "--until-source-stop", "--include-raw"}:
            raise ValidationError(
                f"{arg} is not a supported flag for {command}.",
                code="unknown_parameter",
                operation_name=command,
                parameter=arg.lstrip("-"),
                reason="The command does not accept this flag.",
                recovery_hint=f"Run `oyreviews {command} --help` and remove {arg}.",
                recovery_action=command_recovery(command),
            )
        if not arg.startswith("--"):
            raise ValidationError(
                f"Unexpected positional argument: {arg}",
                actual=arg,
                recovery_hint="Run `oyreviews --help` or command-level help and retry with supported flags.",
                recovery_action=RecoveryAction(kind="inspect_tool_help"),
            )
        if index + 1 >= len(args) or args[index + 1].startswith("--"):
            raise ValidationError(
                f"{arg} requires a value.",
                parameter=arg.lstrip("-"),
                recovery_hint="Run command-level help and retry with a value for this flag.",
                recovery_action=command_recovery(command),
            )
        value = args[index + 1]
        index += 2

        if arg == "--goods-number":
            input_data["goodsNumber"] = value
        elif arg == "--product-url":
            input_data["productUrl"] = value
        elif command == "fetch-reviews" and arg == "--count":
            input_data["count"] = _parse_int(arg, value)
        elif command == "fetch-reviews" and arg in {"--page-size", "--size"}:
            if "pageSize" in input_data:
                raise ValidationError(
                    "Provide only one page size flag.",
                    code="invalid_parameter",
                    parameter="pageSize",
                    reason="--page-size and --size are aliases.",
                    recovery_hint="Use --page-size and remove the duplicate alias.",
                    recovery_action=command_recovery(command),
                )
            input_data["pageSize"] = _parse_int(arg, value)
        elif command == "fetch-reviews" and arg == "--sort-type":
            input_data["sortType"] = value
        elif command == "fetch-reviews" and arg == "--review-type":
            input_data["reviewType"] = value
        elif command == "fetch-reviews" and arg == "--delay-ms":
            input_data["delayMs"] = _parse_int(arg, value)
        elif command == "fetch-reviews" and arg == "--coverage":
            input_data["coverage"] = value
        elif command == "fetch-reviews" and arg == "--cookie":
            input_data["authCookie"] = value
        elif command == "fetch-reviews" and arg == "--cookie-file":
            input_data["authCookieFile"] = value
        elif command == "fetch-reviews" and arg == "--from-curl":
            input_data["authFromCurl"] = value
        elif command == "fetch-reviews" and arg == "--format":
            if value not in {"json", "csv"}:
                raise ValidationError(
                    "--format must be json or csv.",
                    code="invalid_parameter",
                    parameter="format",
                    expected="json or csv",
                    actual=value,
                    recovery_hint="Use --format json or --format csv.",
                    recovery_action=command_recovery(command),
                )
            cli["format"] = value
        elif command == "fetch-reviews" and arg == "--out":
            cli["out"] = value
        else:
            raise ValidationError(
                f"{arg} is not a supported flag for {command}.",
                code="unknown_parameter",
                operation_name=command,
                parameter=arg.lstrip("-"),
                reason="The command does not accept this flag.",
                actual=value,
                recovery_hint=f"Run `oyreviews {command} --help` and remove {arg}.",
                recovery_action=command_recovery(command),
            )
    return input_data, cli


def _validate_range(operation: str, input_data: Dict[str, Any], name: str, minimum: int, maximum: int) -> None:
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


def _validate_bool(operation: str, input_data: Dict[str, Any], name: str) -> None:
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


def _validate_string(operation: str, input_data: Dict[str, Any], name: str) -> None:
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


def _read_auth_file(flag: str, value: str) -> str:
    path = Path(value).expanduser()
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ValidationError(
            f"{flag} could not be read.",
            code="invalid_parameter",
            operation_name="fetch-reviews",
            parameter=flag.lstrip("-").replace("-", ""),
            reason="The auth source file must exist and be readable by this process.",
            actual=str(path),
            recovery_hint=f"Provide a readable file path for {flag}, or use --cookie/OLIVEYOUNG_COOKIE instead.",
            recovery_action=command_recovery("fetch-reviews"),
        ) from exc


def _extract_cookie_from_curl(text: str) -> Optional[str]:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines:
        if line.lower().startswith("cookie:"):
            return line.split(":", 1)[1].strip()

    try:
        tokens = shlex.split(text)
    except ValueError:
        tokens = text.replace("\\\n", " ").split()

    index = 0
    while index < len(tokens):
        token = tokens[index]
        next_value = tokens[index + 1] if index + 1 < len(tokens) else None
        if token in {"-H", "--header"} and next_value:
            if next_value.lower().startswith("cookie:"):
                return next_value.split(":", 1)[1].strip()
            index += 2
            continue
        if token.startswith("-H") and len(token) > 2:
            header = token[2:].strip()
            if header.lower().startswith("cookie:"):
                return header.split(":", 1)[1].strip()
        if token in {"-b", "--cookie"} and next_value:
            return next_value.strip()
        if token.startswith("--cookie="):
            return token.split("=", 1)[1].strip()
        index += 1
    return None


def _resolve_auth_cookie(input_data: Dict[str, Any]) -> Optional[str]:
    auth_cookie = input_data.get("authCookie")
    if auth_cookie is None and input_data.get("authCookieFile") is not None:
        auth_cookie = _read_auth_file("--cookie-file", input_data["authCookieFile"])
    if auth_cookie is None and input_data.get("authFromCurl") is not None:
        curl_text = _read_auth_file("--from-curl", input_data["authFromCurl"])
        auth_cookie = _extract_cookie_from_curl(curl_text)
        if auth_cookie is None:
            raise ValidationError(
                "--from-curl did not contain a Cookie header.",
                code="invalid_parameter",
                operation_name="fetch-reviews",
                parameter="fromCurl",
                reason="Only copied cURL requests with a Cookie header can be used for authenticated review fetching.",
                expected="A cURL command containing -H 'Cookie: ...' or --cookie '...'.",
                recovery_hint="Copy an authenticated Olive Young review API request as cURL, or use --cookie/--cookie-file.",
                recovery_action=command_recovery("fetch-reviews"),
            )
    if auth_cookie is None:
        auth_cookie = os.environ.get("OLIVEYOUNG_COOKIE")

    if auth_cookie is not None and not isinstance(auth_cookie, str):
        raise ValidationError(
            "authCookie must be a string.",
            code="invalid_parameter",
            operation_name="fetch-reviews",
            parameter="authCookie",
            reason="Cookie headers must be provided as text.",
            expected="A raw Cookie header string.",
            actual=safe_actual(auth_cookie),
            recovery_hint="Provide authCookie as a string or remove it.",
            recovery_action=command_recovery("fetch-reviews"),
        )
    if isinstance(auth_cookie, str):
        auth_cookie = auth_cookie.strip()
    if auth_cookie is not None and not auth_cookie:
        raise ValidationError(
            "Cookie auth material must not be empty.",
            code="invalid_parameter",
            operation_name="fetch-reviews",
            parameter="cookie",
            reason="An empty Cookie header cannot authenticate a session.",
            expected="A raw Cookie header copied from an authorized logged-in Olive Young session.",
            actual="",
            recovery_hint="Remove the auth option or provide a non-empty Cookie header.",
            recovery_action=command_recovery("fetch-reviews"),
        )
    return auth_cookie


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


def normalize_fetch_reviews_input(input_data: Dict[str, Any]) -> Dict[str, Any]:
    _validate_bool("fetch-reviews", input_data, "all")
    _validate_bool("fetch-reviews", input_data, "untilSourceStop")
    _validate_bool("fetch-reviews", input_data, "includeRaw")
    _validate_string("fetch-reviews", input_data, "sortType")
    _validate_string("fetch-reviews", input_data, "reviewType")
    _validate_string("fetch-reviews", input_data, "coverage")
    _validate_string("fetch-reviews", input_data, "authCookie")
    _validate_string("fetch-reviews", input_data, "authCookieFile")
    _validate_string("fetch-reviews", input_data, "authFromCurl")

    coverage = input_data.get("coverage", "cursor")
    if coverage not in {"cursor", "expanded-public"}:
        raise ValidationError(
            "--coverage must be cursor or expanded-public.",
            code="invalid_parameter",
            operation_name="fetch-reviews",
            parameter="coverage",
            reason="The coverage mode controls whether the CLI uses only the primary cursor or public fan-out.",
            expected="cursor or expanded-public",
            actual=safe_actual(coverage),
            recovery_hint="Use --coverage cursor for normal fetches or --coverage expanded-public for best-effort public expansion.",
            recovery_action=command_recovery("fetch-reviews"),
        )

    until_source_stop = input_data.get("untilSourceStop") is True or input_data.get("all") is True
    if until_source_stop and "count" in input_data:
        raise ValidationError(
            "Provide either --until-source-stop or --count, not both.",
            code="invalid_request",
            operation_name="fetch-reviews",
            parameter="untilSourceStop",
            reason="--until-source-stop has no count limit, while --count sets an explicit maximum.",
            expected="Use --until-source-stop by itself, or remove it and keep --count <n>.",
            recovery_hint="Run `oyreviews fetch-reviews --help` and choose one review limit mode.",
            recovery_action=command_recovery("fetch-reviews"),
        )
    if coverage == "expanded-public" and "count" in input_data:
        raise ValidationError(
            "--coverage expanded-public cannot be combined with --count.",
            code="invalid_request",
            operation_name="fetch-reviews",
            parameter="coverage",
            reason="Expanded public coverage tries to maximize deduplicated public reviews and reports completeness instead of honoring a count cap.",
            expected="Use --coverage expanded-public without --count, or use --coverage cursor with --count <n>.",
            recovery_hint="Remove --count for expanded public coverage.",
            recovery_action=command_recovery("fetch-reviews"),
        )

    _validate_range("fetch-reviews", input_data, "count", 1, 1000)
    _validate_range("fetch-reviews", input_data, "pageSize", 1, 100)
    _validate_range("fetch-reviews", input_data, "delayMs", 0, 10000)
    product = resolve_product_identifier(
        goods_number=input_data.get("goodsNumber"),
        product_url=input_data.get("productUrl"),
    )
    auth_cookie = _resolve_auth_cookie(input_data)

    result = {
        "goodsNumber": product.goods_number,
        "productSource": product.source,
        **({"productUrl": product.product_url} if product.product_url else {}),
        "coverage": coverage,
        "pageSize": input_data.get("pageSize", 50),
        "sortType": input_data.get("sortType", "DATETIME_DESC"),
        "reviewType": input_data.get("reviewType", "ALL"),
        "delayMs": input_data.get("delayMs", 0),
        "includeRaw": input_data.get("includeRaw") is True,
        **({"authCookie": auth_cookie} if auth_cookie else {}),
    }
    if until_source_stop:
        result["untilSourceStop"] = True
    elif coverage != "expanded-public":
        result["count"] = input_data.get("count", 50)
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
            if operation_input.get("untilSourceStop") is True or operation_input["coverage"] == "expanded-public"
            else operation_input["count"]
        ),
        page_size=operation_input["pageSize"],
        sort_type=operation_input["sortType"],
        review_type=operation_input["reviewType"],
        delay_ms=operation_input["delayMs"],
        include_raw=operation_input["includeRaw"],
        coverage=operation_input["coverage"],
    )


def validate_output_options(command: str, cli: Dict[str, Any]) -> None:
    output_format = cli.get("format", "json")
    output_path = cli.get("out")
    if output_format == "csv" and command != "fetch-reviews":
        raise ValidationError(
            "--format csv is only supported by fetch-reviews.",
            code="invalid_request",
            recovery_hint="Use fetch-reviews for CSV export.",
            recovery_action=command_recovery(command),
        )
    if output_format == "csv" and output_path is None:
        raise ValidationError(
            "--format csv requires --out so stdout can remain a JSON envelope.",
            code="invalid_request",
            parameter="out",
            recovery_hint="Add --out reviews.csv and retry.",
            recovery_action=command_recovery(command),
        )


def _redact_input(input_data: Dict[str, Any]) -> Dict[str, Any]:
    if "authCookie" not in input_data:
        return input_data
    redacted = dict(input_data)
    redacted["authCookie"] = "<redacted>"
    return redacted


def success_envelope(command: str, input_data: Dict[str, Any], result: Dict[str, Any], cli: Dict[str, Any]) -> Dict[str, Any]:
    metadata: Dict[str, Any] = {"source": "cli"}
    response_result: Dict[str, Any] = result
    output_path = cli.get("out")
    output_format = cli.get("format", "json")

    if output_path is not None:
        path = Path(output_path)
        if output_format == "csv":
            path.write_text(reviews_to_csv(result.get("reviews", [])), encoding="utf-8")
            response_result = {
                "goodsNumber": result.get("goodsNumber"),
                "reviewCount": len(result.get("reviews", [])),
            }
        else:
            path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        metadata["outputFile"] = str(path)
        metadata["outputFormat"] = output_format

    return {
        "ok": True,
        "command": command,
        "input": _redact_input(input_data),
        "result": response_result,
        "metadata": metadata,
        "references": result.get("references", []),
        "warnings": result.get("warnings", []),
    }


def run(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print(ROOT_HELP)
        return 0

    command = args[0]
    if command not in COMMANDS:
        failure_envelope(
            command,
            ValidationError(
                f"{command} is not a known command.",
                code="invalid_request",
                actual=command,
                expected="normalize-product or fetch-reviews",
                recovery_hint="Run `oyreviews --help` to inspect available commands.",
                recovery_action=RecoveryAction(kind="inspect_tool_help"),
            ),
        )
        return 2

    pretty = "--pretty" in args[1:]
    try:
        input_data, cli = parse_options(command, args[1:])
        pretty = bool(cli.get("pretty"))
        if cli.get("help"):
            print(NORMALIZE_HELP if command == "normalize-product" else FETCH_HELP)
            return 0
        validate_output_options(command, cli)

        if command == "normalize-product":
            operation_input = normalize_product_input(input_data)
            result = normalize_product_operation(operation_input)
        else:
            operation_input = normalize_fetch_reviews_input(input_data)
            result = fetch_reviews_operation(operation_input)

        print_json(success_envelope(command, operation_input, result, cli), pretty)
        return 0
    except (ProductIdentifierError, ValidationError) as error:
        failure_envelope(command, error, pretty)
        return 2
    except Exception as error:
        failure_envelope(command, error, pretty)
        return 1


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
