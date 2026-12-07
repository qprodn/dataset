from fastapi import HTTPException

from dataset_backend.llm.domain import LlmError, LlmTimeout


def llm_http_error(error: LlmError, *, timeout_status: int) -> HTTPException:
    """Map a domain error to HTTP: timeouts use the caller's status, rest are 502."""
    status = timeout_status if isinstance(error, LlmTimeout) else 502
    return HTTPException(status_code=status, detail=str(error))
