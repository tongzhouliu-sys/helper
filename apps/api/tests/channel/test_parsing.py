import json
from pathlib import Path

from api.channel.parsing import extract_envelopes
from schemas.drafts import InboundMessageType

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def test_extracts_text_message() -> None:
    envelopes = extract_envelopes(_load("text_message.json"))
    assert len(envelopes) == 1
    envelope = envelopes[0]
    assert envelope.message_id == "wamid.test-message-1"
    assert envelope.wa_id == "6591234567"
    assert envelope.message_type is InboundMessageType.TEXT
    assert envelope.text == "厨房台面还有油渍"


def test_extracts_button_reply() -> None:
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "6591234567",
                                    "id": "wamid.button-1",
                                    "timestamp": "1735689600",
                                    "type": "interactive",
                                    "interactive": {
                                        "type": "button_reply",
                                        "button_reply": {"id": "send", "title": "发送"},
                                    },
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    envelopes = extract_envelopes(payload)
    assert len(envelopes) == 1
    assert envelopes[0].message_type is InboundMessageType.BUTTON_REPLY
    assert envelopes[0].button_id == "send"


def test_extracts_audio_message_media_id() -> None:
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "6591234567",
                                    "id": "wamid.audio-1",
                                    "timestamp": "1735689600",
                                    "type": "audio",
                                    "audio": {"id": "MEDIA123", "mime_type": "audio/ogg"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    envelopes = extract_envelopes(payload)
    assert envelopes[0].message_type is InboundMessageType.AUDIO
    assert envelopes[0].media_id == "MEDIA123"


def test_status_callbacks_are_ignored_not_errored() -> None:
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "statuses": [
                                {"id": "wamid.out-1", "status": "delivered", "timestamp": "1"}
                            ]
                        }
                    }
                ]
            }
        ]
    }
    assert extract_envelopes(payload) == []


def test_unsupported_message_type_is_skipped() -> None:
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "6591234567",
                                    "id": "wamid.sticker-1",
                                    "timestamp": "1735689600",
                                    "type": "sticker",
                                    "sticker": {"id": "STICKER1"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    assert extract_envelopes(payload) == []


def test_empty_payload_returns_no_envelopes() -> None:
    assert extract_envelopes({}) == []
