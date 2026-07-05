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
import os
import uuid
from datetime import date

from api.repositories.tables import employment_episode, household_space, member
from schemas.enums import EpisodeStatus, MemberRole, MemberStatus
from sqlalchemy.ext.asyncio import create_async_engine


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-wa-id", required=True, help="Owner's WhatsApp id (P4 routing key)")
    parser.add_argument("--helper-wa-id", required=True, help="Helper's WhatsApp id")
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
                            wa_id=args.owner_wa_id,
                            status=MemberStatus.INVITED.value,
                        ),
                        dict(
                            id=helper_id,
                            space_id=space_id,
                            role=MemberRole.HELPER.value,
                            preferred_language=args.helper_language,
                            wa_id=args.helper_wa_id,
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
    finally:
        await engine.dispose()

    return {
        "space_id": space_id,
        "owner_id": owner_id,
        "helper_id": helper_id,
        "episode_id": episode_id,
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
