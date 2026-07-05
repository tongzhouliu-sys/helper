"""arq entrypoint: `arq worker.main.WorkerSettings`.

Kept separate from tasks.py so `echo_handler`/`startup`/`shutdown` stay
importable (and unit-testable) without requiring the full worker
environment to be configured just to import the module — mirrors the
apps/api api.app vs api.main split.
"""

from typing import Any

from arq.connections import RedisSettings

from worker.importer.pipeline import run_fkb_import_job
from worker.settings import get_settings
from worker.tasks import shutdown, startup


class WorkerSettings:
    functions: list[Any] = [run_fkb_import_job]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_main_url)
