"""Runtime settings: environment variables, optionally from a .env file (real env vars win)."""
import os
from dataclasses import dataclass
from pathlib import Path

LOCAL_HOSTS = frozenset({"127.0.0.1", "localhost"})


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text("utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _flag(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    return default if v in (None, "") else v.strip().lower() in ("1", "true", "yes", "on")


@dataclass
class Settings:
    host: str
    port: int
    data_dir: Path
    open_browser: bool
    max_upload_mb: int
    allowed_hosts: frozenset[str]  # "*" in the set means any Host/Origin is accepted

    @classmethod
    def from_env(cls, root: Path) -> "Settings":
        hosts = os.environ.get("ALLOWED_HOSTS", "")
        return cls(
            host=os.environ.get("HOST") or "127.0.0.1",
            port=int(os.environ.get("PORT") or 5000),
            data_dir=Path(os.environ.get("DATA_DIR") or root / "data"),
            open_browser=_flag("OPEN_BROWSER", True),
            max_upload_mb=int(os.environ.get("MAX_UPLOAD_MB") or 40),
            allowed_hosts=frozenset(h.strip().lower() for h in hosts.split(",") if h.strip()) or LOCAL_HOSTS,
        )
