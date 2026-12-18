"""认证服务。短信通道 M0 走 mock（验证码直接返回，方便联调）。"""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_store import get_config_int
from app.core.errors import RATE_LIMITED, UNAUTHORIZED, AppError, param_error
from app.core.ids import gen_order_no  # noqa: F401  (保持 ids 模块被引用，便于扩展)
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.modules.credits import service as credits
from app.models.entities import (
    RefreshToken,
    SiteDocument,
    SmsCode,
    User,
    UserAuthIdentity,
    UserDocConsent,
    UserProfile,
)

PHONE_RE = re.compile(r"^1[3-9]\d{9}$")
SMS_EXPIRE_SECONDS = 300
SMS_MIN_INTERVAL_SECONDS = 60
SMS_DAILY_LIMIT = 5


def normalize_phone(phone: str) -> str:
    phone = (phone or "").strip().replace(" ", "").replace("-", "")
    if not PHONE_RE.match(phone):
        raise param_error("手机号格式不正确")
    return phone


# ---------------------------------------------------------------- 短信


def send_sms_code(db: Session, phone: str, scene: str, ip: str | None = None) -> dict[str, Any]:
    phone = normalize_phone(phone)
    now = datetime.now()

    last = db.execute(
        select(SmsCode)
        .where(SmsCode.phone == phone, SmsCode.scene == scene)
        .order_by(SmsCode.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if last and last.created_at and (now - last.created_at).total_seconds() < SMS_MIN_INTERVAL_SECONDS:
        raise AppError(RATE_LIMITED, "验证码发送太频繁，请 60 秒后再试", http_status=429)

    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = db.execute(
        select(func.count())
        .select_from(SmsCode)
        .where(SmsCode.phone == phone, SmsCode.created_at >= today_start)
    ).scalar_one()
    if sent_today >= SMS_DAILY_LIMIT:
        raise AppError(RATE_LIMITED, "今日验证码次数已达上限", http_status=429)

    if settings.is_mock_sms:
        code = settings.mock_sms_code
    else:
        code = f"{secrets.randbelow(1000000):06d}"
        # TODO(real): 接短信服务商（阿里云/腾讯云），凭证见 .env.example 的 SMS_*

    db.add(
        SmsCode(
            phone=phone,
            code=code,
            scene=scene,
            ip=ip,
            expires_at=now + timedelta(seconds=SMS_EXPIRE_SECONDS),
            created_at=now,
        )
    )
    db.commit()

    result: dict[str, Any] = {"phone": phone, "scene": scene, "expires_in": SMS_EXPIRE_SECONDS}
    if settings.is_mock_sms:
        result["dev_code"] = code  # 仅 mock 通道返回，生产环境不会有这个字段
    return result


def verify_sms_code(db: Session, phone: str, code: str, scene: str) -> None:
    now = datetime.now()
    row = db.execute(
        select(SmsCode)
        .where(
            SmsCode.phone == phone,
            SmsCode.scene == scene,
            SmsCode.used_at.is_(None),
            SmsCode.expires_at > now,
        )
        .order_by(SmsCode.created_at.desc())
        .limit(1)
        .with_for_update()
    ).scalar_one_or_none()
    if row is None or row.code != code:
        raise param_error("验证码不正确或已过期")
    row.used_at = now
    db.flush()


# ---------------------------------------------------------------- 用户创建


def _invite_code() -> str:
    return secrets.token_hex(4).upper()


def _create_user(
    db: Session,
    *,
    phone: str,
    password: str | None,
    nickname: str | None,
    ip: str | None,
) -> User:
    now = datetime.now()
    user = User(
        phone=phone,
        nickname=(nickname or f"用户{phone[-4:]}").strip(),
        status=1,
        register_ip=ip,
        last_login_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(user)
    db.flush()

    db.add(
        UserAuthIdentity(
            user_id=user.id,
            identity_type="phone",
            identity_value=phone,
            password_hash=hash_password(password) if password else None,
            created_at=now,
        )
    )
    db.add(UserProfile(user_id=user.id, invite_code=_invite_code(), updated_at=now))
    credits.ensure_account(db, user.id)

    gift = get_config_int(db, "register_gift_points", 0)
    if gift > 0:  # 一期为 0（§7.2-2），二期开启
        credits.grant(db, user.id, gift, "gift", remark="注册赠送")

    db.flush()
    return user


def _find_by_phone(db: Session, phone: str) -> User | None:
    return db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()


def record_consents(
    db: Session, user_id: int, doc_types: list[str], ip: str | None, ua: str | None
) -> None:
    if not doc_types:
        return
    docs = list(
        db.execute(
            select(SiteDocument).where(
                SiteDocument.doc_type.in_(doc_types), SiteDocument.is_current == 1
            )
        ).scalars()
    )
    now = datetime.now()
    for doc in docs:
        exists = db.execute(
            select(UserDocConsent).where(
                UserDocConsent.user_id == user_id, UserDocConsent.doc_id == doc.id
            )
        ).scalar_one_or_none()
        if exists:
            continue
        db.add(
            UserDocConsent(
                user_id=user_id,
                doc_id=doc.id,
                doc_type=doc.doc_type,
                version=doc.version,
                ip=ip,
                ua=(ua or "")[:255] or None,
                created_at=now,
            )
        )
    db.flush()


# ---------------------------------------------------------------- 注册 / 登录


def register(
    db: Session,
    *,
    phone: str,
    password: str,
    display_name: str | None,
    doc_consents: list[str],
    ip: str | None,
    ua: str | None,
) -> User:
    phone = normalize_phone(phone)
    if _find_by_phone(db, phone) is not None:
        raise param_error("该手机号已注册，请直接登录")
    user = _create_user(db, phone=phone, password=password, nickname=display_name, ip=ip)
    record_consents(db, user.id, doc_consents, ip, ua)
    db.commit()
    return user


def login_with_password(db: Session, *, phone: str, password: str, ip: str | None) -> User:
    phone = normalize_phone(phone)
    user = _find_by_phone(db, phone)
    if user is None:
        raise AppError(UNAUTHORIZED, "手机号或密码不正确", http_status=401)
    identity = db.execute(
        select(UserAuthIdentity).where(
            UserAuthIdentity.user_id == user.id,
            UserAuthIdentity.identity_type == "phone",
        )
    ).scalar_one_or_none()
    if identity is None or not identity.password_hash or not verify_password(
        password, identity.password_hash
    ):
        raise AppError(UNAUTHORIZED, "手机号或密码不正确", http_status=401)
    if user.status != 1:
        raise AppError(UNAUTHORIZED, "账号已被封禁", http_status=403)
    user.last_login_at = datetime.now()
    db.commit()
    return user


def login_with_sms(
    db: Session,
    *,
    phone: str,
    code: str,
    doc_consents: list[str],
    ip: str | None,
    ua: str | None,
) -> User:
    phone = normalize_phone(phone)
    verify_sms_code(db, phone, code, "login")
    user = _find_by_phone(db, phone)
    if user is None:
        user = _create_user(db, phone=phone, password=None, nickname=None, ip=ip)
    if user.status != 1:
        raise AppError(UNAUTHORIZED, "账号已被封禁", http_status=403)
    record_consents(db, user.id, doc_consents, ip, ua)
    user.last_login_at = datetime.now()
    db.commit()
    return user


def change_phone(db: Session, *, user: User, old_phone: str, new_phone: str, code: str) -> User:
    """换绑手机号：校验旧号归属、验证码（新号收到的 bind 短信），并同步登录身份。"""
    old_phone = normalize_phone(old_phone)
    new_phone = normalize_phone(new_phone)
    if old_phone != user.phone:
        raise param_error("当前手机号与账号不一致")
    if new_phone == user.phone:
        raise param_error("新手机号与当前手机号相同")
    if _find_by_phone(db, new_phone) is not None:
        raise param_error("该手机号已被注册")
    # 验证码必须发到新手机号上（scene=bind）
    verify_sms_code(db, new_phone, code, "bind")

    user.phone = new_phone
    user.updated_at = datetime.now()
    identities = db.execute(
        select(UserAuthIdentity).where(
            UserAuthIdentity.user_id == user.id,
            UserAuthIdentity.identity_type == "phone",
        )
    ).scalars()
    for identity in identities:
        identity.identity_value = new_phone
    db.commit()
    db.refresh(user)
    return user


def reset_password(db: Session, *, phone: str, code: str, new_password: str) -> None:
    phone = normalize_phone(phone)
    verify_sms_code(db, phone, code, "reset")
    user = _find_by_phone(db, phone)
    if user is None:
        raise param_error("该手机号未注册")
    identity = db.execute(
        select(UserAuthIdentity).where(
            UserAuthIdentity.user_id == user.id,
            UserAuthIdentity.identity_type == "phone",
        )
    ).scalar_one_or_none()
    if identity is None:
        identity = UserAuthIdentity(
            user_id=user.id,
            identity_type="phone",
            identity_value=phone,
            created_at=datetime.now(),
        )
        db.add(identity)
    identity.password_hash = hash_password(new_password)
    db.commit()


# ---------------------------------------------------------------- Token


def issue_tokens(db: Session, user: User, *, device: str | None, ip: str | None) -> dict[str, Any]:
    raw, hashed = new_refresh_token()
    now = datetime.now()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hashed,
            device=(device or "")[:128] or None,
            ip=ip,
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
            created_at=now,
        )
    )
    db.commit()
    return {
        "access_token": create_access_token(user.id),
        "refresh_token": raw,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
    }


def refresh_tokens(db: Session, raw_token: str, *, ip: str | None) -> dict[str, Any]:
    hashed = hash_token(raw_token)
    row = db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hashed).with_for_update()
    ).scalar_one_or_none()
    now = datetime.now()
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        raise AppError(UNAUTHORIZED, "登录已失效，请重新登录", http_status=401)
    user = db.get(User, row.user_id)
    if user is None or user.status != 1:
        raise AppError(UNAUTHORIZED, "账号不可用", http_status=401)

    row.revoked_at = now  # 轮换：旧 refresh token 立即作废
    db.flush()
    return issue_tokens(db, user, device=row.device, ip=ip)


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    hashed = hash_token(raw_token)
    row = db.execute(select(RefreshToken).where(RefreshToken.token_hash == hashed)).scalar_one_or_none()
    if row is not None and row.revoked_at is None:
        row.revoked_at = datetime.now()
        db.commit()


def capabilities(db: Session) -> dict[str, Any]:
    return {
        "sms_login": True,
        "password_login": True,
        "wechat_login": False,  # M0 未接微信开放平台，接口保留
        "register_gift_points": get_config_int(db, "register_gift_points", 0),
        "sms_provider": settings.sms_provider,
    }
