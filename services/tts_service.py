"""
Text-to-speech helpers for web voice feedback.

The web UI asks the Python backend to synthesize MP3 bytes with gTTS, then
plays the returned audio in the browser.
"""

from functools import lru_cache
from io import BytesIO

try:
    from gtts import gTTS

    GTTS_AVAILABLE = True
    _GTTS_IMPORT_ERROR = None
except ImportError as exc:
    GTTS_AVAILABLE = False
    _GTTS_IMPORT_ERROR = exc


MAX_TTS_CHARS = 300


class TTSUnavailableError(RuntimeError):
    """Raised when gTTS is not installed in the active Python environment."""


def normalize_tts_text(text: str) -> str:
    """Normalize and limit text before sending it to gTTS."""
    return " ".join(str(text or "").split())[:MAX_TTS_CHARS]


def synthesize_speech_mp3(text: str, lang: str = "fr", slow: bool = False) -> bytes:
    """
    Generate MP3 bytes with gTTS.

    Args:
        text: Text to pronounce.
        lang: gTTS language code.
        slow: Whether to use the slower gTTS voice.

    Returns:
        MP3 audio bytes.
    """
    normalized_text = normalize_tts_text(text)
    if not normalized_text:
        raise ValueError("text is required")

    if not GTTS_AVAILABLE:
        raise TTSUnavailableError(f"gTTS is not available: {_GTTS_IMPORT_ERROR}")

    return _synthesize_speech_mp3_cached(normalized_text, lang, slow)


@lru_cache(maxsize=128)
def _synthesize_speech_mp3_cached(text: str, lang: str, slow: bool) -> bytes:
    audio_buffer = BytesIO()
    tts = gTTS(text=text, lang=lang, slow=slow)
    tts.write_to_fp(audio_buffer)
    return audio_buffer.getvalue()
