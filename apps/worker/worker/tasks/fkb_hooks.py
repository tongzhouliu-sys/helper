"""FKB publish-hook job (§3.2 items 7/8/10, §6-F3 "发布事务"): the async
half of apps/api/api/domain/fkb_lifecycle.py's publish/revise. For every
language in the space other than its canonical one, generates a
machine_draft translation of the entry; recomputes the entry's
embedding; initializes consensus_state=informed for every active helper
in the space; and dispatches a level-derived confirmation task to each
of them (worker.orchestrator.confirmation, E3-T04).

Plain function with explicit dependencies rather than an arq ctx-shaped
job — registering it under PUBLISH_HOOK_JOB_NAME in WorkerSettings.
functions is later wiring work, same as every other api->worker handoff
in this codebase (deliver, regenerate_draft, ...).
"""

import uuid
from datetime import UTC, datetime
from uuid import UUID

from prompts import PromptLoader
from pywa_async import WhatsApp
from schemas.enums import Level
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.llm.client import EMBED, LLMClient
from worker.orchestrator.confirmation import build_and_dispatch_confirmation_task
from worker.tables import (
    consensus_state,
    employment_episode,
    fkb_embedding,
    fkb_entry,
    fkb_translation,
    household_space,
    member,
)
from worker.translate.instant import translate_instant

PUBLISH_HOOK_JOB_NAME = "run_fkb_publish_hooks"


async def run_fkb_publish_hooks(
    engine: AsyncEngine,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    wa_client: WhatsApp,
    *,
    entry_id: UUID,
    space_id: UUID,
) -> None:
    async with engine.connect() as conn:
        entry = (
            (await conn.execute(select(fkb_entry).where(fkb_entry.c.id == entry_id)))
            .mappings()
            .one()
        )
        space = (
            (await conn.execute(select(household_space).where(household_space.c.id == space_id)))
            .mappings()
            .one()
        )
        active_helpers = (
            (
                await conn.execute(
                    select(member).where(
                        member.c.space_id == space_id,
                        member.c.role == "helper",
                        member.c.status == "active",
                    )
                )
            )
            .mappings()
            .all()
        )
        active_episode = (
            (
                await conn.execute(
                    select(employment_episode).where(
                        employment_episode.c.space_id == space_id,
                        employment_episode.c.status == "active",
                    )
                )
            )
            .mappings()
            .first()
        )

    canonical_language = space["canonical_language"]
    other_languages = [lang for lang in space["language_set"] if lang != canonical_language]
    now = datetime.now(UTC)

    async with engine.begin() as conn:
        for lang in other_languages:
            translation = await translate_instant(
                llm_client,
                prompt_loader,
                source_lang=canonical_language,
                target_lang=lang,
                source_text=entry["canonical_text"],
                space_id=str(space_id),
            )
            await conn.execute(
                fkb_translation.insert().values(
                    id=uuid.uuid4(),
                    entry_id=entry_id,
                    space_id=space_id,
                    lang=lang,
                    text=translation.text,
                    state="machine_draft",
                    version=1,
                    created_at=now,
                    updated_at=now,
                )
            )

        embed_result = await llm_client.embed(
            model=EMBED, input=entry["canonical_text"], space_id=str(space_id)
        )
        await conn.execute(
            fkb_embedding.insert().values(
                entry_id=entry_id,
                space_id=space_id,
                embedding=embed_result.vector,
                updated_at=now,
            )
        )

        if active_episode is not None:
            for helper in active_helpers:
                await conn.execute(
                    consensus_state.insert().values(
                        id=uuid.uuid4(),
                        space_id=space_id,
                        entry_id=entry_id,
                        helper_member_id=helper["id"],
                        episode_id=active_episode["id"],
                        state="informed",
                        created_at=now,
                        updated_at=now,
                    )
                )

    for helper in active_helpers:
        async with engine.begin() as conn:
            await build_and_dispatch_confirmation_task(
                conn,
                wa_client,
                llm_client,
                prompt_loader,
                space_id=space_id,
                member_id=helper["id"],
                to_wa_id=helper["wa_id"],
                event_id=None,
                entry_id=entry_id,
                level=Level(entry["level"]),
                canonical_text=entry["canonical_text"],
                reason=entry["reason"],
                language=helper["preferred_language"],
            )
