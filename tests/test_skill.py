from pathlib import Path


def test_project_skill_guides_agents_to_cli_cookie_workflow():
    skill = Path("skills/oliveyoung-reviews/SKILL.md").read_text(encoding="utf-8")

    assert "name: oliveyoung-reviews" in skill
    assert "Use the `oyreviews` CLI as the primary API" in skill
    assert "--cookie-file" in skill
    assert "--from-curl" in skill
    assert "do not ask the user for passwords" in skill
    assert "uv run oyreviews-mcp" in skill
