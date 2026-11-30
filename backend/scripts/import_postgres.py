"""Move an existing PostgreSQL 0008 database to an empty, migrated MySQL database."""

import asyncio
import json
import os

from sqlalchemy import URL, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.accounts import models as account_models  # noqa: F401
from app.agent import models as agent_models  # noqa: F401
from app.core.config import get_settings
from app.core.db import Base
from app.readings import models as reading_models  # noqa: F401


async def transfer(source_url: URL, target_url: URL) -> dict[str, int]:
    if source_url.drivername != "postgresql+psycopg" or target_url.drivername != "mysql+asyncmy":
        raise SystemExit("源库必须使用 postgresql+psycopg，目标库必须使用 mysql+asyncmy。")
    legacy = create_async_engine(
        source_url, isolation_level="REPEATABLE READ", hide_parameters=True
    )
    mysql = create_async_engine(target_url, hide_parameters=True)
    counts: dict[str, int] = {}
    try:
        async with legacy.begin() as source, mysql.begin() as target:
            await source.execute(text("SET TRANSACTION READ ONLY"))
            if await source.scalar(text("SELECT version_num FROM alembic_version")) != "0008":
                raise SystemExit("请先用旧版迁移将 PostgreSQL 升级到 0008。")

            for table in Base.metadata.sorted_tables:
                if await target.scalar(select(func.count()).select_from(table)):
                    raise SystemExit("目标必须是空数据库。请在启动 API 前完成导入。")

            quote = source.dialect.identifier_preparer.quote
            for table in Base.metadata.sorted_tables:
                name = quote(table.name)
                columns = [column.name for column in table.columns if column.computed is None]
                projection = ", ".join(
                    "CAST(embedding AS text) AS embedding"
                    if table.name == "knowledge_chunks" and column == "embedding"
                    else quote(column)
                    for column in columns
                )
                async with source.stream(text(f"SELECT {projection} FROM {name}")) as rows:
                    async for batch in rows.mappings().partitions(250):
                        records = [dict(row) for row in batch]
                        if table.name == "knowledge_chunks":
                            for record in records:
                                if record["embedding"] is not None:
                                    record["embedding"] = json.loads(record["embedding"])
                        await target.execute(table.insert(), records)

                expected = await source.scalar(text(f"SELECT count(*) FROM {name}"))
                copied = await target.scalar(select(func.count()).select_from(table))
                if expected != copied:
                    raise SystemExit(f"{table.name} 的源库和目标库行数不一致，导入已回滚。")
                counts[table.name] = copied
    finally:
        await legacy.dispose()
        await mysql.dispose()
    return counts


def legacy_url() -> URL:
    if url := os.environ.get("LEGACY_DATABASE_URL"):
        return make_url(url)
    if password := os.environ.get("POSTGRES_PASSWORD"):
        return URL.create(
            "postgresql+psycopg", username="xuanji", password=password, host="db", database="xuanji"
        )
    raise SystemExit("请配置 LEGACY_DATABASE_URL 或旧 Docker Compose 的 POSTGRES_PASSWORD。")


if __name__ == "__main__":
    imported = asyncio.run(transfer(legacy_url(), make_url(get_settings().database_url)))
    for name, count in imported.items():
        print(f"{name}: {count}")
