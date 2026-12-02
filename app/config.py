from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


def _csv(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Auth / limits
    api_tokens: str = ""
    max_audio_seconds: int = 60
    request_timeout_s: float = 90.0
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Voice model block
    voice_model: str = "gemini_live"
    gemini_api_key: str = ""
    gemini_live_model: str = "gemini-3.8-live"
    gemini_voice: str = "Puck"
    gemini_tool_behavior: str = "BLOCKING"  # BLOCKING | NON_BLOCKING | "" (omit)
    gemini_turn_mode: str = "manual"  # manual | auto
    system_prompt: str = (
        "You are a helpful voice assistant. Use the available tools whenever they can "
        "answer the question. Keep spoken answers short."
    )

    # MCP block
    mcp_block: str = "default"
    mcp_transport: str = "stdio"  # stdio | http
    mcp_command: str = ""
    mcp_args: str = ""
    mcp_url: str = "http://localhost:8001/mcp"
    mcp_auth_token: str = ""
    mcp_tool_allowlist: str = ""
    mcp_tool_timeout_s: float = 20.0

    @property
    def token_list(self) -> list[str]:
        return _csv(self.api_tokens)

    @property
    def cors_origin_list(self) -> list[str]:
        return _csv(self.cors_origins)

    @property
    def tool_allowlist(self) -> list[str]:
        return _csv(self.mcp_tool_allowlist)


@lru_cache
def get_settings() -> Settings:
    return Settings()
