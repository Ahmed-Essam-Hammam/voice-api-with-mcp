from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from ..mcp_block import MCPConnection


@dataclass
class AudioResult:
    data: bytes
    mime_type: str  # e.g. "audio/wav"


@dataclass
class ToolCallRecord:
    name: str
    args: dict
    result: str
    is_error: bool = False


@dataclass
class VoiceTurn:
    audio: AudioResult
    user_transcript: str = ""
    reply_text: str = ""
    tool_calls: list[ToolCallRecord] = field(default_factory=list)


class VoiceModel(ABC):
    """
    THE VOICE MODEL BLOCK (speech in -> speech out).

    Contract:
      * input:  raw little-endian 16-bit mono PCM at 16 kHz (already normalised by the API)
      * tools:  an open MCP connection; the model may call `tools.call_tool(...)` any number of times
      * output: a VoiceTurn containing the spoken reply as audio

    Gemini Live does tool-calling natively. A future self-hosted model that can't do that
    must orchestrate it internally (e.g. its own ASR -> LLM with tools -> TTS).
    """

    @abstractmethod
    async def converse(self, pcm16k: bytes, tools: MCPConnection) -> VoiceTurn: ...
