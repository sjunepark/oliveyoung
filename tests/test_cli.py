import json
import subprocess
import sys

from oliveyoung_reviews import cli as cli_module
from oliveyoung_reviews import operations as operations_module


def run_cli(args):
    return subprocess.run(
        [sys.executable, "-m", "oliveyoung_reviews.cli", *args],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )


def test_prints_root_help():
    result = run_cli(["--help"])

    assert result.returncode == 0
    assert "Olive Young Reviews CLI" in result.stdout
    assert "Never request, extract or share cookies" in result.stdout
    assert result.stderr == ""


def test_normalizes_product_id_as_one_json_success_object():
    result = run_cli(["normalize-product", "--goods-number", "A000000239676"])

    assert result.returncode == 0
    assert result.stderr == ""
    parsed = json.loads(result.stdout)
    assert parsed["ok"] is True
    assert parsed["command"] == "normalize-product"
    assert parsed["input"] == {"goodsNumber": "A000000239676", "source": "goodsNumber"}
    assert parsed["result"]["goodsNumber"] == "A000000239676"
    assert parsed["result"]["source"] == "goodsNumber"
    assert parsed["warnings"] == []
    assert parsed["references"][0]["label"] == "Olive Young product page"


def test_rejects_invalid_command_as_one_json_failure_object():
    result = run_cli(["bad-command"])

    assert result.returncode != 0
    assert result.stderr == ""
    parsed = json.loads(result.stdout)
    assert parsed["ok"] is False
    assert parsed["command"] == "bad-command"
    assert parsed["error"]["code"] == "invalid_request"
    assert parsed["error"]["recoverable"] is True
    assert parsed["error"]["recoveryAction"] == {"kind": "inspect_tool_help"}


def test_normalizes_product_url_in_success_envelope_input():
    product_url = "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676"
    result = run_cli(["normalize-product", "--product-url", product_url])

    assert result.returncode == 0
    assert result.stderr == ""
    parsed = json.loads(result.stdout)
    assert parsed["input"] == {
        "goodsNumber": "A000000239676",
        "source": "productUrl",
        "productUrl": product_url,
    }


def test_rejects_foreign_product_url_with_clear_retry_guidance():
    result = run_cli(["normalize-product", "--product-url", "https://example.com/item?goodsNo=A000000239676"])

    assert result.returncode == 2
    assert result.stderr == ""
    parsed = json.loads(result.stdout)
    assert parsed["error"]["parameter"] == "productUrl"
    assert "--goods-number" in parsed["error"]["recoveryHint"]


def test_csv_requires_out_before_network_request():
    result = run_cli(["fetch-reviews", "--goods-number", "A000000239676", "--format", "csv"])

    assert result.returncode == 2
    assert result.stderr == ""
    parsed = json.loads(result.stdout)
    assert parsed["error"]["code"] == "invalid_request"
    assert parsed["error"]["parameter"] == "out"


def test_command_help_mentions_source_stop_coverage_auth_and_page_size_default():
    result = run_cli(["fetch-reviews", "--help"])

    assert result.returncode == 0
    assert "oyreviews fetch-reviews --public-only --goods-number A000000239676 --until-source-stop" in result.stdout
    assert "oyreviews fetch-reviews --public-only --goods-number A000000239676 --coverage expanded-public" in result.stdout
    assert "--page-size <n>" in result.stdout
    assert "--all" in result.stdout
    assert "Deprecated alias" in result.stdout
    assert "--coverage <mode>" in result.stdout
    assert "--cookie <cookie>" in result.stdout
    assert "--cookie-file <path>" in result.stdout
    assert "--from-curl <path>" in result.stdout
    assert "Auth workflow for agents" in result.stdout
    assert "Do not ask for passwords" in result.stdout
    assert "Leave sign-in to the user" in result.stdout
    assert "DevTools" not in result.stdout
    assert "default 50" in result.stdout
    assert "bounded newest-first fetches with --count N are the recommended stable path" in result.stdout
    assert "full all-review export" in result.stdout
    assert "Maximum deduplicated recent reviews" in result.stdout
    assert "Stop if the source refuses access" in result.stdout
    assert "Do not navigate an agent browser directly to the JSON review API" in result.stdout


def test_rejects_source_stop_and_count_together_before_network_request():
    result = run_cli(["fetch-reviews", "--goods-number", "A000000239676", "--until-source-stop", "--count", "10"])

    assert result.returncode == 2
    assert result.stderr == ""
    parsed = json.loads(result.stdout)
    assert parsed["error"]["code"] == "invalid_request"
    assert parsed["error"]["parameter"] == "untilSourceStop"
    assert "either --until-source-stop or --count" in parsed["error"]["message"]


