from pathlib import Path


def test_project_skill_stops_at_login_and_reports_partial_results():
    skill = Path("skills/oliveyoung-reviews/SKILL.md").read_text(encoding="utf-8")

    assert "name: oliveyoung-reviews" in skill
    assert "Use the `oyreviews` CLI as the primary API" in skill
    examples = [line for line in skill.splitlines() if "oyreviews fetch-reviews --" in line and "--help" not in line]
    assert examples and all("--public-only" in example for example in examples)
    assert "Stop at `loginRequired`" in skill
    assert "leave sign-in to the user" in skill
    assert "Do not ask for passwords, cookies" in skill
    for forbidden in ("--cookie", "--from-curl", "Copy as cURL", "OLIVEYOUNG_COOKIE"):
        assert forbidden not in skill
    assert "Do not navigate an agent browser directly to the JSON review API" in skill
    assert "uv run oyreviews-mcp" in skill
