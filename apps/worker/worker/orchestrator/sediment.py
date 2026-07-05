"""U5 sedimentation proposal (§5.1-U5, §6-F3): when a clarification event
closes (state=understood), gen-light judges whether it's worth
crystallizing into a standing FKB entry. A sedimentable judgment queues
a T4 (sediment_proposal) push to the owner — one at a time, never
several competing proposals at once — and "入库" (accept) reuses the
same publish-hook pipeline any other published entry gets
(worker.tasks.fkb_hooks, E4-T02), so the confirming helper ends up with
the same understanding-confirmation task any published entry produces.

Entry creation here duplicates api.domain.fkb_lifecycle.propose_entry's
insert shape rather than calling it — api and worker are separate
deployable processes that never import each other's internals; the
publish *hook* (run_fkb_publish_hooks) is what's actually shared, by
being worker-side code already.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from string import Template
from typing import Any
from uuid import UUID

from prompts import PromptLoader
from pywa_async import WhatsApp
from redis.asyncio import Redis
from schemas.enums import OutboundType
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from worker.channel.templates import send_template_message
from worker.llm.client import GEN_LIGHT, LLMClient
from worker.tables import communication_event, event_content, fkb_entry, member
from worker.tasks.fkb_hooks import run_fkb_publish_hooks

TASK_NAME = "u5_sediment_proposal"

_PROPOSAL_KEY_PREFIX = "sediment_proposal:"
_CURRENT_KEY_PREFIX = "sediment_current:"
_QUEUE_KEY_PREFIX = "sediment_queue:"
PROPOSAL_TTL_SECONDS = 72 * 3600


@dataclass(frozen=True)
class SedimentJudgment:
    sedimentable: bool
    layer: str | None = None
    level: str | None = None
    canonical_text: str | None = None
    reason: str | None = None


async def judge_sedimentable(
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    *,
    source_text: str,
    space_id: str,
) -> SedimentJudgment:
    assembled = prompt_loader.assemble(task_name=TASK_NAME, lang="zh", with_fewshot=False)
    task_prompt = Template(assembled.task).safe_substitute(source_text=source_text)
    result = await llm_client.chat(
        model=GEN_LIGHT,
        messages=[
            {"role": "system", "content": assembled.system},
            {"role": "user", "content": task_prompt},
        ],
        space_id=space_id,
    )
    data = json.loads(result.text)
    return SedimentJudgment(
        sedimentable=bool(data.get("sedimentable")),
        layer=data.get("layer"),
        level=data.get("level"),
        canonical_text=data.get("canonical_text"),
        reason=data.get("reason"),
    )


def _proposal_key(proposal_id: str) -> str:
    return f"{_PROPOSAL_KEY_PREFIX}{proposal_id}"


def _current_key(owner_member_id: UUID) -> str:
    return f"{_CURRENT_KEY_PREFIX}{owner_member_id}"


def _queue_key(owner_member_id: UUID) -> str:
    return f"{_QUEUE_KEY_PREFIX}{owner_member_id}"


class SedimentProposalStore:
    """Redis-backed (redis-main) scratch state, same reasoning as
    worker.importer.store.ImportJobStore: a proposal isn't one of this
    schema's 17 entities, and it stops existing the moment it's accepted
    (becomes a real fkb_entry) or ignored."""

    def __init__(self, redis_main: Redis) -> None:
        self._redis = redis_main

    async def save(self, proposal_id: str, data: dict[str, Any]) -> None:
        await self._redis.set(_proposal_key(proposal_id), json.dumps(data), ex=PROPOSAL_TTL_SECONDS)

    async def get(self, proposal_id: str) -> dict[str, Any] | None:
        raw = await self._redis.get(_proposal_key(proposal_id))
        return json.loads(raw) if raw is not None else None

    async def delete(self, proposal_id: str) -> None:
        await self._redis.delete(_proposal_key(proposal_id))

    async def get_current(self, owner_member_id: UUID) -> str | None:
        raw = await self._redis.get(_current_key(owner_member_id))
        return raw.decode() if isinstance(raw, bytes) else raw

    async def set_current(self, owner_member_id: UUID, proposal_id: str) -> None:
        await self._redis.set(_current_key(owner_member_id), proposal_id)

    async def clear_current(self, owner_member_id: UUID) -> None:
        await self._redis.delete(_current_key(owner_member_id))

    async def enqueue(self, owner_member_id: UUID, proposal_id: str) -> None:
        await self._redis.rpush(_queue_key(owner_member_id), proposal_id)  # type: ignore[misc]

    async def dequeue_next(self, owner_member_id: UUID) -> str | None:
        raw = await self._redis.lpop(_queue_key(owner_member_id))  # type: ignore[misc]
        return raw.decode() if isinstance(raw, bytes) else raw


async def _find_owner(conn: Any, space_id: UUID) -> Any:
    return (
        (
            await conn.execute(
                select(member).where(
                    member.c.space_id == space_id,
                    member.c.role == "owner",
                    member.c.status == "active",
                )
            )
        )
        .mappings()
        .first()
    )


async def _send_proposal_to_owner(
    wa_client: WhatsApp,
    registry: dict[str, Any],
    *,
    owner_wa_id: str,
    owner_language: str,
    judgment: SedimentJudgment,
) -> None:
    await send_template_message(
        wa_client,
        registry,
        to_wa_id=owner_wa_id,
        outbound_type=OutboundType.T4_SEDIMENT_PROPOSAL,
        language=owner_language,
        variables=[judgment.canonical_text or ""],
    )


async def propose_sediment_from_closed_clarification(
    engine: AsyncEngine,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    wa_client: WhatsApp,
    proposal_store: SedimentProposalStore,
    registry: dict[str, Any],
    *,
    event_id: UUID,
    space_id: UUID,
) -> str | None:
    """Returns the new proposal_id if one was created (sent immediately
    or queued behind an already-outstanding one), None if the
    clarification wasn't judged sedimentable."""
    async with engine.connect() as conn:
        event = (
            (
                await conn.execute(
                    select(communication_event).where(communication_event.c.id == event_id)
                )
            )
            .mappings()
            .one()
        )
        content = (
            (await conn.execute(select(event_content).where(event_content.c.event_id == event_id)))
            .mappings()
            .one()
        )
        owner = await _find_owner(conn, space_id)

    if event["event_type"] != "clarification" or event["state"] != "understood":
        # Not a closed clarification loop — nothing to judge yet (§6-F3:
        # sedimentation triggers only once the other party's
        # understanding closes this specific clarification).
        return None
    if owner is None:
        return None

    judgment = await judge_sedimentable(
        llm_client, prompt_loader, source_text=content["source_text"], space_id=str(space_id)
    )
    if not judgment.sedimentable:
        return None

    proposal_id = str(uuid.uuid4())
    await proposal_store.save(
        proposal_id,
        {
            "space_id": str(space_id),
            "event_id": str(event_id),
            "owner_member_id": str(owner["id"]),
            "layer": judgment.layer,
            "level": judgment.level,
            "canonical_text": judgment.canonical_text,
            "reason": judgment.reason,
        },
    )

    current = await proposal_store.get_current(owner["id"])
    if current is None:
        await proposal_store.set_current(owner["id"], proposal_id)
        await _send_proposal_to_owner(
            wa_client,
            registry,
            owner_wa_id=owner["wa_id"],
            owner_language=owner["preferred_language"],
            judgment=judgment,
        )
    else:
        await proposal_store.enqueue(owner["id"], proposal_id)

    return proposal_id


