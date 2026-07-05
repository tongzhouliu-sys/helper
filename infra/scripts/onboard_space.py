"""Pilot household onboarding CLI (§11-M5, DEVELOPMENT_PLAN.md E6-T07):
create a space + owner/helper members + active episode, then print the
guided next steps — member binding, document import, and training-pack
initialization. Flag-driven (scriptable + testable); `--interactive`
prompts for anything not supplied.

    python -m infra.scripts.onboard_space \
        --owner-wa-id 6591110000 --helper-wa-id 6591110001 \
        --canonical-language zh --language-set zh,en,id --helper-language id
"""

import argparse
import asyncio
import os
import uuid
from dataclasses import dataclass
from datetime import date

from api.repositories.tables import employment_episode, household_space, member
from schemas.enums import EpisodeStatus, MemberRole, MemberStatus
from sqlalchemy.ext.asyncio import create_async_engine


@dataclass(frozen=True)
class OnboardResult:
    space_id: uuid.UUID
    owner_id: uuid.UUID
    helper_id: uuid.UUID
    episode_id: uuid.UUID


async def create_pilot_space(
    database_url: str,
    *,
    owner_wa_id: str,
    helper_wa_id: str,
    canonical_language: str = "zh",
    language_set: tuple[str, ...] = ("zh", "en"),
    owner_language: str | None = None,
    helper_language: str = "en",
) -> OnboardResult:
    engine = create_async_engine(database_url)
    space_id, owner_id, helper_id, episode_id = (uuid.uuid4() for _ in range(4))
    try:
        async with engine.begin() as conn:
            await conn.execute(
                household_space.insert().values(
                    id=space_id,
                    canonical_language=canonical_language,
                    language_set=list(language_set),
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
                            preferred_language=owner_language or canonical_language,
                            wa_id=owner_wa_id,
                            status=MemberStatus.INVITED.value,
                        ),
                        dict(
                            id=helper_id,
                            space_id=space_id,
                            role=MemberRole.HELPER.value,
                            preferred_language=helper_language,
                            wa_id=helper_wa_id,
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
    return OnboardResult(space_id, owner_id, helper_id, episode_id)


def _guidance(result: OnboardResult, owner_wa_id: str, helper_wa_id: str) -> str:
    return f"""
Pilot household created.
  space_id   = {result.space_id}
  owner      = {result.owner_id}  (wa_id {owner_wa_id})
  helper     = {result.helper_id}  (wa_id {helper_wa_id})
  episode    = {result.episode_id}

Next steps:
  1. Member binding — ask the owner and helper to each send a first
     WhatsApp message to the platform number. Their first message flips
     INVITED→ACTIVE, sends the PDPA disclosure in their language, and
     records structured consent (audit_log).
  2. Document import — log into the console → "FKB 条目管理" → "从文档导入",
     upload the household's standards (.md/.docx/.pdf), review the drafts,
     and batch-publish. Publishing initializes each helper's consensus.
  3. Training pack — POST /episodes/{result.episode_id}/onboarding to slice
     the published FKB by level and init consensus to 'uninformed', then
     POST /episodes/{result.episode_id}/onboarding/advance per day to push
     the day's slice with understanding-confirmation tasks.

Then walk F1 (owner shorthand → draft → confirm → helper), F2 (helper
voice → confirm → owner), and F5 (training pack) once each — see
docs/PILOT_CHECKLIST.md.
""".strip()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-wa-id")
    parser.add_argument("--helper-wa-id")
    parser.add_argument("--canonical-language", default="zh")
    parser.add_argument("--language-set", default="zh,en")
    parser.add_argument("--owner-language", default=None)
    parser.add_argument("--helper-language", default="en")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--interactive", action="store_true")
    return parser.parse_args(argv)


def _prompt(label: str, current: str | None) -> str:
    if current:
        return current
    return input(f"{label}: ").strip()


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if not args.database_url:
        raise SystemExit("DATABASE_URL not set and --database-url not provided")
    owner_wa_id = (
        _prompt("Owner WhatsApp id", args.owner_wa_id) if args.interactive else args.owner_wa_id
    )
    helper_wa_id = (
        _prompt("Helper WhatsApp id", args.helper_wa_id) if args.interactive else args.helper_wa_id
    )
    if not owner_wa_id or not helper_wa_id:
        raise SystemExit("owner and helper wa_id are required (use --interactive to be prompted)")

    result = asyncio.run(
        create_pilot_space(
            args.database_url,
            owner_wa_id=owner_wa_id,
            helper_wa_id=helper_wa_id,
            canonical_language=args.canonical_language,
            language_set=tuple(x.strip() for x in args.language_set.split(",") if x.strip()),
            owner_language=args.owner_language,
            helper_language=args.helper_language,
        )
    )
    print(_guidance(result, owner_wa_id, helper_wa_id))


if __name__ == "__main__":
    main()
