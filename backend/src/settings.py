import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from .postgres import Postgres
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    filename: Path | Postgres
    mode: str = "demo"
    model: str = "deepseek-flash"
    api_key: str = ""
    base_url: str | None = None
    port: int = 3030
    timeout_ms: int = 45000
    admin_token: str = ""
    stripe_key: str = ""
    webhook_key: str = ""
    web_port: int = 5173


def read_config(env: Mapping[str, str] | None = None) -> Config:
    if env is None:
        load_dotenv(PROJECT_ROOT / ".env", override=False, interpolate=False)
        env = os.environ
    key = env.get("DEEPSEEK_API_KEY", "").strip()
    mode = env.get("CHAT_MODE", "").strip() or "auto"
    if mode == "auto":
        mode = "dsh" if key else "demo"
    if mode not in {"demo", "dsh"}:
        raise ValueError("CHAT_MODE 须为 auto、demo 或 dsh。")
    if mode == "dsh" and not key:
        raise ValueError("CHAT_MODE=dsh 需要在 .env 配置 DEEPSEEK_API_KEY。")
    base_url = env.get("DEEPSEEK_BASE_URL", "").strip() or None
    if base_url:
        url = urlsplit(base_url)
        if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
            raise ValueError("DEEPSEEK_BASE_URL 须使用不含凭据的 HTTP(S) 地址。")
    port = int(env.get("API_PORT") or 3030)
    timeout_ms = int(env.get("DSH_TIMEOUT_MS") or 45000)
    if not (1 <= port <= 65535 and 1000 <= timeout_ms <= 120000):
        raise ValueError("API_PORT 或 DSH_TIMEOUT_MS 超出有效范围。")
    stripe_key = env.get("STRIPE_TEST_KEY", "").strip()
    webhook_key = env.get("STRIPE_WEBHOOK_SECRET", "").strip()
    if stripe_key and (not stripe_key.startswith("sk_test_") or not webhook_key.startswith("whsec_")
                       or not env.get("STORE_ADMIN_TOKEN", "").strip()):
        raise ValueError("Stripe 测试模式需要测试密钥、Webhook 签名密钥和管理口令。")
    location = PROJECT_ROOT / "backend" / "data" / "orders.sqlite"
    if env.get("STORE_POSTGRES_DSN"):
        if not env.get("STORE_ADMIN_TOKEN", "").strip():
            raise ValueError("PostgreSQL 模式需要 STORE_ADMIN_TOKEN。")
        location = Postgres(location.parent, env["STORE_POSTGRES_DSN"])
    return Config(
        stripe_key=stripe_key, webhook_key=webhook_key, web_port=int(env.get("WEB_PORT") or 5173),
        filename=location,
        mode=mode,
        model=env.get("DSH_MODEL", "").strip() or "deepseek-flash",
        api_key=key,
        base_url=base_url,
        port=port,
        timeout_ms=timeout_ms,
        admin_token=env.get("STORE_ADMIN_TOKEN", "").strip(),
    )


def runtime_environment() -> dict[str, str]:
    keys = {
        "PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "HOME", "USERPROFILE",
        "TMP", "TEMP", "TMPDIR", "LANG", "LC_ALL", "LOCALAPPDATA", "APPDATA",
    }
    return {key: value for key, value in os.environ.items() if key.upper() in keys}
