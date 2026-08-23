"""Sediment-proposal read-side (V1.1 §6.2): the Web workbench todo needs to
know the owner's *current* proposal. This mirrors the worker-side key layout
(worker.orchestrator.sediment.SedimentProposalStore) exactly — same prefixes,
same "one at a time" current pointer — because api and worker are separate
processes that share the redis-main keyspace by inspection, not import.
"""

import json
from typing import Any
from uuid import UUID

from redis.asyncio import Redis

_PROPOSAL_KEY_PREFIX = "sediment_proposal:"
_CURRENT_KEY_PREFIX = "sediment_current:"


def _proposal_key(proposal_id: str) -> str:
    return f"{_PROPOSAL_KEY_PREFIX}{proposal_id}"


def _current_key(owner_member_id: UUID) -> str:
    return f"{_CURRENT_KEY_PREFIX}{owner_member_id}"


class SedimentProposalReader:
    """Read-only access to the owner's current sediment proposal."""

    def __init__(self, redis_main: Redis) -> None:
        self._redis = redis_main

    async def get_current(self, owner_member_id: UUID) -> tuple[str, dict[str, Any]] | None:
        """The current proposal id + payload for this owner, or None."""
        raw = await self._redis.get(_current_key(owner_member_id))
        proposal_id = raw.decode() if isinstance(raw, bytes) else raw
        if proposal_id is None:
            return None
        payload = await self._redis.get(_proposal_key(proposal_id))
        if payload is None:
            return None
        return proposal_id, json.loads(payload)
