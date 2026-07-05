"""G6 — AI send boundary (§3.4-G6): the only outbound path (deliver)
refuses to send without a valid confirmation_token, and every proactive
outbound type maps one-to-one to a registered template (enum full
coverage). Both checks are DB-free.
"""

from unittest.mock import AsyncMock

import pytest
from schemas.enums import OutboundType
from worker.channel.templates import (
    load_template_registry,
    validate_registry_matches_outbound_type_enum,
)
from worker.deliver.deliver import MissingOrInvalidTokenError, deliver


def test_outbound_type_enum_fully_covered_by_registry() -> None:
    registry = load_template_registry()
    validate_registry_matches_outbound_type_enum(registry)  # no raise
    assert set(registry.keys()) == {member.value for member in OutboundType}


async def test_deliver_refuses_without_token() -> None:
    # No token → hard refusal before any send/DB work (§5.5 row 1). The
    # empty-token check is the first line, so the injected deps are never used.
    with pytest.raises(MissingOrInvalidTokenError):
        await deliver(
            draft_id="d_1",
            member_id="m_1",
            confirmation_token="",
            token_secret="secret",
            engine=AsyncMock(),
            draft_store=AsyncMock(),
            llm_client=AsyncMock(),
            prompt_loader=AsyncMock(),
            outbound=AsyncMock(),
        )
