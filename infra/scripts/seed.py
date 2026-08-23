#!/usr/bin/env python3
"""Seed a household space with an owner, a helper, and an active
employment episode (§4.5). Members are created with status=invited: the
first inbound message from either wa_id triggers first-contact binding
(apps/worker/worker/handlers/binding.py) and its audit_log consent record.

Usage:
    uv run python infra/scripts/seed.py \\
        --owner-wa-id 6591234567 --helper-wa-id 6598765432

Depends on apps/api's Core table definitions rather than redeclaring them:
unlike apps/api/worker (separate deployable processes, kept independent
of each other's internals), this is a one-shot ops script whose entire
job is preparing data for those processes — there's no coupling concern
in importing the app package it's provisioning for.
"""

import argparse
import asyncio
import hashlib
import os
import random
import uuid
from datetime import date

from api.repositories.tables import (
    consensus_state,
    employment_episode,
    fkb_embedding,
    fkb_entry,
    fkb_translation,
    household_space,
    member,
)
from schemas.enums import (
    Channel,
    ChannelPreference,
    ConsensusState,
    EpisodeStatus,
    FkbEntrySource,
    FkbEntryStatus,
    FkbLayer,
    Level,
    MemberRole,
    MemberStatus,
    TranslationState,
)
from sqlalchemy import Column, DateTime, MetaData, Table, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import create_async_engine

EMBEDDING_DIM = 1024

# member_channel (V1.1 §3, E7-T03) is provisioned here; its ORM home lands
# with a later Web-channel task, so a local Core table keeps seeding within
# infra/scripts without importing an app table that doesn't exist yet.
_web_metadata = MetaData()
member_channel = Table(
    "member_channel",
    _web_metadata,
    Column("id", UUID(as_uuid=True), primary_key=True),
    Column("member_id", UUID(as_uuid=True), nullable=False),
    Column("channel", Text, nullable=False),
    Column("preference", Text, nullable=False),
    Column("last_seen_at", DateTime(timezone=True)),
)


