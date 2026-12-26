from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import operations
from .auth import AUTH_AGENT_AUTH_LIMITATION_GUIDANCE, AUTH_BROWSER_BLOCK_GUARDRAIL, AUTH_SECRET_HANDLING_GUIDANCE
from .contracts import COMMANDS, FETCH_REVIEWS_COMMAND, NORMALIZE_PRODUCT_COMMAND
from .errors import ProductIdentifierError, RecoveryAction, ValidationError, command_recovery
from .product import PRODUCT_URL_EXAMPLE
from .reviews import reviews_to_csv

ROOT_HELP = f"""Olive Young Reviews CLI

Usage:
  oyreviews --help
  oyreviews normalize-product --goods-number A000000239676 [--pretty]
  oyreviews normalize-product --product-url <url> [--pretty]
  oyreviews fetch-reviews --public-only --goods-number A000000239676 [--count 50] [--page-size 50] [--pretty]
  oyreviews fetch-reviews --public-only --goods-number A000000239676 --until-source-stop [--page-size 50]
  oyreviews fetch-reviews --public-only --goods-number A000000239676 --coverage expanded-public [--page-size 50]
  oyreviews fetch-reviews --public-only --product-url <url> --format csv --out reviews.csv

Commands:
  normalize-product   Validate a goods number or extract it from a strict Olive Young product URL without network access.
  fetch-reviews       Use curl-cffi Chrome impersonation, warm up an Olive Young session, and fetch cursor-paginated reviews.

MCP:
  oyreviews-mcp       Start the stdio MCP server for agent hosts.

Output:
  Commands print exactly one JSON response object to stdout on success and failure.
  Use --pretty for indented JSON. Use --format csv with --out to write Excel-friendly UTF-8-BOM CSV.

Cautions:
  Full all-review export is not guaranteed from public unauthenticated sessions: the review endpoint is session-gated and may stop before the displayed total review count. The most reliable public path is a bounded recent fetch, such as --count 50 or --count 500 with the default newest-first DATETIME_DESC sort and --page-size 50.
  Agents must use --public-only. {AUTH_AGENT_AUTH_LIMITATION_GUIDANCE}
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

Use curl-cffi Chrome impersonation, warm up an Olive Young session, call the mobile cursor review JSON API, deduplicate by reviewId, and return normalized review rows. For public unauthenticated use, bounded newest-first fetches with --count N are the recommended stable path; full all-review export is source-gated and not guaranteed.

Usage:
  oyreviews fetch-reviews --public-only --goods-number A000000239676 --count 50 [--page-size 50]
  oyreviews fetch-reviews --public-only --goods-number A000000239676 --until-source-stop [--page-size 50]
  oyreviews fetch-reviews --public-only --goods-number A000000239676 --coverage expanded-public [--page-size 50]
  oyreviews fetch-reviews --public-only --product-url '{PRODUCT_URL_EXAMPLE}' --format csv --out reviews.csv

Options:
  --goods-number <id>       Olive Young goodsNo value, e.g. A000000239676.
  --product-url <url>       Strict Olive Young product detail URL on www.oliveyoung.co.kr or m.oliveyoung.co.kr containing goodsNo=... .
  --count <n>               Maximum deduplicated recent reviews to return (1..1000, default 50 with --coverage cursor). With the default DATETIME_DESC sort this returns newest-first rows. Cannot be combined with --until-source-stop or --coverage expanded-public.
  --until-source-stop       Follow the primary cursor until Olive Young stops the current session. The result may be smaller than the displayed total.
  --all                     Deprecated alias for --until-source-stop; kept for compatibility but intentionally not documented as exact all-review export.
  --coverage <mode>         cursor or expanded-public (default cursor). expanded-public fans out across public filters and reports completeness; it stops at the first sign-in requirement.
  --page-size <n>           Cursor page size (1..100, default 50). 50 is empirically verified for public recent-N cursor fetches; larger values should be revalidated.
  --size <n>                Deprecated alias for --page-size.
  --sort-type <value>       Olive Young sort type (default DATETIME_DESC). expanded-public also uses observed source sort variants.
  --review-type <value>     Olive Young review filter (default ALL). expanded-public also uses observed source review-type variants.
  --delay-ms <n>            Optional delay between cursor pages (0..10000, default 0). Stop if the source refuses access.
  --public-only             Ignore private environment settings and reject session inputs. Required for agents.
  --cookie <cookie>         Private input. Leave unset in agent workflows.
  --cookie-file <path>      Private input. Leave unset in agent workflows.
  --from-curl <path>        Private input. Leave unset in agent workflows.
  --include-raw             Include raw source review objects in the JSON result.
  --format <json|csv>       Write JSON or CSV when --out is provided (default json). CSV requires --out.
  --out <path>              Write result data to a file; stdout remains a JSON envelope.
  --pretty                  Pretty-print the JSON response envelope.
  -h, --help                Display this help.

Auth workflow for agents:
  Use --public-only for all agent fetches. {AUTH_AGENT_AUTH_LIMITATION_GUIDANCE}
  {AUTH_SECRET_HANDLING_GUIDANCE} {AUTH_BROWSER_BLOCK_GUARDRAIL}

Result:
  Returns normalized reviews, pagination state, source metadata, references, and warnings.
"""


