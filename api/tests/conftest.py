"""测试夹具。测试直接连开发库（MySQL + Redis 必须在跑）。"""

from __future__ import annotations

import os

# 必须在导入 app 之前设置：测试自己驱动轮询，不投递 Celery / 线程
os.environ["TASK_RUNNER"] = "none"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)
