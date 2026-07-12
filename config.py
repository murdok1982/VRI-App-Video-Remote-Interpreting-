"""
config.py — Configuración centralizada de AppInterprete.
"""

import os
from dataclasses import dataclass, field


SAMPLE_RATE: int = 16000
CHANNELS: int = 1
CHUNK: int = 1024

VAD_SILENCE_SECONDS: float = 0.5      # segundos de silencio para segmentar
VAD_SPEECH_THRESHOLD: float = 0.5     # probabilidad mínima para considerar voz
MAX_SEGMENT_SECONDS: float = 12.0     # evita crecer el buffer sin límite
WHISPER_MODEL: str = "base"          # tiny | base | small | medium | large-v3

TRANSLATOR: str = "gpt"             # "gpt" | "deepl"
TTS_ENGINE: str = "kokoro"          # "kokoro" | "elevenlabs" | "pyttsx3"
PYTTSX3_RATE: int = 170

IDIOMA_ORIGEN_IDA: str = "es"
IDIOMA_DESTINO_IDA: str = "en"
IDIOMA_ORIGEN_VUELTA: str = "en"
IDIOMA_DESTINO_VUELTA: str = "es"

MAX_QUEUE_SIZE: int = 20
ALLOW_REMOTE_SERVICES: bool = True
MAX_API_RETRIES: int = 3
API_TIMEOUT_SECONDS: float = 15.0
METRICS_LOG_INTERVAL_SECONDS: float = 10.0

MIC_VIRTUAL_PATTERN: str = "CABLE Input"
SPEAKER_VIRTUAL_PATTERN: str = "CABLE Output"


@dataclass
class AppConfig:
    sample_rate: int = SAMPLE_RATE
    channels: int = CHANNELS
    chunk: int = CHUNK
    vad_silence_seconds: float = VAD_SILENCE_SECONDS
    vad_speech_threshold: float = VAD_SPEECH_THRESHOLD
    max_segment_seconds: float = MAX_SEGMENT_SECONDS
    whisper_model: str = WHISPER_MODEL
    translator: str = TRANSLATOR
    tts_engine: str = TTS_ENGINE
    pyttsx3_rate: int = PYTTSX3_RATE
    idioma_origen_ida: str = IDIOMA_ORIGEN_IDA
    idioma_destino_ida: str = IDIOMA_DESTINO_IDA
    idioma_origen_vuelta: str = IDIOMA_ORIGEN_VUELTA
    idioma_destino_vuelta: str = IDIOMA_DESTINO_VUELTA
    max_queue_size: int = MAX_QUEUE_SIZE
    allow_remote_services: bool = ALLOW_REMOTE_SERVICES
    max_api_retries: int = MAX_API_RETRIES
    api_timeout_seconds: float = API_TIMEOUT_SECONDS
    metrics_log_interval_seconds: float = METRICS_LOG_INTERVAL_SECONDS
    mic_virtual_pattern: str = MIC_VIRTUAL_PATTERN
    speaker_virtual_pattern: str = SPEAKER_VIRTUAL_PATTERN
    device_indices: dict = field(default_factory=dict)

    @staticmethod
    def from_env() -> "AppConfig":
        allow_remote_services = os.getenv("APP_ALLOW_REMOTE_SERVICES", "true")
        vad_silence_seconds = float(
            os.getenv(
                "APP_VAD_SILENCE_SECONDS",
                os.getenv("APP_VAD_THRESHOLD", str(VAD_SILENCE_SECONDS)),
            )
        )
        return AppConfig(
            sample_rate=int(os.getenv("APP_SAMPLE_RATE", str(SAMPLE_RATE))),
            chunk=int(os.getenv("APP_CHUNK", str(CHUNK))),
            max_queue_size=int(os.getenv("APP_MAX_QUEUE_SIZE", str(MAX_QUEUE_SIZE))),
            vad_silence_seconds=vad_silence_seconds,
            vad_speech_threshold=float(
                os.getenv("APP_VAD_SPEECH_THRESHOLD", str(VAD_SPEECH_THRESHOLD))
            ),
            max_segment_seconds=float(
                os.getenv("APP_MAX_SEGMENT_SECONDS", str(MAX_SEGMENT_SECONDS))
            ),
            allow_remote_services=allow_remote_services.lower() in {"1", "true", "yes", "on"},
            max_api_retries=int(
                os.getenv("APP_MAX_API_RETRIES", str(MAX_API_RETRIES))
            ),
            api_timeout_seconds=float(
                os.getenv("APP_API_TIMEOUT_SECONDS", str(API_TIMEOUT_SECONDS))
            ),
            metrics_log_interval_seconds=float(
                os.getenv(
                    "APP_METRICS_LOG_INTERVAL_SECONDS",
                    str(METRICS_LOG_INTERVAL_SECONDS),
                )
            ),
            whisper_model=os.getenv("APP_WHISPER_MODEL", WHISPER_MODEL),
            translator=os.getenv("APP_TRANSLATOR", TRANSLATOR),
            tts_engine=os.getenv("APP_TTS_ENGINE", TTS_ENGINE),
            pyttsx3_rate=int(os.getenv("APP_PYTTSX3_RATE", str(PYTTSX3_RATE))),
            idioma_origen_ida=os.getenv("APP_IDIOMA_ORIGEN_IDA", IDIOMA_ORIGEN_IDA),
            idioma_destino_ida=os.getenv("APP_IDIOMA_DESTINO_IDA", IDIOMA_DESTINO_IDA),
            idioma_origen_vuelta=os.getenv("APP_IDIOMA_ORIGEN_VUELTA", IDIOMA_ORIGEN_VUELTA),
            idioma_destino_vuelta=os.getenv("APP_IDIOMA_DESTINO_VUELTA", IDIOMA_DESTINO_VUELTA),
            mic_virtual_pattern=os.getenv("APP_MIC_VIRTUAL_PATTERN", MIC_VIRTUAL_PATTERN),
            speaker_virtual_pattern=os.getenv("APP_SPEAKER_VIRTUAL_PATTERN", SPEAKER_VIRTUAL_PATTERN),
        )

    def to_dict(self) -> dict:
        return {
            "sample_rate": self.sample_rate,
            "channels": self.channels,
            "chunk": self.chunk,
            "max_queue_size": self.max_queue_size,
            "vad_silence_seconds": self.vad_silence_seconds,
            "vad_speech_threshold": self.vad_speech_threshold,
            "max_segment_seconds": self.max_segment_seconds,
            "allow_remote_services": self.allow_remote_services,
            "max_api_retries": self.max_api_retries,
            "api_timeout_seconds": self.api_timeout_seconds,
            "metrics_log_interval_seconds": self.metrics_log_interval_seconds,
            "whisper_model": self.whisper_model,
            "translator": self.translator,
            "tts_engine": self.tts_engine,
            "pyttsx3_rate": self.pyttsx3_rate,
            "idioma_origen_ida": self.idioma_origen_ida,
            "idioma_destino_ida": self.idioma_destino_ida,
            "idioma_origen_vuelta": self.idioma_origen_vuelta,
            "idioma_destino_vuelta": self.idioma_destino_vuelta,
            "mic_virtual_pattern": self.mic_virtual_pattern,
            "speaker_virtual_pattern": self.speaker_virtual_pattern,
            "device_indices": self.device_indices,
        }
