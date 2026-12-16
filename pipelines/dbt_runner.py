"""Gọi dbt (venv riêng .venv-dbt) với cấu hình lấy từ .env.

    python -m pipelines.dbt_runner build
    python -m pipelines.dbt_runner source freshness

Script scripts/dbt.ps1 gọi module này, nên chạy tay chỉ cần: .\\scripts\\dbt.ps1 build
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys

from pipelines.config import PROJECT_ROOT, get_settings

log = logging.getLogger("airwatch.dbt")

DBT_PROJECT_DIR = PROJECT_ROOT / "dbt" / "airwatch"


class DbtError(RuntimeError):
    pass


def dbt_executable() -> str:
    configured = get_settings().dbt_executable
    if configured:
        return configured
    for candidate in (
        PROJECT_ROOT / ".venv-dbt" / "Scripts" / "dbt.exe",  # Windows
        PROJECT_ROOT / ".venv-dbt" / "bin" / "dbt",  # Linux / Docker
    ):
        if candidate.exists():
            return str(candidate)
    found = shutil.which("dbt")
    if not found:
        raise DbtError("Không tìm thấy dbt: cài vào .venv-dbt (requirements-dbt.txt) "
                       "hoặc đặt DBT_EXECUTABLE trong .env")
    return found


def run_dbt(args: list[str], check: bool = True) -> int:
    """Chạy một lệnh dbt; output in thẳng ra stdout. check=True thì lỗi -> DbtError."""
    cmd = [
        dbt_executable(),
        *args,
        "--project-dir", str(DBT_PROJECT_DIR),
        "--profiles-dir", str(DBT_PROJECT_DIR),
    ]
    # PYTHONUTF8: trên Windows dbt đọc file theo cp1252 và lỗi với chú thích tiếng Việt
    env = {**os.environ, **get_settings().dbt_env(), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    log.info("dbt %s", " ".join(args))
    code = subprocess.run(cmd, env=env, cwd=DBT_PROJECT_DIR).returncode
    if check and code != 0:
        raise DbtError(f"dbt {' '.join(args)} lỗi (exit {code})")
    return code


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    sys.exit(run_dbt(sys.argv[1:], check=False))


if __name__ == "__main__":
    main()
