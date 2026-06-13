import json
import subprocess
import sys

from oliveyoung_reviews import cli as cli_module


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


def test_command_help_mentions_optional_delay_all_cookie_and_page_size_default():
    result = run_cli(["fetch-reviews", "--help"])

    assert result.returncode == 0
    assert "oyreviews fetch-reviews --goods-number A000000239676 --all [--page-size 50] [--cookie '<Cookie header>']" in result.stdout
    assert "--page-size <n>" in result.stdout
    assert "--all" in result.stdout
    assert "--cookie <cookie>" in result.stdout
    assert "default 50" in result.stdout
    assert "Use this if the server rejects short sequential systematic requests" in result.stdout


def test_rejects_all_and_count_together_before_network_request():
    result = run_cli(["fetch-reviews", "--goods-number", "A000000239676", "--all", "--count", "10"])

    assert result.returncode == 2
    assert result.stderr == ""
    parsed = json.loads(result.stdout)
    assert parsed["error"]["code"] == "invalid_request"
    assert parsed["error"]["parameter"] == "all"
    assert "either --all or --count" in parsed["error"]["message"]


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

    monkeypatch.setattr(cli_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run(["fetch-reviews", "--goods-number", "A000000239676", "--count", "1"])

    assert exit_code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["input"] == {
        "goodsNumber": "A000000239676",
        "productSource": "goodsNumber",
        "count": 1,
        "pageSize": 50,
        "sortType": "DATETIME_DESC",
        "reviewType": "ALL",
        "delayMs": 0,
        "includeRaw": False,
    }


def test_fetch_all_passes_unbounded_count_to_client(monkeypatch, capsys):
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

    monkeypatch.setattr(cli_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

    exit_code = cli_module.run(["fetch-reviews", "--goods-number", "A000000239676", "--all"])

    assert exit_code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["input"] == {
        "goodsNumber": "A000000239676",
        "productSource": "goodsNumber",
        "all": True,
        "pageSize": 50,
        "sortType": "DATETIME_DESC",
        "reviewType": "ALL",
        "delayMs": 0,
        "includeRaw": False,
    }
    assert parsed["result"]["pagination"]["requestedCount"] is None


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

    monkeypatch.setattr(cli_module, "CurlCffiOliveYoungReviewsClient", FakeClient)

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
