"""统一任务：创建（幂等 + 预扣积分）→ 提交渠道 → 轮询 → 结算或退回。

任务这条线要同时守住三件事：
1. 用户点两次不能生成两个任务、扣两次积分——靠 idempotency_key；
2. 渠道还没接单就先扣积分，用户会炸——所以先冻结、提交成功后才算真正开始；
3. 渠道失败、超时、取消都必须把冻结的积分退回去，不能让用户为一次失败调用买单。

任务状态用英文是数据库和前端契约的一部分，函数体里的变量按团队规范用拼音。
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.config_store import get_config_int
from app.core.errors import (
    PRECONDITION_FAILED,
    TASK_CANCELED,
    TASK_NOT_FOUND,
    AppError,
    param_error,
)
from app.core.ids import gen_task_no
from app.models.entities import Asset, ModelProvider, Task, TaskEvent, User
from app.modules.credits import service as credits
from app.modules.credits.pricing import calc_points
from app.modules.gateway import service as gateway
from app.modules.registry import service as registry

TERMINAL = {"succeeded", "failed", "canceled", "timeout"}


def _event(db: Session, RenWuId: int, ShiJian: str, XiangQing: dict[str, Any] | None = None) -> None:
    db.add(TaskEvent(task_id=RenWuId, event=ShiJian, detail=XiangQing, created_at=datetime.now()))


def _dispatch_project_hooks(
    db: Session,
    RenWu: Task,
    *,
    ChengGong: bool,
    SuCaiLieBiao: list[dict[str, Any]] | None = None,
) -> None:
    """把任务终态回调给所属业务（一键成片 / 转绘），成功回写版本、失败回写分镜状态。"""
    if RenWu.project_type == "drama":
        from app.modules.drama import service as drama_service

        if ChengGong:
            drama_service.on_task_succeeded(db, RenWu, SuCaiLieBiao or [])
        else:
            drama_service.on_task_failed(db, RenWu)
    elif RenWu.project_type == "redraw":
        from app.modules.redraw import service as redraw_service

        if ChengGong:
            redraw_service.on_task_succeeded(db, RenWu, SuCaiLieBiao or [])
        else:
            redraw_service.on_task_failed(db, RenWu)


def estimate(db: Session, model_key: str, params: dict[str, Any]):
    MoXing = registry.get_model_by_key(db, model_key)
    JiaGe = registry.get_pricing(db, MoXing.id)
    JiFenMingXi = calc_points(
        unit_points=JiaGe.unit_points,
        formula=JiaGe.formula,
        params=params,
        min_points=JiaGe.min_points,
        max_points=JiaGe.max_points,
        rounding=JiaGe.rounding,
    )
    return MoXing, JiaGe, JiFenMingXi


def create_task(
    db: Session,
    *,
    user: User,
    biz_type: str,
    model_key: str,
    params: dict[str, Any],
    idempotency_key: str | None = None,
    project_type: str | None = None,
    project_id: int | None = None,
    timeout_minutes: int | None = None,
) -> tuple[Task, bool]:
    """返回 (task, created)。同一个 idempotency_key 重复提交时，原样返回第一次的任务。"""
    YongHuId = user.id
    if idempotency_key:
        YiYouRenWu = db.execute(
            select(Task).where(
                Task.user_id == YongHuId, Task.idempotency_key == idempotency_key
            )
        ).scalar_one_or_none()
        if YiYouRenWu is not None:
            return YiYouRenWu, False

    MoXing, JiaGe, JiFenMingXi = estimate(db, model_key, params)

    # 并发上限按业务类型分开算：视频任务重、图像任务轻，不能共用一个阈值。
    BingFaXianZhiJian = f"user_max_concurrent_{biz_type}"
    MoRenBingFa = (
        settings.user_max_concurrent_video
        if biz_type == "video"
        else settings.user_max_concurrent_image
    )
    BingFaShangXian = get_config_int(db, BingFaXianZhiJian, MoRenBingFa)
    YunXingZhongShu = db.execute(
        select(func.count())
        .select_from(Task)
        .where(
            Task.user_id == YongHuId,
            Task.biz_type == biz_type,
            Task.status.in_(["pending", "running"]),
        )
    ).scalar_one()
    if YunXingZhongShu >= BingFaShangXian:
        raise AppError(
            PRECONDITION_FAILED,
            f"同时进行的{biz_type}任务已达上限（{BingFaShangXian}），请稍后再试",
            http_status=429,
            data={"limit": BingFaShangXian, "running": int(YunXingZhongShu)},
        )

    timeout_minutes = timeout_minutes or (
        settings.video_task_timeout_min if biz_type == "video" else settings.image_task_timeout_min
    )
    DangQianShiJian = datetime.now()
    RenWu = Task(
        task_no=gen_task_no(),
        space_id=0,
        user_id=YongHuId,
        biz_type=biz_type,
        project_type=project_type,
        project_id=project_id,
        capability=MoXing.capability,
        model_id=MoXing.id,
        params=params,
        status="pending",
        estimated_points=JiFenMingXi.points,
        idempotency_key=idempotency_key,
        created_at=DangQianShiJian,
        updated_at=DangQianShiJian,
    )
    db.add(RenWu)
    try:
        db.flush()
    except IntegrityError:
        # 同一幂等键并发提交：唯一索引兜底，输的那个回滚后把赢家创建的任务读出来返回。
        db.rollback()
        if idempotency_key:
            YiYouRenWu = db.execute(
                select(Task).where(
                    Task.user_id == YongHuId, Task.idempotency_key == idempotency_key
                )
            ).scalar_one_or_none()
            if YiYouRenWu is not None:
                return YiYouRenWu, False
        raise

    # 先冻结积分，余额不够就直接拒绝，不把请求发给供应商；冻结记录要跟着任务走，后面结算/退回都靠它。
    DongJieJiLu = credits.freeze(
        db,
        YongHuId,
        RenWu.id,
        JiFenMingXi.points,
        expires_at=DangQianShiJian + timedelta(minutes=timeout_minutes),
        project_type=project_type,
        project_id=project_id,
        remark=f"任务预扣 {RenWu.task_no}",
    )
    RenWu.freeze_id = DongJieJiLu.id if DongJieJiLu else None
    _event(
        db,
        RenWu.id,
        "submitted",
        {"estimated_points": JiFenMingXi.points, "model": MoXing.model_key},
    )
    db.commit()

    # 先提交事务再调渠道：不能拿着数据库行锁去等外部网络，供应商慢的时候会把整条任务线堵死。
    try:
        WangGuanTiJiao = gateway.submit(db, MoXing, params)
    except AppError as exc:
        _fail_task(db, RenWu, exc.code, exc.message)
        raise
    except Exception as exc:  # noqa: BLE001
        _fail_task(db, RenWu, 50001, f"供应商调用失败：{exc}")
        raise AppError(50001, "供应商调用失败", http_status=502) from exc

    RenWu.channel_id = WangGuanTiJiao.channel_id
    RenWu.provider_id = WangGuanTiJiao.provider_id
    RenWu.provider_task_id = WangGuanTiJiao.provider_task_id
    RenWu.status = "running"
    RenWu.started_at = datetime.now()
    RenWu.updated_at = datetime.now()
    _event(
        db,
        RenWu.id,
        "polled",
        {
            "provider_task_id": WangGuanTiJiao.provider_task_id,
            "channel_id": WangGuanTiJiao.channel_id,
        },
    )
    db.commit()
    db.refresh(RenWu)

    # 线程/队列投递失败不影响任务本身；Beat 的 scan_running_tasks 会扫到 running 任务再兜底。
    try:
        from app.core.task_runner import dispatch_task_poll

        dispatch_task_poll(RenWu.id)
    except Exception:  # noqa: BLE001
        pass
    return RenWu, True


def _provider_key(db: Session, RenWu: Task) -> str:
    GongYingShang = db.get(ModelProvider, RenWu.provider_id) if RenWu.provider_id else None
    return GongYingShang.provider_key if GongYingShang else "mock"


def _fail_task(db: Session, RenWu: Task, CuoWuMa: int | str, CuoWuXinXi: str) -> None:
    RenWu.status = "failed"
    RenWu.error_code = str(CuoWuMa)
    RenWu.error_msg = CuoWuXinXi[:512]
    RenWu.finished_at = datetime.now()
    RenWu.updated_at = RenWu.finished_at
    credits.release(
        db,
        RenWu.id,
        reason="任务失败，积分已退回",
        project_type=RenWu.project_type,
        project_id=RenWu.project_id,
    )
    _dispatch_project_hooks(db, RenWu, ChengGong=False)
    _event(db, RenWu.id, "refunded", {"error_code": str(CuoWuMa), "message": CuoWuXinXi})
    db.commit()


def _succeed_task(db: Session, RenWu: Task, WangGuanJieGuo) -> None:
    ShiJiJiFen = int(WangGuanJieGuo.usage.get("points", RenWu.estimated_points) or 0)
    ShiJiJiFen = max(0, min(ShiJiJiFen, RenWu.estimated_points))
    credits.settle(
        db,
        RenWu.id,
        ShiJiJiFen,
        project_type=RenWu.project_type,
        project_id=RenWu.project_id,
        remark=f"任务消耗 {RenWu.task_no}",
    )
    DangQianShiJian = datetime.now()
    SuCaiLieBiao = []
    for SuCaiXiang in WangGuanJieGuo.assets:
        SuCai = Asset(
            space_id=0,
            user_id=RenWu.user_id,
            source="generated",
            asset_type=SuCaiXiang.get("asset_type", "image"),
            task_id=RenWu.id,
            url=SuCaiXiang["url"],
            thumbnail_url=SuCaiXiang.get("thumbnail_url"),
            duration_ms=SuCaiXiang.get("duration_ms"),
            prompt=(RenWu.params or {}).get("prompt"),
            model_id=RenWu.model_id,
            params=RenWu.params,
            created_at=DangQianShiJian,
            updated_at=DangQianShiJian,
        )
        db.add(SuCai)
        db.flush()
        SuCaiLieBiao.append(
            {
                "id": SuCai.id,
                "url": SuCai.url,
                "thumbnail_url": SuCai.thumbnail_url,
                "asset_type": SuCai.asset_type,
                "duration_ms": SuCai.duration_ms,
            }
        )

    RenWu.actual_points = ShiJiJiFen
    RenWu.status = "succeeded"
    RenWu.result = {"assets": SuCaiLieBiao}
    RenWu.finished_at = DangQianShiJian
    RenWu.updated_at = DangQianShiJian
    _dispatch_project_hooks(db, RenWu, ChengGong=True, SuCaiLieBiao=SuCaiLieBiao)
    _event(
        db,
        RenWu.id,
        "succeeded",
        {"actual_points": ShiJiJiFen, "assets": len(SuCaiLieBiao)},
    )
    db.commit()


def poll_once(db: Session, task_id: int) -> Task:
    """轮询一次渠道状态；到终态时结算或退回积分。重复轮询同一终态不会重复结算。"""
    RenWu = (
        db.execute(select(Task).where(Task.id == task_id).with_for_update())
        .scalar_one_or_none()
    )
    if RenWu is None:
        raise AppError(TASK_NOT_FOUND, "任务不存在", http_status=404)
    if RenWu.status in TERMINAL:
        return RenWu

    if RenWu.provider_task_id is None:
        # 渠道还没接单就断了，任务不可能再成功；直接失败并退款。
        _fail_task(db, RenWu, 50001, "任务未成功提交")
        return RenWu

    # 轮询渠道是外部网络调用，先把任务行锁放掉：供应商慢的时候不能让取消/结算干等。
    GongYingShangJian = _provider_key(db, RenWu)
    GongYingRenWuHao = RenWu.provider_task_id
    db.commit()

    WangGuanJieGuo = gateway.poll(GongYingShangJian, GongYingRenWuHao)

    # 轮询期间任务可能已经被别的请求取消或结算，重新加锁后再看一次状态。
    RenWu = (
        db.execute(select(Task).where(Task.id == task_id).with_for_update())
        .scalar_one_or_none()
    )
    if RenWu is None:
        raise AppError(TASK_NOT_FOUND, "任务不存在", http_status=404)
    if RenWu.status in TERMINAL:
        return RenWu

    if WangGuanJieGuo.status == "running":
        RenWu.updated_at = datetime.now()
        db.commit()
        return RenWu
    if WangGuanJieGuo.status == "succeeded":
        _succeed_task(db, RenWu, WangGuanJieGuo)
        return RenWu

    CuoWuMa = WangGuanJieGuo.error_code or "PROVIDER_FAILED"
    CuoWuXinXi = WangGuanJieGuo.error_msg or "供应商返回失败"
    _fail_task(db, RenWu, CuoWuMa, CuoWuXinXi)
    return RenWu


def _timeout_task(db: Session, RenWu: Task) -> None:
    """超时收尾：先尽量取消渠道侧任务，再置终态、退积分、通知所属业务。"""
    if RenWu.provider_task_id:
        try:
            gateway.cancel(_provider_key(db, RenWu), RenWu.provider_task_id)
        except Exception:  # noqa: BLE001 渠道取消失败不影响本地退款
            pass
    DangQianShiJian = datetime.now()
    RenWu.status = "timeout"
    RenWu.error_code = "TASK_TIMEOUT"
    RenWu.error_msg = "任务超时"
    RenWu.finished_at = DangQianShiJian
    RenWu.updated_at = DangQianShiJian
    credits.release(
        db,
        RenWu.id,
        reason="任务超时，积分已退回",
        project_type=RenWu.project_type,
        project_id=RenWu.project_id,
    )
    _dispatch_project_hooks(db, RenWu, ChengGong=False)
    _event(db, RenWu.id, "refunded", {"reason": "timeout"})
    db.commit()


def run_to_completion(
    task_id: int, *, interval: float = 2.0, max_seconds: float = 1800.0
) -> dict[str, Any]:
    """Worker 入口：一直轮询到终态或超时。"""
    from app.core.db import session_scope

    JieZhiShiJian = time.time() + max_seconds
    while True:
        with session_scope() as db:
            RenWu = poll_once(db, task_id)
            RenWuZhuangTai = RenWu.status
            RenWuHao = RenWu.task_no
        if RenWuZhuangTai in TERMINAL:
            return {"task_no": RenWuHao, "status": RenWuZhuangTai}
        if time.time() > JieZhiShiJian:
            with session_scope() as db:
                RenWu = (
                    db.execute(select(Task).where(Task.id == task_id).with_for_update())
                    .scalar_one_or_none()
                )
                if RenWu is None:
                    return {"task_no": RenWuHao, "status": "missing"}
                if RenWu.status not in TERMINAL:
                    _timeout_task(db, RenWu)
                return {"task_no": RenWuHao, "status": RenWu.status}
        time.sleep(interval)


def cancel_task(db: Session, user: User, task_no: str) -> Task:
    RenWu = db.execute(
        select(Task).where(Task.task_no == task_no, Task.user_id == user.id).with_for_update()
    ).scalar_one_or_none()
    if RenWu is None:
        raise AppError(TASK_NOT_FOUND, "任务不存在", http_status=404)
    if RenWu.status in TERMINAL:
        raise AppError(TASK_CANCELED, f"任务已结束（{RenWu.status}）", http_status=409)

    if RenWu.provider_task_id:
        gateway.cancel(_provider_key(db, RenWu), RenWu.provider_task_id)
    RenWu.status = "canceled"
    RenWu.finished_at = datetime.now()
    RenWu.updated_at = RenWu.finished_at
    credits.release(
        db,
        RenWu.id,
        reason="任务取消，积分已退回",
        project_type=RenWu.project_type,
        project_id=RenWu.project_id,
    )
    _event(db, RenWu.id, "refunded", {"reason": "canceled"})
    db.commit()
    return RenWu


def get_task(db: Session, user: User, task_no: str) -> Task:
    RenWu = db.execute(
        select(Task).where(Task.task_no == task_no, Task.user_id == user.id)
    ).scalar_one_or_none()
    if RenWu is None:
        raise AppError(TASK_NOT_FOUND, "任务不存在", http_status=404)
    return RenWu


def task_to_dict(RenWu: Task) -> dict[str, Any]:
    # 对外字段继续用英文，前端统一按 task_no/status/result 取。
    return {
        "task_no": RenWu.task_no,
        "status": RenWu.status,
        "biz_type": RenWu.biz_type,
        "capability": RenWu.capability,
        "estimated_points": RenWu.estimated_points,
        "actual_points": RenWu.actual_points,
        "result": RenWu.result,
        "error": (
            {"code": RenWu.error_code, "message": RenWu.error_msg}
            if RenWu.error_code
            else None
        ),
        "created_at": RenWu.created_at.isoformat() if RenWu.created_at else None,
        "finished_at": RenWu.finished_at.isoformat() if RenWu.finished_at else None,
    }


def list_tasks(
    db: Session, user: User, *, biz_type: str | None = None, cursor: int | None = None, limit: int = 20
) -> dict[str, Any]:
    YuJu = select(Task).where(Task.user_id == user.id, Task.deleted_at.is_(None))
    if biz_type:
        YuJu = YuJu.where(Task.biz_type == biz_type)
    if cursor:
        YuJu = YuJu.where(Task.id < cursor)
    RenWuLieBiao = list(db.execute(YuJu.order_by(Task.id.desc()).limit(limit + 1)).scalars())
    ShiFouYouGengDuo = len(RenWuLieBiao) > limit
    RenWuLieBiao = RenWuLieBiao[:limit]
    return {
        "items": [task_to_dict(t) for t in RenWuLieBiao],
        "next_cursor": RenWuLieBiao[-1].id if (ShiFouYouGengDuo and RenWuLieBiao) else None,
    }


def validate_generate_params(params: dict[str, Any]) -> dict[str, Any]:
    if not str(params.get("prompt") or "").strip():
        raise param_error("提示词不能为空")
    return params
