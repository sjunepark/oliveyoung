import json

from oliveyoung_reviews import mcp_server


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
    assert by_name["oliveyoung_fetch_reviews"]["inputSchema"]["properties"]["count"]["maximum"] == 1000
    assert "authCookie" in by_name["oliveyoung_fetch_reviews"]["inputSchema"]["properties"]
    assert by_name["oliveyoung_fetch_reviews"]["annotations"] == {
        "title": "Fetch Olive Young product reviews",
        "readOnlyHint": True,
        "idempotentHint": False,
        "openWorldHint": True,
    }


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

    monkeypatch.setattr(mcp_server, "fetch_reviews_operation", fake_fetch_reviews)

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
        "pageSize": 50,
        "sortType": "DATETIME_DESC",
        "reviewType": "ALL",
        "delayMs": 0,
        "includeRaw": False,
    }
    assert envelope["metadata"] == {"source": "mcp"}


def test_mcp_stdio_writes_one_json_response_per_request():
    from io import StringIO

    stdin = StringIO(json.dumps({"jsonrpc": "2.0", "id": 6, "method": "tools/list"}) + "\n")
    stdout = StringIO()

    exit_code = mcp_server.run_stdio(stdin=stdin, stdout=stdout, stderr=StringIO())

    assert exit_code == 0
    parsed = json.loads(stdout.getvalue())
    assert parsed["id"] == 6
    assert parsed["result"]["tools"][0]["name"] == "oliveyoung_normalize_product"
