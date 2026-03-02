"""프로젝트 부트스트랩: 어디서든 스킬 스크립트가 동작하도록 경로/환경 설정.

Usage (각 run.py 최상단):
    import os, sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    from core.bootstrap import bootstrap
    bootstrap()
"""

import os
import sys
from pathlib import Path

_bootstrapped = False


def _find_project_root() -> Path:
    """pyproject.toml 또는 .env가 있는 프로젝트 루트를 탐색."""
    # 1) 스크립트 기준으로 plugins/crypto-trading/ → 프로젝트 루트
    plugin_root = Path(__file__).resolve().parent.parent  # core/ → plugins/crypto-trading/
    project_root = plugin_root.parent.parent              # plugins/ → auto-btc/

    if (project_root / "pyproject.toml").exists():
        return project_root

    # 2) 환경변수로 명시된 경우
    env_root = os.environ.get("AUTO_BTC_ROOT")
    if env_root:
        p = Path(env_root)
        if p.exists():
            return p

    # 3) CWD에서 위로 탐색
    cwd = Path.cwd()
    for parent in [cwd, *cwd.parents]:
        if (parent / "pyproject.toml").exists() and (parent / "plugins" / "crypto-trading").exists():
            return parent

    # fallback: 스크립트 기준 경로
    return project_root


def bootstrap() -> Path:
    """프로젝트 루트를 찾고, .env 로드 및 PYTHONPATH 설정.

    Returns:
        프로젝트 루트 Path
    """
    global _bootstrapped
    if _bootstrapped:
        return Path(os.environ["AUTO_BTC_ROOT"])

    project_root = _find_project_root()
    plugin_root = project_root / "plugins" / "crypto-trading"

    # PYTHONPATH에 plugin root 추가 (core 모듈 임포트용)
    plugin_str = str(plugin_root)
    if plugin_str not in sys.path:
        sys.path.insert(0, plugin_str)

    # 환경변수에 프로젝트 루트 저장
    os.environ["AUTO_BTC_ROOT"] = str(project_root)

    # .env 로드 (프로젝트 루트 기준)
    env_file = project_root / ".env"
    if env_file.exists():
        os.environ["AUTO_BTC_ENV_FILE"] = str(env_file)
        from dotenv import load_dotenv
        load_dotenv(env_file, override=False)

    _bootstrapped = True
    return project_root
