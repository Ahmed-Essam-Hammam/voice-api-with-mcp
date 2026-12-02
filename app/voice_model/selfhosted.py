from ..mcp_block import MCPConnection
from .base import VoiceModel, VoiceTurn


class SelfHostedVoiceModel(VoiceModel):
    """
    Placeholder for the team's future fine-tuned, self-hosted model.

    Implement `converse`: send `pcm16k` (16 kHz mono PCM16) to your model and return a
    VoiceTurn with the spoken reply. Use `tools.tools` / `await tools.call_tool(name, args)`
    for MCP. If your model has no native tool calling, run the tool loop here yourself.
    Then set VOICE_MODEL=selfhosted (or VOICE_MODEL=my_pkg.module:MyClass).
    """

    def __init__(self, settings):
        self.settings = settings

    async def converse(self, pcm16k: bytes, tools: MCPConnection) -> VoiceTurn:
        raise NotImplementedError("Wire the self-hosted model in here")
