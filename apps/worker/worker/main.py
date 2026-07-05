"""arq entrypoint: `arq worker.main.WorkerSettings`.

Kept separate from tasks.py so `echo_handler`/`startup`/`shutdown` stay
importable (and unit-testable) without requiring the full worker
environment to be configured just to import the module — mirrors the
apps/api api.app vs api.main split.
"""

from typing import Any

from arq import cron
from arq.connections import RedisSettings

from worker.conversation_jobs import (
    confirm_transcript,
    deliver,
    discard_transcript,
    regenerate_draft,
)
from worker.export.helper_export import run_helper_export
from worker.export.summary_export import run_export_monthly_summary
from worker.handlers.consent import run_delete_member_data
from worker.importer.pipeline import run_fkb_import_job
from worker.observability.cost import run_monthly_cost_report
from worker.settings import get_settings
from worker.tasks import shutdown, startup
from worker.tasks.escalation import cancel_unread_escalation, run_unread_escalation
from worker.tasks.onboarding import run_create_onboarding_plan, run_push_onboarding_day
from worker.tasks.summaries import run_cycle_summaries


class WorkerSettings:
    functions: list[Any] = [
        run_fkb_import_job,
        run_create_onboarding_plan,
        run_push_onboarding_day,
        run_helper_export,
        run_export_monthly_summary,
        run_monthly_cost_report,
        run_delete_member_data,
        # Live conversation loop (M5.1): the api's send/modify callbacks and
        # the voice-confirm buttons enqueue these by name.
        deliver,
        regenerate_draft,
        confirm_transcript,
        discard_transcript,
        # Unread escalation (E7-T10): web-primary未读 → WhatsApp T1补达.
        run_unread_escalation,
        cancel_unread_escalation,
    ]
    # run_cycle_summaries runs daily and decides weekly (Sunday) vs monthly
    # (month-end) itself (§6-F4); the cost report runs on the 1st (§9).
    cron_jobs = [
        cron(run_cycle_summaries, hour=1, minute=0),
        cron(run_monthly_cost_report, day=1, hour=2, minute=0),
    ]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_main_url)