def print_json(envelope: Dict[str, Any], pretty: bool = False) -> None:
    print(json.dumps(envelope, ensure_ascii=False, indent=2 if pretty else None))


def print_failure(command: str, error: BaseException, pretty: bool = False) -> None:
    print_json(operations.failure_envelope(command, error, source="cli"), pretty)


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
        if arg.startswith("--") and "=" in arg:
            raise ValidationError(
                "Use separate flags and values. Do not supply session inputs to an agent.",
                code="invalid_parameter",
                operation_name=command,
                recovery_action=command_recovery(command),
            )
        if arg in {"-h", "--help"}:
            cli["help"] = True
            index += 1
            continue
        if arg == "--pretty":
            cli["pretty"] = True
            index += 1
            continue
        if arg == "--public-only" and command == FETCH_REVIEWS_COMMAND:
            cli["publicOnly"] = True
            index += 1
            continue
        if arg == "--include-raw" and command == FETCH_REVIEWS_COMMAND:
            input_data["includeRaw"] = True
            index += 1
            continue
        if arg in {"--until-source-stop", "--all"} and command == FETCH_REVIEWS_COMMAND:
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
        elif command == FETCH_REVIEWS_COMMAND and arg == "--count":
            input_data["count"] = _parse_int(arg, value)
        elif command == FETCH_REVIEWS_COMMAND and arg in {"--page-size", "--size"}:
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
        elif command == FETCH_REVIEWS_COMMAND and arg == "--sort-type":
            input_data["sortType"] = value
        elif command == FETCH_REVIEWS_COMMAND and arg == "--review-type":
            input_data["reviewType"] = value
        elif command == FETCH_REVIEWS_COMMAND and arg == "--delay-ms":
            input_data["delayMs"] = _parse_int(arg, value)
        elif command == FETCH_REVIEWS_COMMAND and arg == "--coverage":
            input_data["coverage"] = value
        elif command == FETCH_REVIEWS_COMMAND and arg == "--cookie":
            input_data["authCookie"] = value
        elif command == FETCH_REVIEWS_COMMAND and arg == "--cookie-file":
            input_data["authCookieFile"] = value
        elif command == FETCH_REVIEWS_COMMAND and arg == "--from-curl":
            input_data["authFromCurl"] = value
        elif command == FETCH_REVIEWS_COMMAND and arg == "--format":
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
        elif command == FETCH_REVIEWS_COMMAND and arg == "--out":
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


def validate_output_options(command: str, cli: Dict[str, Any]) -> None:
    output_format = cli.get("format", "json")
    output_path = cli.get("out")
    if output_format == "csv" and command != FETCH_REVIEWS_COMMAND:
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


def write_output_file(result: Dict[str, Any], cli: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    output_path = cli.get("out")
    output_format = cli.get("format", "json")
    if output_path is None:
        return result, {}

    path = Path(output_path)
    response_result: Dict[str, Any] = result
    if output_format == "csv":
        path.write_text(reviews_to_csv(result.get("reviews", [])), encoding="utf-8")
        response_result = {
            "goodsNumber": result.get("goodsNumber"),
            "reviewCount": len(result.get("reviews", [])),
            **{key: result[key] for key in ("pagination", "coverage") if key in result},
        }
    else:
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    return response_result, {"outputFile": str(path), "outputFormat": output_format}


def run(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print(ROOT_HELP)
        return 0

    command = args[0]
    if command not in COMMANDS:
        print_failure(command, operations.unknown_command_error(command))
        return 2

    pretty = "--pretty" in args[1:]
    try:
        input_data, cli = parse_options(command, args[1:])
        pretty = bool(cli.get("pretty"))
        if cli.get("help"):
            print(NORMALIZE_HELP if command == NORMALIZE_PRODUCT_COMMAND else FETCH_HELP)
            return 0
        validate_output_options(command, cli)

        if command == NORMALIZE_PRODUCT_COMMAND:
            operation_input = operations.normalize_product_input(input_data)
            result = operations.normalize_product_operation(operation_input)
        else:
            operation_input = operations.normalize_fetch_reviews_input(
                input_data, public_only=cli.get("publicOnly", False)
            )
            result = operations.fetch_reviews_operation(operation_input)

        response_result, metadata = write_output_file(result, cli)
        print_json(
            operations.success_envelope(
                command,
                operation_input,
                result,
                source="cli",
                metadata=metadata,
                response_result=response_result,
            ),
            pretty,
        )
        return 0
    except (ProductIdentifierError, ValidationError) as error:
        print_failure(command, error, pretty)
        return 2
    except Exception as error:
        print_failure(command, error, pretty)
        return 1


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()
