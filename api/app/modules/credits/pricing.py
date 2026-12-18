"""积分计价：把模型单价、数量、维度和加项合成这一单最终要扣的积分。

这里只算数，不查库、不扣积分，也不管余额够不够。调用方拿到 JiFen 后再去冻结/结算。

算法本身不复杂，麻烦的是业务约定：
- 基础价 = 单价 × 数量 × 数量倍率 × 各维度系数的连乘；
- 维度没传，说明这一单不涉及该维度，按 1.0 处理，不能当成 0，否则基础价会被算没；
- 维度传了但系数表里没有，宁可报 44002 让运营补价，也不能静默按 1.0 算，避免少收或多收；
- 加项按「从第 N 个单位起，每个单位加 U 分」算。seed 里图像模型 from=0、视频模型 from=1，
  这两种写法在业务上都表示“每个单位都加价”，所以这里统一成 max(N, 1) 处理；
- 默认向上取整。积分是整数，平台宁可多收 1 分，也不要因为四舍五入倒贴。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from app.core.errors import PARAM_OUT_OF_CAPABILITY, AppError


@dataclass
class PriceBreakdown:
    points: int
    raw: float
    unit_points: int
    quantity: float
    quantity_scale: float
    factors: dict[str, float] = field(default_factory=dict)
    addons: dict[str, int] = field(default_factory=dict)
    clamped: bool = False

    def to_dict(self) -> dict[str, Any]:
        # 对外字段继续用英文，前端和接口契约都按这套 key 取数。
        return {
            "points": self.points,
            "raw": round(self.raw, 4),
            "unit_points": self.unit_points,
            "quantity": self.quantity,
            "quantity_scale": self.quantity_scale,
            "factors": self.factors,
            "addons": self.addons,
            "clamped": self.clamped,
        }


def _to_float(ShuZhi: Any, MoRenZhi: float = 0.0) -> float:
    if ShuZhi is None or ShuZhi == "":
        return MoRenZhi
    if isinstance(ShuZhi, bool):
        return 1.0 if ShuZhi else 0.0
    try:
        return float(ShuZhi)
    except (TypeError, ValueError) as exc:
        raise AppError(
            PARAM_OUT_OF_CAPABILITY, f"参数 {ShuZhi!r} 不是数字", http_status=400
        ) from exc


def _norm(ShuZhi: Any) -> str:
    """把维度取值转成系数表的 key：bool 转 true/false，整数浮点去掉尾巴的 .0。"""
    if isinstance(ShuZhi, bool):
        return "true" if ShuZhi else "false"
    if isinstance(ShuZhi, float) and ShuZhi.is_integer():
        return str(int(ShuZhi))
    return str(ShuZhi)


def _round(YuanShiFen: float, QuZhengFangShi: str) -> int:
    if QuZhengFangShi == "floor":
        return int(math.floor(YuanShiFen))
    if QuZhengFangShi == "round":
        return int(round(YuanShiFen))
    return int(math.ceil(YuanShiFen))


def calc_points(
    *,
    unit_points: int,
    formula: dict[str, Any] | None,
    params: dict[str, Any],
    min_points: int = 1,
    max_points: int | None = None,
    rounding: str = "ceil",
) -> PriceBreakdown:
    # 入参名保持英文是给调用方用的；函数体里换成拼音，方便业务同学读。
    GongShi = formula or {}
    CanShu = params
    DanWeiJiFen = unit_points
    ZuiDiFen = min_points
    ZuiGaoFen = max_points
    QuZheng = rounding

    ShuLiangMing = GongShi.get("quantity")
    ShuLiang = _to_float(CanShu.get(ShuLiangMing), 1.0) if ShuLiangMing else 1.0
    if ShuLiang < 0:
        raise AppError(PARAM_OUT_OF_CAPABILITY, f"{ShuLiangMing} 不能为负", http_status=400)
    BeiShu = _to_float(GongShi.get("quantity_scale"), 1.0) or 1.0

    YiYongXiShu: dict[str, float] = {}
    ChengShu = 1.0
    for WeiDu, XiShuBiao in (GongShi.get("factors") or {}).items():
        if WeiDu not in CanShu or CanShu[WeiDu] is None:
            continue
        QuZhi = _norm(CanShu[WeiDu])
        if QuZhi not in XiShuBiao:
            raise AppError(
                PARAM_OUT_OF_CAPABILITY,
                f"模型不支持 {WeiDu}={QuZhi}",
                http_status=400,
                data={"dimension": WeiDu, "value": QuZhi, "allowed": list(XiShuBiao.keys())},
            )
        XiShu = _to_float(XiShuBiao[QuZhi], 1.0)
        YiYongXiShu[WeiDu] = XiShu
        ChengShu *= XiShu

    JiChuFen = DanWeiJiFen * ShuLiang * BeiShu * ChengShu

    YiYongJiaXiang: dict[str, int] = {}
    JiaXiangHeJi = 0
    for WeiDu, JiaXiangGuiZe in (GongShi.get("addons") or {}).items():
        if WeiDu not in CanShu or CanShu[WeiDu] is None:
            continue
        ShuZhi = int(_to_float(CanShu[WeiDu]))
        QiShiDanWei = int(JiaXiangGuiZe.get("from", 0) or 0)
        DanWeiJiaFen = int(JiaXiangGuiZe.get("unit_points", 0) or 0)
        JiFeiDanWeiShu = max(0, ShuZhi - max(QiShiDanWei, 1) + 1)
        JiaXiangFen = JiFeiDanWeiShu * DanWeiJiaFen
        if JiaXiangFen:
            YiYongJiaXiang[WeiDu] = JiaXiangFen
            JiaXiangHeJi += JiaXiangFen

    YuanShiFen = JiChuFen + JiaXiangHeJi
    JiFen = _round(YuanShiFen, QuZheng)
    YiJieDuan = False
    if JiFen < ZuiDiFen:
        JiFen, YiJieDuan = ZuiDiFen, True
    if ZuiGaoFen is not None and JiFen > ZuiGaoFen:
        JiFen, YiJieDuan = ZuiGaoFen, True

    return PriceBreakdown(
        points=JiFen,
        raw=YuanShiFen,
        unit_points=DanWeiJiFen,
        quantity=ShuLiang,
        quantity_scale=BeiShu,
        factors=YiYongXiShu,
        addons=YiYongJiaXiang,
        clamped=YiJieDuan,
    )
