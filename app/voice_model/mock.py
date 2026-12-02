import math
import struct

from ..audio import pcm_to_wav
from ..mcp_block import MCPConnection
from .base import AudioResult, ToolCallRecord, VoiceModel, VoiceTurn


class MockVoiceModel(VoiceModel):
    """No API key needed. Calls the first MCP tool once and 'speaks' a beep. For UI/API dev."""

    async def converse(self, pcm16k: bytes, tools: MCPConnection) -> VoiceTurn:
        records, reply = [], "No tools available."
        if tools.tools:
            spec = tools.tools[0]
            args = {p: "hello" for p, d in spec.input_schema.get("properties", {}).items()
                    if p in spec.input_schema.get("required", []) and d.get("type") == "string"}
            try:
                result = await tools.call_tool(spec.name, args)
                records.append(ToolCallRecord(spec.name, args, result))
                reply = result
            except Exception as e:
                records.append(ToolCallRecord(spec.name, args, "error", True))
                reply = f"Tool failed: {type(e).__name__}"
        rate = 24000
        pcm = b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(rate // 2))
        return VoiceTurn(AudioResult(pcm_to_wav(pcm, rate), "audio/wav"), "(mock) hello", reply, records)
