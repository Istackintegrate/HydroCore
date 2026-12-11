from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from app.schemas.common import Email, Name, OutModel, Page, PageQuery, Password, StrictModel

RoleName = Literal["admin", "manager", "storekeeper", "production_supervisor", "quality_officer",
                   "sales_officer", "accountant", "viewer"]
OtpCode = Annotated[str, Field(pattern=r"^\d{6}$")]


class LoginIn(StrictModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)
    otp: OtpCode | None = None


class RefreshIn(StrictModel):
    refresh_token: str = Field(min_length=20, max_length=200)


class TokenOut(OutModel):
    access_token: str
    refresh_token: str
    token_type: str = "Bearer"
    expires_in: int


class MeOut(OutModel):
    id: int
    email: str
    full_name: str
    role: str
    department: str | None
    mfa_enabled: bool
    permissions: list[str]
    session_mfa: bool


class MfaEnrollOut(OutModel):
    secret: str
    otpauth_uri: str


class MfaConfirmIn(StrictModel):
    code: OtpCode


class ChangePasswordIn(StrictModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: Password


class UserCreateIn(StrictModel):
    email: Email
    full_name: Name
    password: Password
    role: RoleName
    department: str | None = Field(None, max_length=80)


class UserUpdateIn(StrictModel):
    full_name: Name | None = None
    department: str | None = Field(None, max_length=80)
    role: RoleName | None = None
    is_active: bool | None = None


class PasswordResetIn(StrictModel):
    new_password: Password


class UserQuery(PageQuery):
    role: RoleName | None = None
    search: str | None = Field(None, max_length=80)


class UserOut(OutModel):
    id: int
    email: str
    full_name: str
    role: str
    department: str | None
    is_active: bool
    mfa_enabled: bool
    locked_until: str | None
    last_login_at: str | None
    created_at: str


class LoginRecordOut(OutModel):
    id: int
    ip: str | None
    success: bool
    reason: str | None
    created_at: str


class SessionOut(OutModel):
    id: str
    ip: str | None
    user_agent: str | None
    mfa: bool
    created_at: str


class UserDetailOut(UserOut):
    login_history: list[LoginRecordOut]
    active_sessions: list[SessionOut]


class UserPage(Page[UserOut]):
    pass


class RoleOut(OutModel):
    id: int
    name: str
    description: str
    permissions: list[str]


class RoleList(OutModel):
    items: list[RoleOut]
