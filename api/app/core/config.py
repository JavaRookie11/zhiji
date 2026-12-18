"""全局配置。全部走环境变量 / .env，方便 dev 与部署环境切换。"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 项目根目录（E:\project），用于定位 db/schema.sql 等共享文件
PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 基础
    env: str = "dev"
    debug: bool = True
    api_prefix: str = "/api/v1"

    # 数据库 / 缓存 / 队列
    database_url: str = "mysql+pymysql://root:@127.0.0.1:3306/aidrama?charset=utf8mb4"
    redis_url: str = "redis://127.0.0.1:6379/0"
    celery_broker_url: str = "redis://127.0.0.1:6379/1"
    celery_result_backend: str = "redis://127.0.0.1:6379/2"

    # 鉴权
    jwt_secret: str = "dev-secret-change-me"
    jwt_alg: str = "HS256"
    access_token_expire_minutes: int = 120
    refresh_token_expire_days: int = 30

    # 外部通道：mock | real
    sms_provider: str = "mock"
    payment_provider: str = "mock"
    gateway_provider: str = "mock"

    # 任务执行器：celery（部署）| thread（本地开发，不起 worker 也能跑通）
    task_runner: str = "celery"

    # mock 通道行为
    mock_task_seconds: int = 4
    mock_sms_code: str = "123456"

    # 真实凭证（real 模式才用）
    wechat_app_id: str = ""
    wechat_mch_id: str = ""
    wechat_serial_no: str = ""
    wechat_private_key_path: str = ""
    wechat_api_v3_key: str = ""
    wechat_notify_url: str = ""
    alipay_app_id: str = ""
    alipay_private_key_path: str = ""
    alipay_public_key_path: str = ""
    alipay_notify_url: str = ""
    sms_access_key_id: str = ""
    sms_access_key_secret: str = ""
    sms_sign_name: str = ""

    # 业务默认值（与 system_configs 保持一致，DB 缺配置时兜底）
    order_expire_minutes: int = 15
    subscribe_points_valid_days: int = 31
    purchase_points_valid_days: int = 365
    user_max_concurrent_video: int = 3
    user_max_concurrent_image: int = 5
    video_task_timeout_min: int = 30
    image_task_timeout_min: int = 10

    @property
    def is_mock_payment(self) -> bool:
        return self.payment_provider.lower() == "mock"

    @property
    def is_mock_sms(self) -> bool:
        return self.sms_provider.lower() == "mock"

    @property
    def is_mock_gateway(self) -> bool:
        return self.gateway_provider.lower() == "mock"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
