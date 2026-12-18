from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    phone: str
    password: str = Field(min_length=6, max_length=64)
    display_name: str | None = Field(default=None, max_length=64)
    doc_consents: list[str] = Field(default_factory=list, description="同意的协议 doc_type 列表")


class LoginIn(BaseModel):
    phone: str
    password: str


class SmsSendIn(BaseModel):
    phone: str
    scene: Literal["login", "bind", "reset"] = "login"


class SmsLoginIn(BaseModel):
    phone: str
    code: str
    doc_consents: list[str] = Field(default_factory=list)
    invitation_code: str | None = None


class RefreshIn(BaseModel):
    refresh_token: str


class LogoutIn(BaseModel):
    refresh_token: str


class PhoneChangeIn(BaseModel):
    old_phone: str
    new_phone: str
    code: str


class PasswordResetIn(BaseModel):
    phone: str
    code: str
    new_password: str = Field(min_length=6, max_length=64)
