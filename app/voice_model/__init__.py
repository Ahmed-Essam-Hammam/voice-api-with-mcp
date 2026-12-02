from ..config import Settings
from ..loader import load_class
from .base import AudioResult, ToolCallRecord, VoiceModel, VoiceTurn

__all__ = ["AudioResult", "ToolCallRecord", "VoiceModel", "VoiceTurn", "build_voice_model"]


def build_voice_model(settings: Settings) -> VoiceModel:
    name = settings.voice_model.strip()
    if ":" in name:  # custom class: "my_pkg.my_module:MyModel"
        return load_class(name)(settings)
    if name == "gemini_live":
        from .gemini_live import GeminiLiveModel

        return GeminiLiveModel(settings)
    if name == "selfhosted":
        from .selfhosted import SelfHostedVoiceModel

        return SelfHostedVoiceModel(settings)
    if name == "mock":
        from .mock import MockVoiceModel

        return MockVoiceModel()
    raise ValueError(f"Unknown VOICE_MODEL '{name}'")
