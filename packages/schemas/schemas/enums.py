"""Closed-vocabulary enums shared by apps/api and apps/worker.

Every value set traces to 技术开发方案 V1.0 §3.2/§3.3 (entity table + DDL
CHECK constraints) or §4.2 (template registry). Language codes are
deliberately *not* an enum here: the language set is space-configurable
(product doc §7, D4) and must stay open to extension without a code change.
"""

from enum import StrEnum


class MemberRole(StrEnum):
    OWNER = "owner"
    HELPER = "helper"
    AGENCY_CONTACT = "agency_contact"


class MemberStatus(StrEnum):
    """Pre-registered (seed/console) vs. having completed first-contact
    binding + consent (§4.5, §8 PDPA). The DB column has no CHECK constraint
    for this yet (unspecified when the E1-T04 migration landed); enforced
    at the application layer here until a follow-up migration tightens it.
    """

    INVITED = "invited"
    ACTIVE = "active"


class EpisodeStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class SessionState(StrEnum):
    """Per-member conversation state machine (§2.3), stored at
    `state:{member_id}` on the redis-main library (not redis-draft — this
    is session bookkeeping, not draft content) with a 72h TTL.
    """

    IDLE = "idle"
    DRAFT_PENDING = "draft_pending"
    CONFIRM_PENDING = "confirm_pending"


class EventType(StrEnum):
    ISSUE_REQUEST = "issue_request"
    RECOGNITION = "recognition"
    CLARIFICATION = "clarification"
    SYSTEM = "system"


class Visibility(StrEnum):
    BOTH = "both"
    DIRECTED = "directed"


class Level(StrEnum):
    SAFETY_REDLINE = "safety_redline"
    HARD_STANDARD = "hard_standard"
    PREFERENCE = "preference"


class EventState(StrEnum):
    DELIVERED = "delivered"
    RESPONDED = "responded"
    UNDERSTOOD = "understood"
    CLOSED = "closed"


class MediaKind(StrEnum):
    VOICE = "voice"
    IMAGE = "image"
    PDF = "pdf"


class FkbLayer(StrEnum):
    L1_FACT = "l1_fact"
    L2_STANDARD = "l2_standard"
    L3_COMMUNICATION_PROFILE = "l3_communication_profile"
    L4_CONSENSUS_HISTORY = "l4_consensus_history"
    L5_IMPROVEMENT = "l5_improvement"


class FkbEntryStatus(StrEnum):
    PROPOSED = "proposed"
    PUBLISHED = "published"
    SUPERSEDED = "superseded"
    RETIRED = "retired"


class FkbEntrySource(StrEnum):
    DOCUMENT_IMPORT = "document_import"
    COMMUNICATION_SEDIMENT = "communication_sediment"
    MANUAL_ENTRY = "manual_entry"


class TranslationState(StrEnum):
    MACHINE_DRAFT = "machine_draft"
    FROZEN = "frozen"


class ConsensusState(StrEnum):
    UNINFORMED = "uninformed"
    INFORMED = "informed"
    UNDERSTOOD = "understood"
    DEVIATION = "deviation"
    REVISING = "revising"


class ConfirmStrength(StrEnum):
    READ_RECEIPT = "read_receipt"
    OPTION = "option"
    SCENARIO = "scenario"
    READBACK = "readback"


class ShareScope(StrEnum):
    THREAD = "thread"
    SUMMARY = "summary"


class ShareTarget(StrEnum):
    AGENCY = "agency"


class PeriodType(StrEnum):
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class SummaryStatus(StrEnum):
    DRAFT = "draft"
    CONFIRMED = "confirmed"


class DeliveryStatus(StrEnum):
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


class OutboundType(StrEnum):
    """Active-messaging whitelist (G6 item 5); one-to-one with the template registry."""

    T0_CONSENT_ONBOARDING = "consent_onboarding"
    T1_MSG_DELIVERY = "msg_delivery"
    T2_CONFIRM_REQUEST = "confirm_request"
    T3_SUMMARY_NOTICE = "summary_notice"
    T4_SEDIMENT_PROPOSAL = "sediment_proposal"


# --- Web channel extension (V1.1 §2.1/§2.2/§2.3/§3/§5) ------------------


class Channel(StrEnum):
    """Delivery / interaction channel (V1.1 §2.1, §3). `web` joins the
    original `whatsapp` value; `message_delivery.channel` and
    `member_channel.channel` draw from this set (DB migration in E7-T03).
    """

    WHATSAPP = "whatsapp"
    WEB = "web"


class ChannelPreference(StrEnum):
    """Per-member, per-channel routing preference (V1.1 §2.2, §3,
    `member_channel.preference`). Helper default is whatsapp=primary; an
    explicitly `off` channel is skipped and recorded as `skipped`.
    """

    PRIMARY = "primary"
    SECONDARY = "secondary"
    OFF = "off"


class RealtimeEventType(StrEnum):
    """Closed enum of SSE / Web Push event types (V1.1 §2.3). Publishing any
    type outside this set is forbidden — isomorphic with the G6 active-
    messaging whitelist. Adding a type requires editing this enum (which the
    closed-enum acceptance test pins), so no wire type can slip in without a
    schema change. Values are the dotted namespaces carried on the wire.
    """

    EVENT_DELIVERED = "event.delivered"
    DRAFT_UPDATED = "draft.updated"
    DRAFT_TRANSCRIPT_READY = "draft.transcript_ready"
    TASK_CREATED = "task.created"
    TASK_RESOLVED = "task.resolved"
    SUMMARY_READY = "summary.ready"


class LoginTokenType(StrEnum):
    """One-time Web login credential kind (V1.1 §5): OTP = phone + a WhatsApp-
    delivered code; magic link = a one-tap login link delivered over
    WhatsApp. Both are one-time, rate-limited, and consumed on use (E7-T04).
    """

    OTP = "otp"
    MAGIC_LINK = "magic_link"
