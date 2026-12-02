"""One-shot schema setup for production (run as a Kubernetes Job / compose init service)."""
import asyncio

from . import models  # noqa: F401
from .db import create_all, get_engine


async def main() -> None:
    await create_all()
    await get_engine().dispose()
    print("schema ready")


if __name__ == "__main__":
    asyncio.run(main())
