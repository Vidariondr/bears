from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from bears.config import settings

# Each module's models.py must be imported here so its tables register on Base.metadata
# before autogenerate compares the schema — importing the app (bears.main) would work too,
# but that also starts routers/watchers, which a migration run shouldn't need.
from bears.core.library.models import LibraryTrack  # noqa: F401
from bears.core.models import Base
from bears.modules.discovery.models import DiscoveryPlaylist  # noqa: F401
from bears.modules.downloader.models import DownloaderRequest  # noqa: F401
from bears.modules.importer.models import PendingImport  # noqa: F401
from bears.modules.library.models import SpellingDismissal  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Alembic uses a plain sync sqlite connection for schema inspection/migration, independent of
# the app's async engine in bears.core.db. `bears.upgrade` passes the database it migrates.
db_path = config.attributes.get("db_path", settings.db_path)
config.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
