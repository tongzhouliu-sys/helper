"""WhatsApp voice-note download (§5.6): media_id -> raw audio bytes,
via the same pywa client apps/worker already uses for outbound sends.
"""

from pywa_async import WhatsApp


async def download_voice_media(client: WhatsApp, media_id: str) -> bytes:
    media_url = await client.get_media_url(media_id=media_id)
    audio_bytes: bytes = await client.get_media_bytes(media_url.url)
    return audio_bytes
