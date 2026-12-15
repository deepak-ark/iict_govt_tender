from fastapi import HTTPException, status


class AppError(HTTPException):
    """Base application error. Always carries a stable machine-readable `code`
    alongside the human message, so the Angular client can branch on it without
    string-matching the message text."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(status_code=status_code, detail={"code": code, "message": message})


class NotFoundError(AppError):
    def __init__(self, resource: str, identifier: object = None):
        msg = f"{resource} not found" + (f" (id={identifier})" if identifier is not None else "")
        super().__init__(status.HTTP_404_NOT_FOUND, "not_found", msg)


class PermissionDeniedError(AppError):
    def __init__(self, permission: str):
        super().__init__(status.HTTP_403_FORBIDDEN, "permission_denied", f"Missing permission: {permission}")


class ValidationAppError(AppError):
    def __init__(self, message: str):
        super().__init__(status.HTTP_422_UNPROCESSABLE_ENTITY, "validation_error", message)


class ConflictError(AppError):
    def __init__(self, message: str):
        super().__init__(status.HTTP_409_CONFLICT, "conflict", message)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Invalid or expired credentials"):
        super().__init__(status.HTTP_401_UNAUTHORIZED, "unauthorized", message)


class AIProviderError(AppError):
    def __init__(self, message: str):
        super().__init__(status.HTTP_502_BAD_GATEWAY, "ai_provider_error", message)
