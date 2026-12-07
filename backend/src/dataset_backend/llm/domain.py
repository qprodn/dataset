from typing import Protocol

from dataset_backend.model.domain import ProjectModel


class LlmError(Exception):
    """Base for every upstream model failure the HTTP layer maps."""


class LlmTimeout(LlmError):
    def __init__(self) -> None:
        super().__init__("upstream model request timed out")


class LlmRejected(LlmError):
    """The upstream refused us: bad key, no permission, bad request."""

    def __init__(self, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(f"upstream model rejected the request (status {status_code})")


class LlmUpstreamError(LlmError):
    """Any other upstream failure. Messages never carry the key or request body."""

    def __init__(self, reason: str, status_code: int | None = None) -> None:
        self.reason = reason
        self.status_code = status_code
        message = reason if status_code is None else f"{reason} (status {status_code})"
        super().__init__(message)


class LlmClient(Protocol):
    def complete(self, prompt: str) -> str: ...


class LlmClientFactory(Protocol):
    def client_for(self, model: ProjectModel) -> LlmClient: ...
