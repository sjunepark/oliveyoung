from __future__ import annotations

import json
import sys
from typing import Any, Dict, Iterable, List, Optional, TextIO

from . import __version__, operations
from .auth import AUTH_AGENT_AUTH_LIMITATION_GUIDANCE
from .contracts import (
    COUNT_MAX,
    COUNT_MIN,
    COVERAGE_CURSOR,
    COVERAGE_EXPANDED_PUBLIC,
    DEFAULT_DELAY_MS,
    DEFAULT_FETCH_COUNT,
    DEFAULT_PAGE_SIZE,
    DEFAULT_REVIEW_TYPE,
    DEFAULT_SORT_TYPE,
    DELAY_MS_MAX,
    DELAY_MS_MIN,
    FETCH_ALLOWED_ARGUMENTS,
    FETCH_REVIEWS_COMMAND,
    NORMALIZE_ALLOWED_ARGUMENTS,
    NORMALIZE_PRODUCT_COMMAND,
    PAGE_SIZE_MAX,
    PAGE_SIZE_MIN,
)
from .errors import ProductIdentifierError, RecoveryAction, ValidationError

SERVER_NAME = "oliveyoung-reviews"
PROTOCOL_VERSION = "2024-11-05"

NORMALIZE_TOOL = "oliveyoung_normalize_product"
FETCH_TOOL = "oliveyoung_fetch_reviews"

TOOL_TO_COMMAND = {
    NORMALIZE_TOOL: NORMALIZE_PRODUCT_COMMAND,
    FETCH_TOOL: FETCH_REVIEWS_COMMAND,
}


def _json_schema_string(description: str) -> Dict[str, str]:
    return {"type": "string", "description": description}


def _json_schema_integer(description: str, minimum: int, maximum: int, default: Optional[int] = None) -> Dict[str, Any]:
    schema: Dict[str, Any] = {"type": "integer", "minimum": minimum, "maximum": maximum, "description": description}
    if default is not None:
        schema["default"] = default
    return schema


