"""业务错误码（对齐《接口契约对齐》§4.2）。"""

from __future__ import annotations

from typing import Any

# 40xxx 通用
PARAM_ERROR = 40001
NOT_FOUND = 40002
RATE_LIMITED = 40003
# 41xxx 鉴权
UNAUTHORIZED = 41001
TOKEN_EXPIRED = 41002
FORBIDDEN = 41003
# 42xxx 积分
INSUFFICIENT_CREDITS = 42001
FREEZE_FAILED = 42002
# 43xxx 支付
ORDER_CLOSED = 43001
NOTIFY_SIGN_INVALID = 43002
DUPLICATE_PAYMENT = 43003
# 43004 / 43005 为本方案扩展：待支付订单拦截、回调金额不符
PENDING_ORDER_EXISTS = 43004
AMOUNT_MISMATCH = 43005
# 44xxx 模型
MODEL_NOT_FOUND = 44001
PARAM_OUT_OF_CAPABILITY = 44002
MATERIAL_COMPLIANCE_FAILED = 44003
# 45xxx 任务
TASK_NOT_FOUND = 45001
TASK_CANCELED = 45002
TASK_TIMEOUT = 45003
# 46xxx 业务
PROJECT_NOT_FOUND = 46001
PRECONDITION_FAILED = 46002
# 50xxx 供应商
PROVIDER_FAILED = 50001
PROVIDER_RATE_LIMITED = 50002


class AppError(Exception):
    """业务异常。HTTP 状态码只表达大类，具体语义看 code。"""

    def __init__(
        self,
        code: int,
        message: str,
        *,
        http_status: int = 400,
        data: Any = None,
        error_code: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.data = data
        self.error_code = error_code

    def to_dict(self) -> dict[str, Any]:
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.error_code:
            body["error_code"] = self.error_code
        if self.data is not None:
            body["data"] = self.data
        return body


def param_error(message: str = "参数错误", data: Any = None) -> AppError:
    return AppError(PARAM_ERROR, message, http_status=400, data=data)


def not_found(message: str = "资源不存在") -> AppError:
    return AppError(NOT_FOUND, message, http_status=404)


def unauthorized(message: str = "未登录") -> AppError:
    return AppError(UNAUTHORIZED, message, http_status=401)


def forbidden(message: str = "无权限") -> AppError:
    return AppError(FORBIDDEN, message, http_status=403)


def insufficient_credits(required: int, available: int) -> AppError:
    return AppError(
        INSUFFICIENT_CREDITS,
        "积分不足，请先充值",
        http_status=402,
        data={"required": required, "available": available},
    )
