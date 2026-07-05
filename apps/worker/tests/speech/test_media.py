"""WhatsApp voice-note download acceptance case (DEVELOPMENT_PLAN.md
E3-T01): media_id -> media URL -> raw bytes, via pywa's two-step API.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from worker.speech.media import download_voice_media


async def test_download_voice_media_resolves_url_then_fetches_bytes() -> None:
    client = AsyncMock()
    client.get_media_url.return_value = SimpleNamespace(url="https://media.example/voice.ogg")
    client.get_media_bytes.return_value = b"raw-audio-bytes"

    result = await download_voice_media(client, "media-123")

    assert result == b"raw-audio-bytes"
    client.get_media_url.assert_awaited_once_with(media_id="media-123")
    client.get_media_bytes.assert_awaited_once_with("https://media.example/voice.ogg")
