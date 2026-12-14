import argparse
from pathlib import Path

import uvicorn

from .src.settings import read_config


def main() -> None:
    parser = argparse.ArgumentParser(description="启动 DSH 订单助手 Python API")
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()
    config = read_config()
    uvicorn.run(
        "backend.src.app:create_app",
        factory=True,
        host="127.0.0.1",
        port=config.port,
        reload=args.reload,
        reload_dirs=[str(Path(__file__).parent / "src")] if args.reload else None,
    )


if __name__ == "__main__":
    main()
