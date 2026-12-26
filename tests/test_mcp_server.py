import json

from oliveyoung_reviews import mcp_server
from oliveyoung_reviews import operations as operations_module


def call_result(response):
    assert response["jsonrpc"] == "2.0"
    return response["result"]


def test_mcp_initialize_advertises_tool_capability():
    response = mcp_server.handle_request(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}
    )

    result = call_result(response)
    assert result["capabilities"] == {"tools": {}}
    assert result["serverInfo"]["name"] == "oliveyoung-reviews"


def test_mcp_lists_read_only_tools_with_strict_input_schemas():
    response = mcp_server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})

    tools = call_result(response)["tools"]
    by_name = {tool["name"]: tool for tool in tools}
    assert set(by_name) == {"oliveyoung_normalize_product", "oliveyoung_fetch_reviews"}
    assert by_name["oliveyoung_normalize_product"]["inputSchema"]["additionalProperties"] is False
    fetch_properties = by_name["oliveyoung_fetch_reviews"]["inputSchema"]["properties"]
    assert fetch_properties["count"]["maximum"] == 1000
    assert "recent reviews" in fetch_properties["count"]["description"]
    assert "newest-first" in fetch_properties["count"]["description"]
    assert "recommended stable public path" in by_name["oliveyoung_fetch_reviews"]["description"]
    assert "Full all-review export is not" in by_name["oliveyoung_fetch_reviews"]["description"]
    assert fetch_properties["untilSourceStop"]["type"] == "boolean"
    assert fetch_properties["all"]["type"] == "boolean"
    assert fetch_properties["coverage"]["enum"] == ["cursor", "expanded-public"]
    for field in ("authCookie", "authCookieFile", "authFromCurl"):
        assert field not in fetch_properties
    assert "Leave sign-in to the user" in by_name["oliveyoung_fetch_reviews"]["description"]
    assert by_name["oliveyoung_fetch_reviews"]["annotations"] == {
        "title": "Fetch Olive Young product reviews",
        "readOnlyHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    }



def test_mcp_server_does_not_import_cli_adapter():
    from pathlib import Path

    source = Path(mcp_server.__file__).read_text(encoding="utf-8")

    assert "from .cli import" not in source
    assert "import oliveyoung_reviews.cli" not in source

def test_mcp_normalizes_product_as_structured_tool_result():
    response = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "oliveyoung_normalize_product",
                "arguments": {"goodsNumber": "A000000239676"},
            },
        }
    )

    result = call_result(response)
    envelope = result["structuredContent"]
    assert envelope["ok"] is True
    assert envelope["command"] == "normalize-product"
    assert envelope["metadata"] == {"source": "mcp"}
    assert envelope["result"]["goodsNumber"] == "A000000239676"
    assert json.loads(result["content"][0]["text"]) == envelope


def test_mcp_rejects_unknown_argument_as_tool_error_envelope():
    response = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {
                "name": "oliveyoung_normalize_product",
                "arguments": {"goodsNumber": "A000000239676", "unexpected": True},
            },
        }
    )

    result = call_result(response)
    envelope = result["structuredContent"]
    assert result["isError"] is True
    assert envelope["ok"] is False
    assert envelope["error"]["code"] == "unknown_parameter"
    assert envelope["error"]["parameter"] == "unexpected"
    assert envelope["error"]["recoveryAction"] == {
        "kind": "inspect_tool_help",
        "operationName": "oliveyoung_normalize_product",
    }


def test_mcp_fetch_reviews_uses_core_operation_without_file_output(monkeypatch):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    def fake_fetch_reviews(operation_input):
        return {
            "goodsNumber": operation_input["goodsNumber"],
            "reviews": [],
            "pagination": {"requestedCount": operation_input["count"], "returnedCount": 0},
            "metadata": {"pageSize": operation_input["pageSize"]},
            "references": [],
            "warnings": [],
        }

    monkeypatch.setattr(operations_module, "fetch_reviews_operation", fake_fetch_reviews)

    response = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {
                "name": "oliveyoung_fetch_reviews",
                "arguments": {"goodsNumber": "A000000239676", "count": 1},
            },
        }
    )

    envelope = call_result(response)["structuredContent"]
    assert envelope["ok"] is True
    assert envelope["command"] == "fetch-reviews"
    assert envelope["input"] == {
        "goodsNumber": "A000000239676",
        "productSource": "goodsNumber",
        "count": 1,
        "coverage": "cursor",
        "pageSize": 50,
        "sortType": "DATETIME_DESC",
        "reviewType": "ALL",
        "delayMs": 0,
        "includeRaw": False,
    }
    assert envelope["metadata"] == {"source": "mcp"}


