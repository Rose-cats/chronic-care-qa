"""Backend configuration loaded explicitly by the split deployment commands."""
import os
from pathlib import Path

ENV_FILE = Path(__file__).with_name(".env")


def load_env(required):
    if ENV_FILE.is_file():
        for number, raw_line in enumerate(ENV_FILE.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            key, separator, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if not separator or not key.isascii() or not key.isidentifier():
                raise ValueError(f".env 第 {number} 行应使用 KEY=value 格式。")
            if len(value) >= 2 and value[0] in ("'", '"') and value[-1] == value[0]:
                value = value[1:-1]
            os.environ.setdefault(key, value)
    missing = [key for key in required if not os.getenv(key, "").strip()]
    if missing:
        raise ValueError("请在 .env 中配置 " + "、".join(missing))
