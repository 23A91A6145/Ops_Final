"""Alembic environment for OPS Studio migrations."""

from __future__ import annotations

import os
from typing import Any

from alembic import context
from sqlalchemy import MetaData, engine_from_config, pool

config = context.config
database_url = config.attributes.get("ops_database_url") or os.environ.get("OPS_DATABASE_URL")
if database_url:
    config.set_main_option("sqlalchemy.url", str(database_url))

target_metadata = MetaData()


def _options() -> dict[str, Any]:
    return {"target_metadata": target_metadata, "compare_type": True}


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"), literal_binds=True, **_options()
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section) or {}
    engine = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, **_options())
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