def tool_definitions() -> List[Dict[str, Any]]:
    return [
        {
            "name": NORMALIZE_TOOL,
            "description": (
                "Validate an Olive Young goodsNumber or extract it from a strict Olive Young product URL. "
                "This does not make network requests. Provide exactly one of goodsNumber or productUrl."
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "goodsNumber": _json_schema_string("Olive Young goodsNo value, e.g. A000000239676."),
                    "productUrl": _json_schema_string(
                        "Olive Young product detail URL on www.oliveyoung.co.kr or m.oliveyoung.co.kr containing goodsNo=."
                    ),
                },
                "additionalProperties": False,
            },
            "annotations": {
                "title": "Normalize Olive Young product identifier",
                "readOnlyHint": True,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        },
        {
            "name": FETCH_TOOL,
            "description": (
                "Fetch cursor-paginated Olive Young product reviews with curl-cffi Chrome impersonation. "
                "Provide exactly one of goodsNumber or productUrl. Returns normalized review rows, pagination state, "
                "source references, coverage metadata, and warnings. Use count for a bounded recent primary-cursor fetch, "
                "which is the recommended stable public path with the default newest-first DATETIME_DESC sort. "
                "Use untilSourceStop to follow the current session until Olive Young stops it, or coverage=expanded-public "
                "for best-effort public fan-out with explicit completeness reporting. Full all-review export is not "
                "guaranteed without auth; use user-supplied authorized session material when exact authenticated coverage is required. "
                f"{AUTH_AGENT_AUTH_LIMITATION_GUIDANCE}"
            ),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "goodsNumber": _json_schema_string("Olive Young goodsNo value, e.g. A000000239676."),
                    "productUrl": _json_schema_string(
                        "Olive Young product detail URL on www.oliveyoung.co.kr or m.oliveyoung.co.kr containing goodsNo=."
                    ),
                    "count": _json_schema_integer(
                        "Maximum deduplicated recent reviews to return with coverage=cursor. With the default DATETIME_DESC sort this returns newest-first rows. Cannot be combined with untilSourceStop or coverage=expanded-public.",
                        COUNT_MIN,
                        COUNT_MAX,
                        DEFAULT_FETCH_COUNT,
                    ),
                    "untilSourceStop": {
                        "type": "boolean",
                        "default": False,
                        "description": "Follow the primary cursor until Olive Young stops the current session. This is not guaranteed to match the displayed total without auth.",
                    },
                    "all": {
                        "type": "boolean",
                        "default": False,
                        "description": "Deprecated alias for untilSourceStop. Prefer untilSourceStop so agents do not confuse this with guaranteed all-review export.",
                    },
                    "coverage": {
                        "type": "string",
                        "enum": [COVERAGE_CURSOR, COVERAGE_EXPANDED_PUBLIC],
                        "default": COVERAGE_CURSOR,
                        "description": "cursor uses the primary cursor API. expanded-public fans out across public filters and reports completeness; it is best-effort, not authenticated exact coverage.",
                    },
                    "pageSize": _json_schema_integer(
                        "Cursor page size. 50 is empirically verified for public recent-N cursor fetches; larger values should be revalidated.",
                        PAGE_SIZE_MIN,
                        PAGE_SIZE_MAX,
                        DEFAULT_PAGE_SIZE,
                    ),
                    "sortType": {
                        "type": "string",
                        "default": DEFAULT_SORT_TYPE,
                        "description": "Olive Young sort type. DATETIME_DESC is the default primary-cursor setting; expanded-public also uses observed source sort variants.",
                    },
                    "reviewType": {
                        "type": "string",
                        "default": DEFAULT_REVIEW_TYPE,
                        "description": "Olive Young review filter. ALL is the default primary-cursor setting; expanded-public also uses observed source review-type variants.",
                    },
                    "delayMs": _json_schema_integer(
                        "Optional delay between cursor pages. Use this if the source rejects short sequential requests.",
                        DELAY_MS_MIN,
                        DELAY_MS_MAX,
                        DEFAULT_DELAY_MS,
                    ),
                    "includeRaw": {
                        "type": "boolean",
                        "default": False,
                        "description": "Include raw Olive Young source review objects alongside normalized rows.",
                    },
                    "authCookie": _json_schema_string(
                        "Raw Cookie header from an authorized logged-in Olive Young session. "
                        f"{AUTH_AGENT_AUTH_LIMITATION_GUIDANCE} Redacted from tool output."
                    ),
                    "authCookieFile": _json_schema_string(
                        "Path to a user-supplied file containing a raw Cookie header. Preferred when a human or CI secret store manages the secret; redacted from tool output when resolved."
                    ),
                    "authFromCurl": _json_schema_string(
                        "Path to a user-supplied authenticated cURL request copied from browser DevTools/Network; the tool extracts its Cookie header and redacts it from output."
                    ),
                },
                "additionalProperties": False,
            },
            "annotations": {
                "title": "Fetch Olive Young product reviews",
                "readOnlyHint": True,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        },
    ]


def _safe_json_text(value: Dict[str, Any]) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _tool_result(envelope: Dict[str, Any], *, is_error: bool = False) -> Dict[str, Any]:
    result: Dict[str, Any] = {
        "content": [{"type": "text", "text": _safe_json_text(envelope)}],
        "structuredContent": envelope,
    }
    if is_error:
        result["isError"] = True
    return result


