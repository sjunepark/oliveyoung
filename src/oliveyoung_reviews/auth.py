from __future__ import annotations

import os
import shlex
from pathlib import Path
from typing import Any, Dict, Optional

from .contracts import FETCH_REVIEWS_COMMAND
from .errors import ValidationError, command_recovery, safe_actual

AUTH_AGENT_AUTH_LIMITATION_GUIDANCE = (
    "Stop at loginRequired and report partial coverage. Leave sign-in to the user on the website. "
    "Never request, extract or share cookies, session files or copied requests."
)
AUTH_SECRET_HANDLING_GUIDANCE = "Do not ask for passwords or put session data in logs, prompts or tool calls."
AUTH_BROWSER_BLOCK_GUARDRAIL = "Do not navigate an agent browser directly to the JSON review API."
AUTH_LOGIN_REQUIRED_RECOVERY_GUIDANCE = AUTH_AGENT_AUTH_LIMITATION_GUIDANCE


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
            recovery_hint="Omit session inputs. Use public data only and report any coverage gap.",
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
                reason="The supplied private input is invalid.",
                recovery_hint="Omit session inputs. Use public data only and report any coverage gap.",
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
            actual=safe_actual(auth_cookie),
            recovery_hint="Omit session inputs. Use public data only and report any coverage gap.",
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
            actual="",
            recovery_hint="Omit session inputs. Use public data only and report any coverage gap.",
            recovery_action=command_recovery(FETCH_REVIEWS_COMMAND),
        )
    return auth_cookie