def test_rejects_empty_cookie_before_network_request(monkeypatch, capsys):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    exit_code = cli_module.run(["fetch-reviews", "--goods-number", "A000000239676", "--cookie", ""])

    assert exit_code == 2
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["error"]["parameter"] == "cookie"


def test_fetch_success_envelope_reports_effective_defaults(monkeypatch, capsys):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs == {"auth_cookie": None}

        def fetch_reviews(self, **kwargs):
            return {
                "goodsNumber": kwargs["goods_number"],
                "reviews": [],
                "pagination": {"requestedCount": kwargs["count"], "returnedCount": 0},
                "metadata": {
                    "pageSize": kwargs["page_size"],
                    "delayMs": kwargs["delay_ms"],
                    "sortType": kwargs["sort_type"],
                    "reviewType": kwargs["review_type"],
                },
                "references": [],
                "warnings": [],
            }

    monkeypatch.setattr(operations_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run(["fetch-reviews", "--goods-number", "A000000239676", "--count", "1"])

    assert exit_code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["input"] == {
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


def test_until_source_stop_passes_unbounded_count_to_client(monkeypatch, capsys):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs == {"auth_cookie": None}

        def fetch_reviews(self, **kwargs):
            return {
                "goodsNumber": kwargs["goods_number"],
                "reviews": [],
                "pagination": {"requestedCount": kwargs["count"], "returnedCount": 0},
                "metadata": {"pageSize": kwargs["page_size"]},
                "references": [],
                "warnings": [],
            }

    monkeypatch.setattr(operations_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run(["fetch-reviews", "--goods-number", "A000000239676", "--until-source-stop"])

    assert exit_code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["input"] == {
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
    assert parsed["result"]["pagination"]["requestedCount"] is None


def test_expanded_public_coverage_passes_unbounded_count_and_reports_input(monkeypatch, capsys):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs == {"auth_cookie": None}

        def fetch_reviews(self, **kwargs):
            assert kwargs["count"] is None
            assert kwargs["coverage"] == "expanded-public"
            return {
                "goodsNumber": kwargs["goods_number"],
                "reviews": [],
                "pagination": {"requestedCount": kwargs["count"], "returnedCount": 0},
                "coverage": {
                    "mode": "expanded-public",
                    "reportedTotal": 10,
                    "returnedCount": 0,
                    "complete": False,
                    "coveragePercent": 0.0,
                    "missingCount": 10,
                    "missingReason": "test",
                },
                "metadata": {"pageSize": kwargs["page_size"]},
                "references": [],
                "warnings": [],
            }

    monkeypatch.setattr(operations_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run(["fetch-reviews", "--goods-number", "A000000239676", "--coverage", "expanded-public"])

    assert exit_code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["input"]["coverage"] == "expanded-public"
    assert "untilSourceStop" not in parsed["input"]
    assert "count" not in parsed["input"]
    assert parsed["result"]["coverage"]["mode"] == "expanded-public"


def test_rejects_expanded_public_coverage_with_count_before_network_request():
    result = run_cli(["fetch-reviews", "--goods-number", "A000000239676", "--coverage", "expanded-public", "--count", "10"])

    assert result.returncode == 2
    parsed = json.loads(result.stdout)
    assert parsed["error"]["parameter"] == "coverage"
    assert "cannot be combined with --count" in parsed["error"]["message"]


def test_unknown_fetch_flag_redacts_cookie_like_value_before_network_request():
    cases = [
        (["--cooke", "OYSESSIONID=leak; other=1"], "leak"),
        (["--cookiee", "SID=parameter-leak; other=1"], "parameter-leak"),
    ]
    for args, leaked_text in cases:
        result = run_cli(["fetch-reviews", "--goods-number", "A000000239676", *args])

        assert result.returncode == 2
        parsed = json.loads(result.stdout)
        assert parsed["error"]["code"] == "unknown_parameter"
        assert parsed["error"]["actual"] == "<redacted>"
        assert leaked_text not in result.stdout


def test_cookie_file_is_passed_to_client_and_redacted(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)
    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("OYSESSIONID=file-secret\n", encoding="utf-8")

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs == {"auth_cookie": "OYSESSIONID=file-secret"}

        def fetch_reviews(self, **kwargs):
            return {
                "goodsNumber": kwargs["goods_number"],
                "reviews": [],
                "pagination": {"requestedCount": kwargs["count"], "returnedCount": 0},
                "metadata": {"authCookieProvided": True},
                "references": [],
                "warnings": [],
            }

    monkeypatch.setattr(operations_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run([
        "fetch-reviews",
        "--goods-number",
        "A000000239676",
        "--count",
        "1",
        "--cookie-file",
        str(cookie_file),
    ])

    assert exit_code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["input"]["authCookie"] == "<redacted>"
    assert "file-secret" not in output


def test_from_curl_extracts_cookie_and_redacts(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)
    curl_file = tmp_path / "request.curl"
    curl_file.write_text("curl 'https://m.oliveyoung.co.kr/review/api/v2/reviews/cursor' -H 'Cookie: OYSESSIONID=curl-secret; other=1'", encoding="utf-8")

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs == {"auth_cookie": "OYSESSIONID=curl-secret; other=1"}

        def fetch_reviews(self, **kwargs):
            return {
                "goodsNumber": kwargs["goods_number"],
                "reviews": [],
                "pagination": {"requestedCount": kwargs["count"], "returnedCount": 0},
                "metadata": {"authCookieProvided": True},
                "references": [],
                "warnings": [],
            }

    monkeypatch.setattr(operations_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run([
        "fetch-reviews",
        "--goods-number",
        "A000000239676",
        "--count",
        "1",
        "--from-curl",
        str(curl_file),
    ])

    assert exit_code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["input"]["authCookie"] == "<redacted>"
    assert "curl-secret" not in output


def test_cookie_is_passed_to_client_and_redacted_from_success_input(monkeypatch, capsys):
    monkeypatch.delenv("OLIVEYOUNG_COOKIE", raising=False)

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs == {"auth_cookie": "OYSESSIONID=secret"}

        def fetch_reviews(self, **kwargs):
            return {
                "goodsNumber": kwargs["goods_number"],
                "reviews": [],
                "pagination": {"requestedCount": kwargs["count"], "returnedCount": 0},
                "metadata": {"pageSize": kwargs["page_size"], "authCookieProvided": True},
                "references": [],
                "warnings": [],
            }

    monkeypatch.setattr(operations_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run([
        "fetch-reviews",
        "--goods-number",
        "A000000239676",
        "--count",
        "1",
        "--cookie",
        "OYSESSIONID=secret",
    ])

    assert exit_code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["input"]["authCookie"] == "<redacted>"
    assert "secret" not in output


def test_public_only_skips_private_settings_and_rejects_conflicting_flags(monkeypatch, capsys):
    def no_private_inputs(*args):
        raise AssertionError("public calls may not resolve session inputs")

    monkeypatch.setenv("OLIVEYOUNG_COOKIE", "synthetic-private-value")
    monkeypatch.setattr(operations_module, "resolve_auth_cookie", no_private_inputs)
    monkeypatch.setattr(operations_module, "fetch_reviews_operation", lambda data: {"reviews": []})
    args = ["fetch-reviews", "--public-only", "--goods-number", "A000000239676"]
    assert cli_module.run(args) == 0
    envelope = json.loads(capsys.readouterr().out)
    assert "authCookie" not in envelope["input"]
    for flag in ("--cookie", "--cookie-file", "--from-curl"):
        assert cli_module.run([*args, flag, "synthetic-private-value"]) == 2
        text = capsys.readouterr().out
        assert "synthetic-private-value" not in text
        assert json.loads(text)["error"]["code"] == "invalid_request"


def test_unsupported_equals_flag_does_not_echo_its_value(capsys):
    code = cli_module.run(["fetch-reviews", "--public-only", "--cookie=synthetic-private-value"])
    assert code == 2 and "synthetic-private-value" not in capsys.readouterr().out


def test_csv_status_keeps_coverage_without_repeating_the_reviews(tmp_path):
    result = {
        "goodsNumber": "A000000239676", "reviews": [{"reviewId": 1}],
        "pagination": {"returnedCount": 1, "loginRequired": True},
        "coverage": {"mode": "cursor", "complete": False},
    }
    status, _ = cli_module.write_output_file(result, {"format": "csv", "out": str(tmp_path / "reviews.csv")})
    assert status["coverage"] == result["coverage"]
    assert status["pagination"] == result["pagination"]
    assert status["reviewCount"] == 1 and "reviews" not in status
