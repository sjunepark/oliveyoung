from __future__ import annotations

import os
import shlex
from pathlib import Path
from typing import Any, Dict, Optional

from .contracts import FETCH_REVIEWS_COMMAND
from .errors import ValidationError, command_recovery, safe_actual

AUTH_USER_SUPPLIED_SESSION_GUIDANCE = (
    "For exact coverage, provide user-supplied authorized session material non-interactively with --cookie, "
    "--cookie-file, --from-curl, or OLIVEYOUNG_COOKIE."
)
AUTH_AGENT_AUTH_LIMITATION_GUIDANCE = (
    "Agents generally cannot extract Olive Young session cookies or authenticated cURL material from browser tools; "
    "browser MCPs commonly block cookie/query-string access by design. Ask the user to manually save an authenticated "
    "reviews/cursor request copied as cURL from their own browser DevTools, then pass it with --from-curl <path>."
)
AUTH_SECRET_HANDLING_GUIDANCE = "Do not ask for passwords, print cookies, commit cookies, or include cookies in transcripts/logs."
AUTH_BROWSER_BLOCK_GUARDRAIL = (
    "Do not navigate an agent browser directly to the JSON review API or try cross-origin in-page fetches; "
    "those paths can trigger Olive Young abnormal-access blocks."
)
AUTH_LOGIN_REQUIRED_RECOVERY_GUIDANCE = (
    f"{AUTH_USER_SUPPLIED_SESSION_GUIDANCE} {AUTH_AGENT_AUTH_LIMITATION_GUIDANCE}"
)
# Backward-compatible name for older internal imports; the guidance now describes the agent limitation instead of a browser-capture workflow.
AUTH_BROWSER_WORKFLOW_GUIDANCE = AUTH_AGENT_AUTH_LIMITATION_GUIDANCE


def read_auth_file(flag: str, value: str) -> str:
    path = Path(value).expanduser()
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ValidationError(
            f"{flag} could not be read.",
            code="invalid_parameter",
            operation_name=FETCH_REVIEWS_COMMAND,
            parameter=flag.lstrip("-").replace("-", ""),
            reason="The auth source file must exist and be readable by this process.",
            actual=str(path),
            recovery_hint=f"Provide a readable file path for {flag}, or use --cookie/OLIVEYOUNG_COOKIE instead.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        ) from exc


def extract_cookie_from_curl(text: str) -> Optional[str]:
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


def resolve_auth_cookie(input_data: Dict[str, Any]) -> Optional[str]:
    auth_cookie = input_data.get("authCookie")
    if auth_cookie is None and input_data.get("authCookieFile") is not None:
        auth_cookie = read_auth_file("--cookie-file", input_data["authCookieFile"])
    if auth_cookie is None and input_data.get("authFromCurl") is not None:
        curl_text = read_auth_file("--from-curl", input_data["authFromCurl"])
        auth_cookie = extract_cookie_from_curl(curl_text)
        if auth_cookie is None:
            raise ValidationError(
                "--from-curl did not contain a Cookie header.",
                code="invalid_parameter",
                operation_name=FETCH_REVIEWS_COMMAND,
                parameter="fromCurl",
                reason="Only copied cURL requests with a Cookie header can be used for authenticated review fetching.",
                expected="A cURL command containing -H 'Cookie: ...' or --cookie '...'.",
                recovery_hint="Copy an authenticated Olive Young review API request as cURL, or use --cookie/--cookie-file.",
                recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
            )
    if auth_cookie is None:
        auth_cookie = os.environ.get("OLIVEYOUNG_COOKIE")

    if auth_cookie is not None and not isinstance(auth_cookie, str):
        raise ValidationError(
            "authCookie must be a string.",
            code="invalid_parameter",
            operation_name=FETCH_REVIEWS_COMMAND,
            parameter="authCookie",
            reason="Cookie headers must be provided as text.",
            expected="A raw Cookie header string.",
            actual=safe_actual(auth_cookie),
            recovery_hint="Provide authCookie as a string or remove it.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        )
    if isinstance(auth_cookie, str):
        auth_cookie = auth_cookie.strip()
    if auth_cookie is not None and not auth_cookie:
        raise ValidationError(
            "Cookie auth material must not be empty.",
            code="invalid_parameter",
            operation_name=FETCH_REVIEWS_COMMAND,
            parameter="cookie",
            reason="An empty Cookie header cannot authenticate a session.",
            expected="A raw Cookie header copied from an authorized logged-in Olive Young session.",
            actual="",
            recovery_hint="Remove the auth option or provide a non-empty Cookie header.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        )
    return auth_cookie