async def _advance_queue(
    proposal_store: SedimentProposalStore,
    wa_client: WhatsApp,
    registry: dict[str, Any],
    *,
    owner_member_id: UUID,
    owner_wa_id: str,
    owner_language: str,
) -> None:
    await proposal_store.clear_current(owner_member_id)
    next_id = await proposal_store.dequeue_next(owner_member_id)
    if next_id is None:
        return
    next_proposal = await proposal_store.get(next_id)
    if next_proposal is None:
        return
    await proposal_store.set_current(owner_member_id, next_id)
    await _send_proposal_to_owner(
        wa_client,
        registry,
        owner_wa_id=owner_wa_id,
        owner_language=owner_language,
        judgment=SedimentJudgment(
            sedimentable=True,
            layer=next_proposal["layer"],
            level=next_proposal["level"],
            canonical_text=next_proposal["canonical_text"],
            reason=next_proposal["reason"],
        ),
    )


async def accept_sediment_proposal(
    engine: AsyncEngine,
    llm_client: LLMClient,
    prompt_loader: PromptLoader,
    wa_client: WhatsApp,
    proposal_store: SedimentProposalStore,
    registry: dict[str, Any],
    *,
    proposal_id: str,
) -> UUID:
    """ "入库": publishes the proposed entry through the same hook
    pipeline any other publish gets (translations/embedding/consensus/
    confirmation-task dispatch), then advances to the next queued
    proposal for this owner, if any."""
    proposal = await proposal_store.get(proposal_id)
    if proposal is None:
        raise ValueError(f"no sediment proposal {proposal_id}")

    space_id = UUID(proposal["space_id"])
    owner_member_id = UUID(proposal["owner_member_id"])
    entry_id = uuid.uuid4()
    now = datetime.now(UTC)

    async with engine.begin() as conn:
        await conn.execute(
            fkb_entry.insert().values(
                id=entry_id,
                space_id=space_id,
                layer=proposal["layer"],
                level=proposal["level"],
                canonical_text=proposal["canonical_text"],
                reason=proposal["reason"],
                source="communication_sediment",
                version=1,
                parent_id=None,
                status="published",
                created_at=now,
                updated_at=now,
            )
        )
        owner = (
            (await conn.execute(select(member).where(member.c.id == owner_member_id)))
            .mappings()
            .one()
        )

    await run_fkb_publish_hooks(
        engine, llm_client, prompt_loader, wa_client, entry_id=entry_id, space_id=space_id
    )

    await proposal_store.delete(proposal_id)
    await _advance_queue(
        proposal_store,
        wa_client,
        registry,
        owner_member_id=owner_member_id,
        owner_wa_id=owner["wa_id"],
        owner_language=owner["preferred_language"],
    )
    return entry_id


async def ignore_sediment_proposal(
    engine: AsyncEngine,
    wa_client: WhatsApp,
    proposal_store: SedimentProposalStore,
    registry: dict[str, Any],
    *,
    proposal_id: str,
) -> None:
    """ "忽略": drops the proposal with no entry created, then advances
    to the next queued proposal for this owner, if any."""
    proposal = await proposal_store.get(proposal_id)
    if proposal is None:
        raise ValueError(f"no sediment proposal {proposal_id}")

    owner_member_id = UUID(proposal["owner_member_id"])
    async with engine.connect() as conn:
        owner = (
            (await conn.execute(select(member).where(member.c.id == owner_member_id)))
            .mappings()
            .one()
        )

    await proposal_store.delete(proposal_id)
    await _advance_queue(
        proposal_store,
        wa_client,
        registry,
        owner_member_id=owner_member_id,
        owner_wa_id=owner["wa_id"],
        owner_language=owner["preferred_language"],
    )
