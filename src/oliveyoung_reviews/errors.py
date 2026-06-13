from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class RecoveryAction:
    kind: str
    operationName: Optional[str] = None

    def to_dict(self) -> Dict[str, str]:
        data = {"kind": self.kind}
        if self.operationName is not None:
            data["operationName"] = self.operationName
        return data


class OliveYoungError(Exception):
    code = "unexpected_error"
    recoverable = False
    retryable = False


class ProductIdentifierError(OliveYoungError):
    code = "invalid_parameter"
    recoverable = True
    retryable = False

    def __init__(
        self,
        parameter: str,
        actual: Any,
        message: str,
        *,
        reason: Optional[str] = None,
        expected: Optional[str] = None,
        recovery_hint: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.parameter = parameter
        self.actual = actual
        self.reason = reason
        self.expected = expected
        self.recovery_hint = recovery_hint


class ValidationError(OliveYoungError):
    code = "invalid_request"
    recoverable = True
    retryable = False

    def __init__(
        self,
        message: str,
        *,
        code: str = "invalid_request",
        operation_name: Optional[str] = None,
        parameter: Optional[str] = None,
        reason: Optional[str] = None,
        expected: Optional[str] = None,
        actual: Any = None,
        example_input: Optional[Dict[str, Any]] = None,
        recovery_hint: Optional[str] = None,
        recovery_action: Optional[RecoveryAction] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.operation_name = operation_name
        self.parameter = parameter
        self.reason = reason
        self.expected = expected
        self.actual = actual
        self.example_input = example_input
        self.recovery_hint = recovery_hint
        self.recovery_action = recovery_action


class OliveYoungSourceError(OliveYoungError):
    def __init__(
        self,
        message: str,
        *,
        code: str,
        source_url: str,
        retryable: bool,
        recoverable: bool = True,
        status: Optional[int] = None,
        content_type: Optional[str] = None,
        recovery_hint: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.source_url = source_url
        self.retryable = retryable
        self.recoverable = recoverable
        self.status = status
        self.content_type = content_type
        self.recovery_hint = recovery_hint


SENSITIVE_ACTUAL_MARKERS = (
    "cookie:",
    "oysession",
    "sessionid",
    "authorization:",
    "bearer ",
    "token=",
    "secret=",
)
SENSITIVE_PARAMETER_MARKERS = ("auth", "cookie", "session", "token", "secret")


def _looks_like_secret(value: str) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in SENSITIVE_ACTUAL_MARKERS)


def _is_sensitive_parameter(parameter: Optional[str]) -> bool:
    if parameter is None:
        return False
    lowered = parameter.lower()
    return any(marker in lowered for marker in SENSITIVE_PARAMETER_MARKERS)


def safe_actual(value: Any) -> Any:
    if isinstance(value, str):
        if _looks_like_secret(value):
            return "<redacted>"
        return value if len(value) <= 120 else value[:117] + "..."
    if isinstance(value, dict):
        return {"type": "object", "keys": list(value.keys())[:20]}
    if isinstance(value, (list, tuple)):
        return {"type": "array", "length": len(value)}
    return value


def safe_actual_for_parameter(parameter: Optional[str], value: Any) -> Any:
    if isinstance(value, str) and _is_sensitive_parameter(parameter):
        return "<redacted>"
    return safe_actual(value)


def command_recovery(operation_name: str) -> RecoveryAction:
    return RecoveryAction(kind="inspect_command_help", operationName=operation_name)


def serialize_error(error: BaseException) -> Dict[str, Any]:
    if isinstance(error, ProductIdentifierError):
        data: Dict[str, Any] = {
            "name": error.__class__.__name__,
            "message": str(error),
            "code": error.code,
            "parameter": error.parameter,
            "actual": safe_actual(error.actual),
            "recoverable": error.recoverable,
            "retryable": error.retryable,
        }
        if error.reason is not None:
            data["reason"] = error.reason
        if error.expected is not None:
            data["expected"] = error.expected
        if error.recovery_hint is not None:
            data["recoveryHint"] = error.recovery_hint
        return data

    if isinstance(error, ValidationError):
        data = {
            "name": error.__class__.__name__,
            "message": str(error),
            "code": error.code,
            "recoverable": error.recoverable,
            "retryable": error.retryable,
        }
        if error.operation_name is not None:
            data["operationName"] = error.operation_name
        if error.parameter is not None:
            data["parameter"] = error.parameter
        if error.reason is not None:
            data["reason"] = error.reason
        if error.expected is not None:
            data["expected"] = error.expected
        if error.actual is not None:
            data["actual"] = safe_actual_for_parameter(error.parameter, error.actual)
        if error.example_input is not None:
            data["exampleInput"] = error.example_input
        if error.recovery_hint is not None:
            data["recoveryHint"] = error.recovery_hint
        if error.recovery_action is not None:
            data["recoveryAction"] = error.recovery_action.to_dict()
        return data

    if isinstance(error, OliveYoungSourceError):
        data = {
            "name": error.__class__.__name__,
            "message": str(error),
            "code": error.code,
            "retryable": error.retryable,
            "recoverable": error.recoverable,
            "sourceUrl": error.source_url,
        }
        if error.status is not None:
            data["status"] = error.status
        if error.content_type is not None:
            data["contentType"] = error.content_type
        if error.recovery_hint is not None:
            data["recoveryHint"] = error.recovery_hint
        return data

    return {
        "name": error.__class__.__name__,
        "message": str(error),
        "code": "unexpected_error",
        "recoverable": False,
        "retryable": False,
    }
