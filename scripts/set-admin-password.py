"""设置运营后台账号密码（bcrypt）。

用法：
    E:\\project\\api\\.venv\\Scripts\\python.exe E:\\project\\scripts\\set-admin-password.py admin '你的密码'

seed.sql 里的 password_hash 是占位值，上线前必须用这个脚本改成真实密码。
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))

from sqlalchemy import select  # noqa: E402

from app.core.db import session_scope  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.entities import AdminUser  # noqa: E402


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    username, password = sys.argv[1], sys.argv[2]
    if len(password) < 8:
        print("密码至少 8 位")
        return 2

    with session_scope() as db:
        admin = db.execute(
            select(AdminUser).where(AdminUser.username == username)
        ).scalar_one_or_none()
        if admin is None:
            print(f"后台账号不存在：{username}")
            return 1
        admin.password_hash = hash_password(password)
        admin.updated_at = datetime.now()
        print(f"已更新 {username} 的密码")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