def _ensure_arguments(tool_name: str, arguments: Any, allowed_arguments: Iterable[str]) -> Dict[str, Any]:
    if arguments is None:
        return {}
    if not isinstance(arguments, dict):
        raise ValidationError(
            "Tool arguments must be a JSON object.",
            code="invalid_request",
            operation_name=tool_name,
            actual=arguments,
            expected="JSON object",
            example_input={"goodsNumber": "A000000239676"},
            recovery_hint="Retry the tool call with arguments as an object containing exactly one product identifier.",
            recovery_action=RecoveryAction(kind="inspect_tool_help", operationName=tool_name),
        )

    allowed = set(allowed_arguments)
    for key in arguments:
        if key not in allowed:
            raise ValidationError(
                f"{key} is not a supported argument for {tool_name}.",
                code="unknown_parameter",
                operation_name=tool_name,
                parameter=key,
                reason="The MCP tool does not accept this argument.",
                actual=arguments[key],
                expected=", ".join(sorted(allowed)),
                recovery_hint=f"Inspect the {tool_name} input schema and remove {key}.",
                recovery_action=RecoveryAction(kind="inspect_tool_help", operationName=tool_name),
            )
    return dict(arguments)


def call_tool(name: str, arguments: Any) -> Dict[str, Any]:
    if name not in TOOL_TO_COMMAND:
        raise ValidationError(
            f"{name} is not a known MCP tool.",
            code="invalid_request",
            operation_name=name,
            actual=name,
            expected=f"{NORMALIZE_TOOL} or {FETCH_TOOL}",
            recovery_hint="Run tools/list and retry with one of the advertised tool names.",
            recovery_action=RecoveryAction(kind="inspect_tool_help"),
        )

    command = TOOL_TO_COMMAND[name]
    try:
        if name == NORMALIZE_TOOL:
            input_data = _ensure_arguments(name, arguments, NORMALIZE_ALLOWED_ARGUMENTS)
            operation_input = operations.normalize_product_input(input_data)
            result = operations.normalize_product_operation(operation_input)
            envelope = operations.success_envelope(command, operation_input, result, source="mcp")
            return _tool_result(envelope)

        input_data = _ensure_arguments(name, arguments, FETCH_ALLOWED_ARGUMENTS)
        operation_input = operations.normalize_fetch_reviews_input(input_data)
        result = operations.fetch_reviews_operation(operation_input)
        envelope = operations.success_envelope(command, operation_input, result, source="mcp")
        return _tool_result(envelope)
    except (ProductIdentifierError, ValidationError) as error:
        return _tool_result(operations.failure_envelope(command, error, source="mcp"), is_error=True)
    except Exception as error:
        return _tool_result(operations.failure_envelope(command, error, source="mcp"), is_error=True)


def _jsonrpc_result(message_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def _jsonrpc_error(message_id: Any, code: int, message: str, data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    error: Dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    return {"jsonrpc": "2.0", "id": message_id, "error": error}


def handle_request(message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    message_id = message.get("id")
    method = message.get("method")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}

    if message_id is None:
        return None

    if method == "initialize":
        return _jsonrpc_result(
            message_id,
            {
                "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
            },
        )
    if method == "ping":
        return _jsonrpc_result(message_id, {})
    if method == "tools/list":
        return _jsonrpc_result(message_id, {"tools": tool_definitions()})
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str):
            return _jsonrpc_error(message_id, -32602, "tools/call requires a string tool name.")
        try:
            return _jsonrpc_result(message_id, call_tool(name, arguments))
        except ValidationError as error:
            envelope = operations.failure_envelope(name, error, source="mcp")
            return _jsonrpc_error(message_id, -32602, str(error), envelope)

    return _jsonrpc_error(message_id, -32601, f"Unsupported MCP method: {method}")


def run_stdio(stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout, stderr: TextIO = sys.stderr) -> int:
    for line in stdin:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
            if not isinstance(message, dict):
                raise ValueError("MCP messages must be JSON objects.")
            response = handle_request(message)
        except Exception as error:
            response = _jsonrpc_error(None, -32700, "Invalid MCP JSON-RPC message.", {"message": str(error)})
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n")
            stdout.flush()
    return 0


def main() -> None:
    raise SystemExit(run_stdio())


if __name__ == "__main__":
    main()
