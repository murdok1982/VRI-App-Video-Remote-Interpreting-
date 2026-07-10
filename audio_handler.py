"""
audio_handler.py — Manejo de audio con PyAudio y asyncio.

Define dos canales independientes en paralelo:
    - Canal de Ida (Forward):  Micrófono físico → procesamiento → Micrófono virtual
    - Canal de Vuelta (Return): Altavoz virtual → procesamiento → Auriculares físicos
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from typing import Any, Optional

try:
    import pyaudio as _pyaudio
except ImportError:
    _pyaudio = None

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Constantes de audio
# ─────────────────────────────────────────────
SAMPLE_RATE: int = 16000
FORMAT: int = getattr(_pyaudio, "paInt16", 8)
CHANNELS: int = 1
CHUNK: int = 1024
PA_CONTINUE: int = getattr(_pyaudio, "paContinue", 0)


def _require_pyaudio() -> Any:
    if _pyaudio is None:
        raise RuntimeError(
            "PyAudio no está instalado. Instala las dependencias con 'pip install -r requirements.txt'."
        )
    return _pyaudio


# ─────────────────────────────────────────────
# 1. Listar dispositivos
# ─────────────────────────────────────────────
def listar_dispositivos() -> list[dict]:
    pyaudio = _require_pyaudio()
    pa = pyaudio.PyAudio()
    dispositivos: list[dict] = []
    try:
        for i in range(pa.get_device_count()):
            info = pa.get_device_info_by_index(i)
            entry = {
                "index": info["index"],
                "name": info["name"],
                "max_input_channels": info["maxInputChannels"],
                "max_output_channels": info["maxOutputChannels"],
                "default_sample_rate": info["defaultSampleRate"],
            }
            dispositivos.append(entry)
    finally:
        pa.terminate()

    # Tabla formateada
    sep = "-" * 100
    print(sep)
    print(
        f"{'Índice':<8}{'Nombre':<42}{'In Ch':<8}{'Out Ch':<8}{'Sample Rate':<12}"
    )
    print(sep)
    for d in dispositivos:
        print(
            f"{d['index']:<8}{d['name']:<42}{d['max_input_channels']:<8}"
            f"{d['max_output_channels']:<8}{d['default_sample_rate']:<12.0f}"
        )
    print(sep)
    return dispositivos


# ─────────────────────────────────────────────
# 2. Encontrar índices automáticamente
# ─────────────────────────────────────────────
def encontrar_indices(
    mic_virtual_pattern: str = "CABLE Input",
    speaker_virtual_pattern: str = "CABLE Output",
) -> dict:
    pyaudio = _require_pyaudio()
    pa = pyaudio.PyAudio()
    dispositivos: list[dict] = []
    try:
        for i in range(pa.get_device_count()):
            info = pa.get_device_info_by_index(i)
            dispositivos.append(
                {
                    "index": info["index"],
                    "name": info["name"],
                    "max_input_channels": info["maxInputChannels"],
                    "max_output_channels": info["maxOutputChannels"],
                    "default_sample_rate": info["defaultSampleRate"],
                }
            )
    finally:
        pa.terminate()

    resultado: dict = {
        "mic_fisico": None,
        "auriculares_fisicos": None,
        "mic_virtual": None,
        "altavoz_virtual": None,
        "sample_rate": SAMPLE_RATE,
    }

    for d in dispositivos:
        name: str = d["name"]

        # Micrófono virtual (CABLE Input)
        if mic_virtual_pattern in name and resultado["mic_virtual"] is None:
            resultado["mic_virtual"] = d["index"]
            resultado["sample_rate"] = int(d["default_sample_rate"])
            logger.info("Mic virtual encontrado: índice %d — %s", d["index"], name)

        # Altavoz virtual (CABLE Output)
        if speaker_virtual_pattern in name and resultado["altavoz_virtual"] is None:
            resultado["altavoz_virtual"] = d["index"]
            logger.info("Altavoz virtual encontrado: índice %d — %s", d["index"], name)

        # Micrófono físico (entrada, no virtual)
        if (
            d["max_input_channels"] > 0
            and mic_virtual_pattern not in name
            and speaker_virtual_pattern not in name
            and resultado["mic_fisico"] is None
        ):
            resultado["mic_fisico"] = d["index"]
            logger.info("Mic físico encontrado: índice %d — %s", d["index"], name)

        # Auriculares físicos (salida, no virtual)
        if (
            d["max_output_channels"] > 0
            and mic_virtual_pattern not in name
            and speaker_virtual_pattern not in name
            and resultado["auriculares_fisicos"] is None
        ):
            resultado["auriculares_fisicos"] = d["index"]
            logger.info(
                "Auriculares físicos encontrados: índice %d — %s", d["index"], name
            )

    # Advertencias si algo no se encontró
    if resultado["mic_fisico"] is None:
        logger.warning("No se encontró un micrófono físico.")
    if resultado["auriculares_fisicos"] is None:
        logger.warning("No se encontraron auriculares físicos.")
    if resultado["mic_virtual"] is None:
        logger.warning(
            "No se encontró el micrófono virtual CABLE Input. "
            "¿Está instalado VB-CABLE?"
        )
    if resultado["altavoz_virtual"] is None:
        logger.warning(
            "No se encontró el altavoz virtual CABLE Output. "
            "¿Está instalado VB-CABLE?"
        )

    return resultado


# ─────────────────────────────────────────────
# 3. Selección interactiva de dispositivos
# ─────────────────────────────────────────────
def elegir_dispositivos_interactivo() -> dict:
    """Permite al usuario elegir manualmente los índices desde la terminal."""
    dispositivos = listar_dispositivos()

    def _preguntar(label: str, key: str) -> None:
        while True:
            try:
                idx = int(input(f"  Índice para {label}: ").strip())
                if any(d["index"] == idx for d in dispositivos):
                    resultado[key] = idx
                    return
                print("  Índice no válido. Intenta de nuevo.")
            except ValueError:
                print("  Debes introducir un número.")

    resultado: dict = {
        "mic_fisico": None,
        "auriculares_fisicos": None,
        "mic_virtual": None,
        "altavoz_virtual": None,
        "sample_rate": SAMPLE_RATE,
    }

    print("\nSelecciona los dispositivos manualmente:\n")
    _preguntar("micrófono físico", "mic_fisico")
    _preguntar("auriculares físicos", "auriculares_fisicos")
    _preguntar("micrófono virtual (CABLE Input)", "mic_virtual")
    _preguntar("altavoz virtual (CABLE Output)", "altavoz_virtual")

    while True:
        try:
            sr = int(input("  Sample rate (ej. 16000): ").strip())
            if sr > 0:
                resultado["sample_rate"] = sr
                break
        except ValueError:
            pass

    return resultado


# ─────────────────────────────────────────────
# 4. AudioCapture — graba desde un dispositivo
# ─────────────────────────────────────────────
class AudioCapture:
    """Captura audio desde un dispositivo de entrada vía PyAudio en modo callback.

    Los fragmentos de audio se encolan en una asyncio.Queue para su
    procesamiento asíncrono posterior.
    """

    def __init__(
        self,
        device_index: int,
        sample_rate: int = SAMPLE_RATE,
        chunk: int = CHUNK,
        queue: asyncio.Queue = None,
        loop: asyncio.AbstractEventLoop = None,
    ) -> None:
        self.device_index = device_index
        self.sample_rate = sample_rate
        self.chunk = chunk
        self.queue: asyncio.Queue = queue or asyncio.Queue()
        self.loop: asyncio.AbstractEventLoop = loop or asyncio.get_event_loop()
        self._pyaudio = None
        self._stream = None

    def _callback(self, in_data: bytes, frame_count: int, time_info, status) -> tuple:
        """Callback de PyAudio — se ejecuta en un hilo separado."""
        _ = frame_count, time_info, status
        try:
            self.loop.call_soon_threadsafe(self._put_safe, in_data)
        except Exception as exc:
            logger.error("Error en callback de captura: %s", exc)
        return (None, PA_CONTINUE)

    def _put_safe(self, data: bytes) -> None:
        try:
            self.queue.put_nowait(data)
        except asyncio.QueueFull:
            try:
                self.queue.get_nowait()
                self.queue.put_nowait(data)
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                logger.warning("Cola llena — descartando chunk de audio")

    def start(self) -> None:
        """Abre el stream de entrada en modo callback."""
        pyaudio = _require_pyaudio()
        if self._stream is not None:
            logger.warning("AudioCapture ya está iniciado.")
            return
        try:
            self._pyaudio = pyaudio.PyAudio()
            self._stream = self._pyaudio.open(
                format=FORMAT,
                channels=CHANNELS,
                rate=self.sample_rate,
                input=True,
                input_device_index=self.device_index,
                frames_per_buffer=self.chunk,
                stream_callback=self._callback,
            )
            logger.info(
                "AudioCapture iniciado — device %d, %d Hz, chunk %d",
                self.device_index,
                self.sample_rate,
                self.chunk,
            )
        except OSError as exc:
            logger.error("Error al abrir stream de captura: %s", exc)
            self._cleanup()
            raise
        except Exception as exc:
            logger.error("Error inesperado en AudioCapture.start: %s", exc)
            self._cleanup()
            raise

    def stop(self) -> None:
        """Cierra el stream de audio."""
        self._cleanup()
        logger.info("AudioCapture detenido.")

    def _cleanup(self) -> None:
        if self._stream is not None:
            try:
                if self._stream.is_active():
                    self._stream.stop_stream()
                self._stream.close()
            except Exception as exc:
                logger.error("Error cerrando stream de captura: %s", exc)
            self._stream = None
        if self._pyaudio is not None:
            try:
                self._pyaudio.terminate()
            except Exception as exc:
                logger.error("Error terminando PyAudio (captura): %s", exc)
            self._pyaudio = None


# ─────────────────────────────────────────────
# 5. AudioPlayback — reproduce en un dispositivo
# ─────────────────────────────────────────────
class AudioPlayback:
    """Reproduce audio en un dispositivo de salida vía PyAudio en modo callback.

    Los fragmentos se obtienen de una asyncio.Queue. Si la cola está vacía
    se devuelve silencio (b'') en lugar de bloquear.
    """

    def __init__(
        self,
        device_index: int,
        sample_rate: int = SAMPLE_RATE,
        chunk: int = CHUNK,
        queue: asyncio.Queue = None,
    ) -> None:
        self.device_index = device_index
        self.sample_rate = sample_rate
        self.chunk = chunk
        self.queue: asyncio.Queue = queue or asyncio.Queue()
        self._pyaudio = None
        self._stream = None
        self._thread_buffer: deque = deque()
        self._pending_audio = bytearray()
        self._max_buffered_chunks = 8
        self._running: bool = False
        self._consumer_task: Optional[asyncio.Task] = None

    def _callback(self, in_data, frame_count: int, time_info, status) -> tuple:
        """Callback de PyAudio — extrae datos del buffer thread-safe."""
        _ = in_data, frame_count, time_info, status
        bytes_requeridos = frame_count * 2

        while len(self._pending_audio) < bytes_requeridos:
            try:
                self._pending_audio.extend(self._thread_buffer.popleft())
            except IndexError:
                break

        if len(self._pending_audio) >= bytes_requeridos:
            data = bytes(self._pending_audio[:bytes_requeridos])
            del self._pending_audio[:bytes_requeridos]
        else:
            data = bytes(self._pending_audio)
            self._pending_audio.clear()
            data += b"\x00" * (bytes_requeridos - len(data))

        return (data, PA_CONTINUE)

    async def _consume_queue(self) -> None:
        """Transfiere datos de asyncio.Queue al buffer thread-safe del callback."""
        while self._running:
            try:
                data = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                if len(self._thread_buffer) >= self._max_buffered_chunks:
                    self._thread_buffer.popleft()
                    logger.warning(
                        "Buffer de reproducción saturado — descartando audio antiguo"
                    )
                self._thread_buffer.append(data)
            except asyncio.TimeoutError:
                continue
            except Exception as exc:
                logger.error("Error en consumer de AudioPlayback: %s", exc)

    def start(self) -> None:
        """Abre el stream de salida en modo callback."""
        pyaudio = _require_pyaudio()
        if self._stream is not None:
            logger.warning("AudioPlayback ya está iniciado.")
            return
        self._running = True
        try:
            self._pyaudio = pyaudio.PyAudio()
            self._stream = self._pyaudio.open(
                format=FORMAT,
                channels=CHANNELS,
                rate=self.sample_rate,
                output=True,
                output_device_index=self.device_index,
                frames_per_buffer=self.chunk,
                stream_callback=self._callback,
            )
            self._consumer_task = asyncio.create_task(
                self._consume_queue(),
                name=f"AudioPlayback-consumer-{self.device_index}",
            )
            logger.info(
                "AudioPlayback iniciado — device %d, %d Hz, chunk %d",
                self.device_index,
                self.sample_rate,
                self.chunk,
            )
        except OSError as exc:
            logger.error("Error al abrir stream de reproducción: %s", exc)
            self._cleanup()
            raise
        except Exception as exc:
            logger.error("Error inesperado en AudioPlayback.start: %s", exc)
            self._cleanup()
            raise

    def stop(self) -> None:
        """Cierra el stream de audio."""
        self._running = False
        if self._consumer_task is not None and not self._consumer_task.done():
            self._consumer_task.cancel()
        self._cleanup()
        logger.info("AudioPlayback detenido.")

    def _cleanup(self) -> None:
        self._thread_buffer.clear()
        self._pending_audio.clear()
        if self._stream is not None:
            try:
                if self._stream.is_active():
                    self._stream.stop_stream()
                self._stream.close()
            except Exception as exc:
                logger.error("Error cerrando stream de reproducción: %s", exc)
            self._stream = None
        if self._pyaudio is not None:
            try:
                self._pyaudio.terminate()
            except Exception as exc:
                logger.error("Error terminando PyAudio (reproducción): %s", exc)
            self._pyaudio = None


# ─────────────────────────────────────────────
# 6. Bloque principal (diagnóstico rápido)
# ─────────────────────────────────────────────
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
    )
    print("=== AUDIO HANDLER — Diagnóstico de dispositivos ===\n")
    listar_dispositivos()
    print("\n=== Búsqueda automática de dispositivos ===\n")
    indices = encontrar_indices()
    print("\nResultado:")
    for k, v in indices.items():
        print(f"  {k}: {v}")
