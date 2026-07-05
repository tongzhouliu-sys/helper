"""Delivery routing (V1.1 §2.2): after the event is confirmed, decide per
recipient channel what happens — WhatsApp send, Web realtime publish, or
skip — from the recipient's member_channel preferences, their last_seen
online hint, and the event level.

`last_seen_at` is read here ONLY for the online judgment; it never enters an
API response or any UI (G1 §7 boundary). When a member has no channel
config at all, routing falls back to WhatsApp-only — byte-for-byte the V1.0
behavior, so existing deliveries are unchanged.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from schemas.enums import Channel, ChannelPreference, Level
from sqlalchemy import Column, DateTime, MetaData, Table, Text, select
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.ext.asyncio import AsyncConnection

#: A member counts as "online" if seen within this window (drives Web push
#: vs SSE-only, E7-T11). last_seen_at is never displayed (G1).
ONLINE_WINDOW_SECONDS = 5 * 60

_metadata = MetaData()

#: Local Core handle for member_channel (migration 0003). Defined here rather
#: than in the shared worker.tables so routing stays within channel/.
member_channel = Table(
    "member_channel",
    _metadata,
    Column("id", PgUUID(as_uuid=True), primary_key=True),
    Column("member_id", PgUUID(as_uuid=True), nullable=False),
    Column("channel", Text, nullable=False),
    Column("preference", Text, nullable=False),
    Column("last_seen_at", DateTime(timezone=True)),
)


@dataclass(frozen=True)
class ChannelPref:
    channel: Channel
    preference: ChannelPreference
    last_seen_at: datetime | None


@dataclass(frozen=True)
class RoutingDecision:
    send_whatsapp: bool
    publish_web: bool
    #: web-primary → register the unread-escalation timer (E7-T10 wires the
    #: actual arq task); level decides its timeout there.
    register_escalation: bool
    web_online: bool
    level: Level | None
    skipped: tuple[Channel, ...] = ()


def is_online(last_seen_at: datetime | None, *, now: datetime | None = None) -> bool:
    if last_seen_at is None:
        return False
    current = now or datetime.now(UTC)
    return (current - last_seen_at) <= timedelta(seconds=ONLINE_WINDOW_SECONDS)


def decide_routing(
    prefs: list[ChannelPref], *, level: Level | None = None, now: datetime | None = None
) -> RoutingDecision:
    by_channel = {p.channel: p for p in prefs}

    # No channel config → V1.0 behavior: WhatsApp only.
    if not by_channel:
        return RoutingDecision(
            send_whatsapp=True,
            publish_web=False,
            register_escalation=False,
            web_online=False,
            level=level,
        )

    wa = by_channel.get(Channel.WHATSAPP)
    web = by_channel.get(Channel.WEB)
    wa_pref = wa.preference if wa else None
    web_pref = web.preference if web else None
    wa_usable = wa_pref is not None and wa_pref is not ChannelPreference.OFF
    web_usable = web_pref is not None and web_pref is not ChannelPreference.OFF
    web_online = is_online(web.last_seen_at, now=now) if web else False
    skipped = tuple(p.channel for p in prefs if p.preference is ChannelPreference.OFF)

    send_whatsapp = False
    publish_web = False
    register_escalation = False

    if web_pref is ChannelPreference.PRIMARY:
        # Web is primary: realtime (+ push) now, WhatsApp deferred to the
        # unread escalation (only if WhatsApp is usable at all).
        publish_web = True
        register_escalation = wa_usable
    elif wa_pref is ChannelPreference.PRIMARY:
        send_whatsapp = True
        publish_web = web_usable  # keep a logged-in Web session in sync
    elif wa_usable:  # no explicit primary → prefer WhatsApp (closest to V1.0)
        send_whatsapp = True
        publish_web = web_usable
    elif web_usable:
        publish_web = True

    return RoutingDecision(
        send_whatsapp=send_whatsapp,
        publish_web=publish_web,
        register_escalation=register_escalation,
        web_online=web_online,
        level=level,
        skipped=skipped,
    )


async def load_channel_prefs(conn: AsyncConnection, member_id: UUID) -> list[ChannelPref]:
    rows = (
        (
            await conn.execute(
                select(
                    member_channel.c.channel,
                    member_channel.c.preference,
                    member_channel.c.last_seen_at,
                ).where(member_channel.c.member_id == member_id)
            )
        )
        .mappings()
        .all()
    )
    prefs: list[ChannelPref] = []
    for row in rows:
        try:
            channel = Channel(row["channel"])
            preference = ChannelPreference(row["preference"])
        except ValueError:
            continue  # unknown values can't route; ignore defensively
        prefs.append(
            ChannelPref(channel=channel, preference=preference, last_seen_at=row["last_seen_at"])
        )
    return prefs