def test_mcp_fetch_reviews_accepts_until_source_stop_limit_mode(monkeypatch):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    def fake_fetch_reviews(operation_input):
        assert operation_input["untilSourceStop"] is True
        assert "count" not in operation_input
        return {
            "goodsNumber": operation_input["goodsNumber"],
            "reviews": [],
            "pagination": {"requestedCount": None, "returnedCount": 0},
            "metadata": {"pageSize": operation_input["pageSize"]},
            "references": [],
            "warnings": [],
        }

    monkeypatch.setattr(operations_module, "fetch_reviews_operation", fake_fetch_reviews)

    response = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {
                "name": "oliveyoung_fetch_reviews",
                "arguments": {"goodsNumber": "A000000239676", "untilSourceStop": True},
            },
        }
    )

    envelope = call_result(response)["structuredContent"]
    assert envelope["ok"] is True
    assert envelope["input"] == {
        "goodsNumber": "A000000239676",
        "productSource": "goodsNumber",
        "coverage": "cursor",
        "untilSourceStop": True,
        "pageSize": 50,
        "sortType": "DATETIME_DESC",
        "reviewType": "ALL",
        "delayMs": 0,
        "includeRaw": False,
    }
    assert envelope["result"]["pagination"]["requestedCount"] is None


def test_mcp_fetch_reviews_accepts_expanded_public_without_source_stop_input(monkeypatch):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    def fake_fetch_reviews(operation_input):
        assert operation_input["coverage"] == "expanded-public"
        assert "untilSourceStop" not in operation_input
        assert "count" not in operation_input
        return {
            "goodsNumber": operation_input["goodsNumber"],
            "reviews": [],
            "pagination": {"requestedCount": None, "returnedCount": 0},
            "coverage": {"mode": "expanded-public"},
            "metadata": {"pageSize": operation_input["pageSize"]},
            "references": [],
            "warnings": [],
        }

    monkeypatch.setattr(operations_module, "fetch_reviews_operation", fake_fetch_reviews)

    response = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "oliveyoung_fetch_reviews",
                "arguments": {"goodsNumber": "A000000239676", "coverage": "expanded-public"},
            },
        }
    )

    envelope = call_result(response)["structuredContent"]
    assert envelope["ok"] is True
    assert envelope["input"]["coverage"] == "expanded-public"
    assert "untilSourceStop" not in envelope["input"]
    assert "count" not in envelope["input"]


def test_mcp_rejects_source_stop_and_count_together_before_fetch(monkeypatch):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    def fake_fetch_reviews(operation_input):  # pragma: no cover - validation fails first
        raise AssertionError("fetch should not be called")

    monkeypatch.setattr(operations_module, "fetch_reviews_operation", fake_fetch_reviews)

    response = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 7,
            "method": "tools/call",
            "params": {
                "name": "oliveyoung_fetch_reviews",
                "arguments": {"goodsNumber": "A000000239676", "untilSourceStop": True, "count": 1},
            },
        }
    )

    result = call_result(response)
    envelope = result["structuredContent"]
    assert result["isError"] is True
    assert envelope["error"]["code"] == "invalid_request"
    assert envelope["error"]["parameter"] == "untilSourceStop"


def test_mcp_rejects_non_boolean_all_before_fetch(monkeypatch):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    def fake_fetch_reviews(operation_input):  # pragma: no cover - validation fails first
        raise AssertionError("fetch should not be called")

    monkeypatch.setattr(operations_module, "fetch_reviews_operation", fake_fetch_reviews)

    response = mcp_server.handle_request(
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {
                "name": "oliveyoung_fetch_reviews",
                "arguments": {"goodsNumber": "A000000239676", "all": "true"},
            },
        }
    )

    result = call_result(response)
    envelope = result["structuredContent"]
    assert result["isError"] is True
    assert envelope["error"]["code"] == "invalid_parameter"
    assert envelope["error"]["parameter"] == "all"
    assert envelope["error"]["actual"] == "true"