def _placeholder_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic stand-in for a real bge-m3 embedding call — there is no
    live embedding provider configured in this environment yet (E2-T01's
    EMBED_BASE/EMBED_API_KEY are placeholders). Same input text always
    produces the same vector, which is enough to exercise the pgvector
    retrieval SQL itself; it carries no real semantic meaning and must be
    replaced once a real embed() call is wired to a live provider.
    """
    digest_seed = int(hashlib.sha256(text.encode("utf-8")).hexdigest(), 16) % (2**32)
    rng = random.Random(digest_seed)
    return [rng.uniform(-1.0, 1.0) for _ in range(dim)]


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--owner-wa-id",
        default=None,
        help="Owner's WhatsApp id (P4 routing key). Optional when using Google OAuth login.",
    )
    parser.add_argument(
        "--helper-wa-id",
        default=None,
        help="Helper's WhatsApp id. Optional when using Google OAuth login.",
    )
    parser.add_argument("--canonical-language", default="zh", help="Space's FKB母本 language")
    parser.add_argument(
        "--language-set",
        default="zh,en",
        help="Comma-separated language set enabled for this space (D4)",
    )
    parser.add_argument("--owner-language", default=None, help="Defaults to --canonical-language")
    parser.add_argument("--helper-language", default="en")
    parser.add_argument(
        "--database-url", default=os.environ.get("DATABASE_URL"), help="Defaults to $DATABASE_URL"
    )
    return parser.parse_args(argv)


async def seed(args: argparse.Namespace) -> dict[str, uuid.UUID]:
    if not args.database_url:
        raise SystemExit("DATABASE_URL not set and --database-url not provided")

    owner_language = args.owner_language or args.canonical_language
    language_set = [lang.strip() for lang in args.language_set.split(",") if lang.strip()]

    engine = create_async_engine(args.database_url)
    try:
        space_id = uuid.uuid4()
        owner_id = uuid.uuid4()
        helper_id = uuid.uuid4()
        episode_id = uuid.uuid4()

        async with engine.begin() as conn:
            await conn.execute(
                household_space.insert().values(
                    id=space_id,
                    canonical_language=args.canonical_language,
                    language_set=language_set,
                    config={},
                )
            )
            await conn.execute(
                member.insert().values(
                    [
                        dict(
                            id=owner_id,
                            space_id=space_id,
                            role=MemberRole.OWNER.value,
                            preferred_language=owner_language,
                            wa_id=args.owner_wa_id or None,  # None = Google-only account
                            status=MemberStatus.INVITED.value,
                        ),
                        dict(
                            id=helper_id,
                            space_id=space_id,
                            role=MemberRole.HELPER.value,
                            preferred_language=args.helper_language,
                            wa_id=args.helper_wa_id or None,  # None = Google-only account
                            status=MemberStatus.INVITED.value,
                        ),
                    ]
                )
            )
            await conn.execute(
                employment_episode.insert().values(
                    id=episode_id,
                    space_id=space_id,
                    helper_member_id=helper_id,
                    start_date=date.today(),
                    status=EpisodeStatus.ACTIVE.value,
                )
            )

            # Channel preferences depend on whether WA ids were provided.
            # With WA: whatsapp=primary (V1.0 default routing)
            # Without WA: web=primary, whatsapp=off (web-only mode)
            owner_wa_pref = (
                ChannelPreference.PRIMARY.value if args.owner_wa_id else ChannelPreference.OFF.value
            )
            owner_web_pref = (
                ChannelPreference.SECONDARY.value
                if args.owner_wa_id
                else ChannelPreference.PRIMARY.value
            )
            helper_wa_pref = (
                ChannelPreference.PRIMARY.value
                if args.helper_wa_id
                else ChannelPreference.OFF.value
            )
            helper_web_pref = (
                ChannelPreference.OFF.value
                if args.helper_wa_id
                else ChannelPreference.PRIMARY.value
            )

            await conn.execute(
                member_channel.insert().values(
                    [
                        dict(
                            id=uuid.uuid4(),
                            member_id=owner_id,
                            channel=Channel.WHATSAPP.value,
                            preference=owner_wa_pref,
                        ),
                        dict(
                            id=uuid.uuid4(),
                            member_id=owner_id,
                            channel=Channel.WEB.value,
                            preference=owner_web_pref,
                        ),
                        dict(
                            id=uuid.uuid4(),
                            member_id=helper_id,
                            channel=Channel.WHATSAPP.value,
                            preference=helper_wa_pref,
                        ),
                        dict(
                            id=uuid.uuid4(),
                            member_id=helper_id,
                            channel=Channel.WEB.value,
                            preference=helper_web_pref,
                        ),
                    ]
                )
            )
            canonical_text = "厨房台面每日擦拭一次"
            translated_text = "Wipe the kitchen counter once a day."
            entry_id = uuid.uuid4()
            await conn.execute(
                fkb_entry.insert().values(
                    id=entry_id,
                    space_id=space_id,
                    layer=FkbLayer.L2_STANDARD.value,
                    level=Level.HARD_STANDARD.value,
                    canonical_text=canonical_text,
                    reason="防止油渍堆积，影响退租验收",
                    source=FkbEntrySource.DOCUMENT_IMPORT.value,
                    version=1,
                    status=FkbEntryStatus.PUBLISHED.value,
                )
            )
            await conn.execute(
                fkb_embedding.insert().values(
                    entry_id=entry_id,
                    space_id=space_id,
                    embedding=_placeholder_embedding(canonical_text),
                )
            )
            await conn.execute(
                fkb_translation.insert().values(
                    id=uuid.uuid4(),
                    entry_id=entry_id,
                    space_id=space_id,
                    lang=args.helper_language,
                    text=translated_text,
                    state=TranslationState.MACHINE_DRAFT.value,
                    version=1,
                )
            )
            await conn.execute(
                consensus_state.insert().values(
                    id=uuid.uuid4(),
                    space_id=space_id,
                    entry_id=entry_id,
                    helper_member_id=helper_id,
                    episode_id=episode_id,
                    state=ConsensusState.INFORMED.value,
                )
            )
    finally:
        await engine.dispose()

    return {
        "space_id": space_id,
        "owner_id": owner_id,
        "helper_id": helper_id,
        "episode_id": episode_id,
        "fkb_entry_id": entry_id,
    }


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    ids = asyncio.run(seed(args))
    print("Seeded household space:")
    for key, value in ids.items():
        print(f"  {key}: {value}")
    print(
        f"  owner wa_id: {args.owner_wa_id} (status=invited; binds on first message)\n"
        f"  helper wa_id: {args.helper_wa_id} (status=invited; binds on first message)"
    )


if __name__ == "__main__":
    main()
