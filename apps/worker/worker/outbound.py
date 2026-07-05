"""Backward-compatibility shim for the E7-T01 ChannelPort extraction
(V1.1 §2.1). The pywa outbound client moved to
worker.channel.whatsapp.WhatsAppPort and the shared outbound value types to
worker.channel.port; this module re-exports them under their original names
so existing imports (`from worker.outbound import
OutboundClient / SendResult / DeliveryOutcome / MAX_REPLY_BUTTONS`) keep
working. `OutboundClient` is an alias of `WhatsAppPort` — new code should
depend on ChannelPort (worker.channel.port) or WhatsAppPort directly.
"""

from worker.channel.port import (
    MAX_REPLY_BUTTONS as MAX_REPLY_BUTTONS,
)
from worker.channel.port import (
    DeliveryOutcome as DeliveryOutcome,
)
from worker.channel.port import (
    SendResult as SendResult,
)
from worker.channel.whatsapp import (
    WhatsAppPort as WhatsAppPort,
)

#: Legacy name (E1-T08) for the WhatsApp outbound client.
OutboundClient = WhatsAppPort