def test_mcp_rejects_unknown_fetch_argument_with_redacted_cookie_like_actual(monkeypatch):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    def fake_fetch_reviews(operation_input):  # pragma: no cover - validation fails first
        raise AssertionError("fetch should not be called")

    monkeypatch.setattr(operations_module, "fetch_reviews_operation", fake_fetch_reviews)

    cases = [
        ({"authCooke": "OYSESSIONID=mcp-leak"}, "mcp-leak"),
        ({"authCooke": "SID=parameter-leak"}, "parameter-leak"),
    ]
    for extra_arguments, leaked_text in cases:
        response = mcp_server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {
                    "name": "oliveyoung_fetch_reviews",
                    "arguments": {"goodsNumber": "A000000239676", **extra_arguments},
                },
            }
        )

        result = call_result(response)
        envelope = result["structuredContent"]
        assert result["isError"] is True
        assert envelope["error"]["code"] == "unknown_parameter"
        assert envelope["error"]["actual"] == "<redacted>"
        assert leaked_text not in result["content"][0]["text"]


def test_mcp_rejects_invalid_fetch_option_primitive_types_before_fetch(monkeypatch):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    def fake_fetch_reviews(operation_input):  # pragma: no cover - validation fails first
        raise AssertionError("fetch should not be called")

    monkeypatch.setattr(operations_module, "fetch_reviews_operation", fake_fetch_reviews)

    cases = [
        ({"count": True}, "count", True),
        ({"count": None}, "count", None),
        ({"pageSize": True}, "pageSize", True),
        ({"pageSize": None}, "pageSize", None),
        ({"delayMs": False}, "delayMs", False),
        ({"delayMs": None}, "delayMs", None),
        ({"all": None}, "all", None),
        ({"includeRaw": "true"}, "includeRaw", "true"),
        ({"includeRaw": None}, "includeRaw", None),
        ({"sortType": 123}, "sortType", 123),
        ({"sortType": None}, "sortType", None),
        ({"reviewType": False}, "reviewType", False),
        ({"reviewType": None}, "reviewType", None),
    ]
    for extra_arguments, parameter, actual in cases:
        response = mcp_server.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 9,
                "method": "tools/call",
                "params": {
                    "name": "oliveyoung_fetch_reviews",
                    "arguments": {"goodsNumber": "A000000239676", **extra_arguments},
                },
            }
        )

        result = call_result(response)
        envelope = result["structuredContent"]
        assert result["isError"] is True
        assert envelope["error"]["code"] == "invalid_parameter"
        assert envelope["error"]["parameter"] == parameter
        if actual is None:
            assert "actual" not in envelope["error"]
        else:
            assert envelope["error"]["actual"] == actual


def test_mcp_stdio_writes_one_json_response_per_request():
    from io import StringIO

    stdin = StringIO(json.dumps({"jsonrpc": "2.0", "id": 6, "method": "tools/list"}) + "\n")
    stdout = StringIO()

    exit_code = mcp_server.run_stdio(stdin=stdin, stdout=stdout, stderr=StringIO())

    assert exit_code == 0
    parsed = json.loads(stdout.getvalue())
    assert parsed["id"] == 6
    assert parsed["result"]["tools"][0]["name"] == "oliveyoung_normalize_product"


def test_mcp_is_always_public_and_never_loads_private_inputs(monkeypatch):
    def no_private_inputs(*args):
        raise AssertionError("MCP must not resolve session inputs")

    monkeypatch.setenv("OLIVEYOUNG_COOKIE", "synthetic-private-value")
    monkeypatch.setattr(operations_module, "resolve_auth_cookie", no_private_inputs)
    monkeypatch.setattr(operations_module, "fetch_reviews_operation", lambda data: {"reviews": []})
    args = {"goodsNumber": "A000000239676"}
    envelope = mcp_server.call_tool(mcp_server.FETCH_TOOL, args)["structuredContent"]
    assert envelope["ok"] and "authCookie" not in envelope["input"]
    for field in ("authCookie", "authCookieFile", "authFromCurl"):
        result = mcp_server.call_tool(mcp_server.FETCH_TOOL, {**args, field: "synthetic-private-value"})
        assert result["isError"]
        assert result["structuredContent"]["error"]["code"] == "unknown_parameter"
        assert "synthetic-private-value" not in json.dumps(result)


def test_product_urls_do_not_echo_private_query_parameters():
    for url in [
        "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676&extra=private-value",
        "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?extra=private-value",
    ]:
        result = mcp_server.call_tool(mcp_server.NORMALIZE_TOOL, {"productUrl": url})
        assert "private-value" not in json.dumps(result)
