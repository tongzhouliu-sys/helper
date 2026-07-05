"""Text + optional TTS voice delivery (§5.6 outbound row, §4.3): every
delivery is text; a voice broadcast is added on top when the recipient's
config allows it (雇员侧默认开启 — helper-side default is on). Persisting
that per-member toggle is a later task's job (no member-table migration
in this task's directory); the default here only fills in when the
caller doesn't already know the member's actual setting.
"""

from dataclasses import dataclass

from pywa_async import WhatsApp

from worker.channel.audio import send_audio_message
from worker.outbound import OutboundClient, SendResult
from worker.speech.azure_tts import AUDIO_MIME_TYPE
from worker.speech.provider import SpeechProvider

#: §5.6: "雇员侧默认开启" — voice playback defaults on for the helper role
#: and off for everyone else, unless the caller passes an explicit
#: member-level override.
_DEFAULT_TTS_ENABLED_BY_ROLE = {"helper": True}


def should_play_voice(member_role: str, *, tts_enabled: bool | None = None) -> bool:
    if tts_enabled is not None:
        return tts_enabled
    return _DEFAULT_TTS_ENABLED_BY_ROLE.get(member_role, False)


@dataclass(frozen=True)
class VoiceDeliveryResult:
    text_result: SendResult
    audio_result: SendResult | None


async def deliver_text_with_optional_voice(
    *,
    outbound: OutboundClient,
    wa_client: WhatsApp,
    provider: SpeechProvider,
    to_wa_id: str,
    text: str,
    language: str,
    member_role: str,
    tts_enabled: bool | None = None,
) -> VoiceDeliveryResult:
    text_result = await outbound.send_text(to_wa_id, text)

    if not should_play_voice(member_role, tts_enabled=tts_enabled):
        return VoiceDeliveryResult(text_result=text_result, audio_result=None)

    audio_bytes = await provider.tts(text, language=language)
    audio_result = await send_audio_message(
        wa_client, to_wa_id, audio_bytes, mime_type=AUDIO_MIME_TYPE
    )
    return VoiceDeliveryResult(text_result=text_result, audio_result=audio_result)
