"""积分账本：账户 / 批次 / 流水 / 冻结。

不变式（每日对账任务就是校验这两条）：
    A. SUM(credit_grants.remaining_points) == credit_accounts.available_points
    B. SUM(credit_ledger.points)            == credit_accounts.available_points

流水语义（points 恒等于「可用余额的增量」）：
    grant    +n   到账
    freeze   -n   任务预扣（可用 → 冻结）
    unfreeze +n   结算前把冻结全额放回可用
    consume  -a   按实际用量实扣
    refund   +n   任务失败/取消/超时，全额退回
    expire   -n   批次到期清空
    adjust   ±n   运营人工调整（必须写审计日志）

因此一次成功任务的净效果 = freeze(-n) + unfreeze(+n) + consume(-a) = -a。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import case, func, select, text
from sqlalchemy.orm import Session

from app.core.errors import FREEZE_FAILED, insufficient_credits
from app.models.entities import (
    CreditAccount,
    CreditFreeze,
    CreditGrant,
    CreditLedger,
)

SOURCE_PRIORITY = {"gift": 0, "subscribe": 1, "purchase": 2}


# ---------------------------------------------------------------- 账户


def ensure_account(db: Session, user_id: int) -> None:
    """幂等建账户（并发安全：INSERT IGNORE + 唯一主键）。"""
    db.execute(
        text(
            "INSERT IGNORE INTO credit_accounts "
            "(user_id, space_id, available_points, frozen_points, total_granted, "
            "total_consumed, version) VALUES (:uid, 0, 0, 0, 0, 0, 0)"
        ),
        {"uid": user_id},
    )


def _account_stmt(user_id: int):
    # 一期恒为个人空间 space_id=0
    return select(CreditAccount).where(
        CreditAccount.space_id == 0, CreditAccount.user_id == user_id
    )


def _lock_account(db: Session, user_id: int) -> CreditAccount:
    ensure_account(db, user_id)
    acct = db.execute(_account_stmt(user_id).with_for_update()).scalar_one()
    return acct


def get_account(db: Session, user_id: int) -> CreditAccount:
    acct = db.execute(_account_stmt(user_id)).scalar_one_or_none()
    if acct is None:
        ensure_account(db, user_id)
        db.flush()
        acct = db.execute(_account_stmt(user_id)).scalar_one()
    return acct


# ---------------------------------------------------------------- 流水


def _write_ledger(
    db: Session,
    *,
    user_id: int,
    change_type: str,
    points: int,
    balance_after: int,
    grant_id: int | None = None,
    order_id: int | None = None,
    task_id: int | None = None,
    project_type: str | None = None,
    project_id: int | None = None,
    canvas_id: int | None = None,
    remark: str | None = None,
) -> CreditLedger:
    row = CreditLedger(
        space_id=0,
        user_id=user_id,
        change_type=change_type,
        points=points,
        balance_after=balance_after,
        grant_id=grant_id,
        order_id=order_id,
        task_id=task_id,
        project_type=project_type,
        project_id=project_id,
        canvas_id=canvas_id,
        remark=remark,
        created_at=datetime.now(),
    )
    db.add(row)
    return row


# ---------------------------------------------------------------- 批次挑选


def _pick_grants(db: Session, user_id: int, now: datetime) -> list[CreditGrant]:
    """按「赠送 → 订阅 → 充值，同类先到期先扣」挑批次，并加行锁。"""
    order = (
        case(SOURCE_PRIORITY, value=CreditGrant.source_type, else_=99),
        CreditGrant.expires_at.asc(),
        CreditGrant.id.asc(),
    )
    stmt = (
        select(CreditGrant)
        .where(
            CreditGrant.user_id == user_id,
            CreditGrant.remaining_points > 0,
            (CreditGrant.expires_at.is_(None)) | (CreditGrant.expires_at > now),
        )
        .order_by(*order)
        .with_for_update()
    )
    return list(db.execute(stmt).scalars())


def _deduct_from_grants(grants: list[CreditGrant], points: int) -> list[dict[str, int]]:
    """从批次里扣 points，返回各批次扣了多少。"""
    detail: list[dict[str, int]] = []
    left = points
    for g in grants:
        if left <= 0:
            break
        take = min(g.remaining_points, left)
        if take <= 0:
            continue
        g.remaining_points -= take
        left -= take
        detail.append({"grant_id": g.id, "points": take})
    if left > 0:
        raise ValueError(f"grants insufficient, left={left}")
    return detail


# ---------------------------------------------------------------- 到账


def grant(
    db: Session,
    user_id: int,
    points: int,
    source_type: str,
    *,
    source_id: int | None = None,
    order_id: int | None = None,
    expires_at: datetime | None = None,
    remark: str | None = None,
) -> CreditGrant:
    if points <= 0:
        raise ValueError("grant points must be positive")
    if source_type not in SOURCE_PRIORITY:
        raise ValueError(f"unknown source_type {source_type}")

    acct = _lock_account(db, user_id)
    now = datetime.now()
    g = CreditGrant(
        space_id=0,
        user_id=user_id,
        source_type=source_type,
        source_id=source_id,
        granted_points=points,
        remaining_points=points,
        granted_at=now,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(g)
    db.flush()

    acct.available_points += points
    acct.total_granted += points
    acct.version += 1
    _write_ledger(
        db,
        user_id=user_id,
        change_type="grant",
        points=points,
        balance_after=acct.available_points,
        grant_id=g.id,
        order_id=order_id,
        remark=remark,
    )
    db.flush()
    return g


# ---------------------------------------------------------------- 冻结 / 结算 / 退回


def freeze(
    db: Session,
    user_id: int,
    task_id: int,
    points: int,
    *,
    expires_at: datetime | None = None,
    project_type: str | None = None,
    project_id: int | None = None,
    remark: str | None = None,
) -> CreditFreeze | None:
    """任务提交时预扣积分。points<=0 时不冻结，返回 None。"""
    if points <= 0:
        return None

    now = datetime.now()
    acct = _lock_account(db, user_id)
    if acct.available_points < points:
        raise insufficient_credits(required=points, available=acct.available_points)

    grants = _pick_grants(db, user_id, now)
    total = sum(g.remaining_points for g in grants)
    if total < points:  # 理论上不会发生（账户余额与批次汇总一致），发生即为数据异常
        raise insufficient_credits(required=points, available=total)

    try:
        detail = _deduct_from_grants(grants, points)
    except ValueError as exc:
        raise insufficient_credits(required=points, available=total) from exc

    acct.available_points -= points
    acct.frozen_points += points
    acct.version += 1

    fz = CreditFreeze(
        space_id=0,
        user_id=user_id,
        task_id=task_id,
        frozen_points=points,
        settled_points=0,
        status="frozen",
        detail=detail,
        expires_at=expires_at,
        created_at=now,
        updated_at=now,
    )
    db.add(fz)
    db.flush()

    _write_ledger(
        db,
        user_id=user_id,
        change_type="freeze",
        points=-points,
        balance_after=acct.available_points,
        task_id=task_id,
        project_type=project_type,
        project_id=project_id,
        remark=remark,
    )
    db.flush()
    return fz


def _restore_detail(db: Session, detail: list[dict[str, Any]]) -> None:
    """把冻结时扣掉的批次额度按「后扣的先还」顺序还回去。"""
    for item in reversed(detail or []):
        gid = int(item["grant_id"])
        pts = int(item["points"])
        db.execute(
            text(
                "UPDATE credit_grants SET remaining_points = remaining_points + :pts "
                "WHERE id = :gid"
            ),
            {"pts": pts, "gid": gid},
        )


def settle(
    db: Session,
    task_id: int,
    actual_points: int,
    *,
    project_type: str | None = None,
    project_id: int | None = None,
    remark: str | None = None,
) -> CreditFreeze | None:
    """任务成功结算：解冻全额 → 按实际用量实扣。幂等。"""
    fz = db.execute(
        select(CreditFreeze).where(CreditFreeze.task_id == task_id).with_for_update()
    ).scalar_one_or_none()
    if fz is None or fz.status != "frozen":
        return fz  # 已结算/已退回/无冻结，直接返回

    frozen = fz.frozen_points
    actual = max(0, min(int(actual_points), frozen))  # 永远不允许比冻结扣得多
    now = datetime.now()
    acct = _lock_account(db, fz.user_id)

    # 1) 冻结全额放回
    _restore_detail(db, fz.detail or [])
    acct.frozen_points -= frozen
    acct.available_points += frozen
    _write_ledger(
        db,
        user_id=fz.user_id,
        change_type="unfreeze",
        points=frozen,
        balance_after=acct.available_points,
        task_id=task_id,
        project_type=project_type,
        project_id=project_id,
        remark="结算前解冻",
    )

    # 2) 按实际用量实扣
    if actual > 0:
        grants = _pick_grants(db, fz.user_id, now)
        try:
            _deduct_from_grants(grants, actual)
        except ValueError as exc:  # 数据异常：宁可少扣也不能扣成负数
            raise RuntimeError(f"settle deduct failed for task {task_id}") from exc
        acct.available_points -= actual
        acct.total_consumed += actual
        _write_ledger(
            db,
            user_id=fz.user_id,
            change_type="consume",
            points=-actual,
            balance_after=acct.available_points,
            task_id=task_id,
            project_type=project_type,
            project_id=project_id,
            remark=remark,
        )

    acct.version += 1
    fz.status = "settled"
    fz.settled_points = actual
    fz.updated_at = now
    db.flush()
    return fz


def release(
    db: Session,
    task_id: int,
    *,
    reason: str = "任务失败，积分已退回",
    project_type: str | None = None,
    project_id: int | None = None,
) -> CreditFreeze | None:
    """任务失败 / 取消 / 超时：全额退回。幂等。"""
    fz = db.execute(
        select(CreditFreeze).where(CreditFreeze.task_id == task_id).with_for_update()
    ).scalar_one_or_none()
    if fz is None or fz.status != "frozen":
        return fz

    frozen = fz.frozen_points
    acct = _lock_account(db, fz.user_id)
    _restore_detail(db, fz.detail or [])
    acct.frozen_points -= frozen
    acct.available_points += frozen
    acct.version += 1
    _write_ledger(
        db,
        user_id=fz.user_id,
        change_type="refund",
        points=frozen,
        balance_after=acct.available_points,
        task_id=task_id,
        project_type=project_type,
        project_id=project_id,
        remark=reason,
    )
    fz.status = "released"
    fz.updated_at = datetime.now()
    db.flush()
    return fz


# ---------------------------------------------------------------- 过期 / 调整


def expire_due(db: Session, now: datetime | None = None) -> int:
    """把已到期批次的剩余积分清零，返回处理条数。"""
    now = now or datetime.now()
    rows = list(
        db.execute(
            select(CreditGrant)
            .where(
                CreditGrant.remaining_points > 0,
                CreditGrant.expires_at.is_not(None),
                CreditGrant.expires_at <= now,
            )
            .order_by(CreditGrant.user_id, CreditGrant.id)
            .with_for_update()
        ).scalars()
    )
    for g in rows:
        acct = _lock_account(db, g.user_id)
        pts = g.remaining_points
        g.remaining_points = 0
        acct.available_points -= pts
        acct.version += 1
        _write_ledger(
            db,
            user_id=g.user_id,
            change_type="expire",
            points=-pts,
            balance_after=acct.available_points,
            grant_id=g.id,
            remark="积分到期清空",
        )
    db.flush()
    return len(rows)


def adjust(db: Session, user_id: int, points: int, remark: str) -> CreditLedger:
    """运营人工调整（正加负减）。调用方必须同时写 audit_logs。"""
    if points == 0:
        raise ValueError("adjust points must not be zero")
    acct = _lock_account(db, user_id)
    if acct.available_points + points < 0:
        raise ValueError("调整后余额不能为负")
    acct.available_points += points
    if points > 0:
        acct.total_granted += points
        g = CreditGrant(
            space_id=0,
            user_id=user_id,
            source_type="gift",
            granted_points=points,
            remaining_points=points,
            granted_at=datetime.now(),
            expires_at=None,
            created_at=datetime.now(),
        )
        db.add(g)
        db.flush()
        row = _write_ledger(
            db,
            user_id=user_id,
            change_type="adjust",
            points=points,
            balance_after=acct.available_points,
            grant_id=g.id,
            remark=remark,
        )
    else:
        grants = _pick_grants(db, user_id, datetime.now())
        _deduct_from_grants(grants, -points)
        row = _write_ledger(
            db,
            user_id=user_id,
            change_type="adjust",
            points=points,
            balance_after=acct.available_points,
            remark=remark,
        )
    acct.version += 1
    db.flush()
    return row


# ---------------------------------------------------------------- 查询


def summary(db: Session, user_id: int, expiring_days: int = 30) -> dict[str, Any]:
    acct = get_account(db, user_id)
    now = datetime.now()
    by_source = dict(
        db.execute(
            select(CreditGrant.source_type, func.sum(CreditGrant.remaining_points))
            .where(
                CreditGrant.user_id == user_id,
                CreditGrant.remaining_points > 0,
                (CreditGrant.expires_at.is_(None)) | (CreditGrant.expires_at > now),
            )
            .group_by(CreditGrant.source_type)
        ).all()
    )
    expiring = list(
        db.execute(
            select(CreditGrant)
            .where(
                CreditGrant.user_id == user_id,
                CreditGrant.remaining_points > 0,
                CreditGrant.expires_at.is_not(None),
                CreditGrant.expires_at > now,
                CreditGrant.expires_at <= now + timedelta(days=expiring_days),
            )
            .order_by(CreditGrant.expires_at)
        ).scalars()
    )
    return {
        "available_points": acct.available_points,
        "frozen_points": acct.frozen_points,
        "total_granted": acct.total_granted,
        "total_consumed": acct.total_consumed,
        "by_source": {
            "gift": int(by_source.get("gift", 0) or 0),
            "subscribe": int(by_source.get("subscribe", 0) or 0),
            "purchase": int(by_source.get("purchase", 0) or 0),
        },
        "expiring_soon": [
            {
                "grant_id": g.id,
                "remaining_points": g.remaining_points,
                "expires_at": g.expires_at.isoformat() if g.expires_at else None,
                "source_type": g.source_type,
            }
            for g in expiring
        ],
    }


def list_transactions(
    db: Session,
    user_id: int,
    *,
    cursor: int | None = None,
    limit: int = 20,
    change_type: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
) -> dict[str, Any]:
    stmt = select(CreditLedger).where(CreditLedger.user_id == user_id)
    if change_type:
        stmt = stmt.where(CreditLedger.change_type == change_type)
    if created_from:
        stmt = stmt.where(CreditLedger.created_at >= created_from)
    if created_to:
        stmt = stmt.where(CreditLedger.created_at <= created_to)
    if cursor:
        stmt = stmt.where(CreditLedger.id < cursor)
    rows = list(db.execute(stmt.order_by(CreditLedger.id.desc()).limit(limit + 1)).scalars())
    has_more = len(rows) > limit
    rows = rows[:limit]
    return {
        "items": [
            {
                "id": r.id,
                "change_type": r.change_type,
                "points": r.points,
                "balance_after": r.balance_after,
                "order_id": r.order_id,
                "task_id": r.task_id,
                "project_type": r.project_type,
                "project_id": r.project_id,
                "remark": r.remark,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "next_cursor": rows[-1].id if (has_more and rows) else None,
    }


def check_invariants(db: Session, user_id: int) -> dict[str, Any]:
    """对账：账户余额 vs 批次汇总 vs 流水净额。差额非 0 即异常。"""
    acct = get_account(db, user_id)
    grants_sum = db.execute(
        select(func.coalesce(func.sum(CreditGrant.remaining_points), 0)).where(
            CreditGrant.user_id == user_id
        )
    ).scalar_one()
    ledger_net = db.execute(
        select(func.coalesce(func.sum(CreditLedger.points), 0)).where(
            CreditLedger.user_id == user_id
        )
    ).scalar_one()
    return {
        "user_id": user_id,
        "account_available": int(acct.available_points),
        "grants_remaining": int(grants_sum),
        "ledger_net": int(ledger_net),
        "diff_points": int(acct.available_points) - int(grants_sum),
        "ledger_diff": int(acct.available_points) - int(ledger_net),
        "ok": int(acct.available_points) == int(grants_sum) == int(ledger_net),
    }
