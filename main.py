"""
main.py — Orquestador principal de AppInterprete.

Arquitectura:
  - Dos canales independientes (forward y return) ejecutándose como
    asyncio.Tasks.
  - Cada canal: AudioCapture -> AIPipeline -> AudioPlayback.
  - Signal handlers para graceful shutdown.
"""

import asyncio
import logging
import signal
import sys
import time
from typing import Optional

from audio_handler import (
    AudioCapture,
    AudioPlayback,
    encontrar_indices,
    elegir_dispositivos_interactivo,
)
from ai_engine import AIPipeline
from config import AppConfig


logger = logging.getLogger(__name__)


class AppInterprete:
    """Orquestador principal de la aplicación."""

    def __init__(self, config: Optional[AppConfig] = None) -> None:
        self.config = config or AppConfig.from_env()
        self._running = False
        self._tasks: list[asyncio.Task] = []
        self._pipelines: dict[str, AIPipeline] = {}

        # Colas
        # Forward: mic_fisico -> pipeline -> mic_virtual
        self._queue_forward_in: asyncio.Queue = asyncio.Queue(
            maxsize=self.config.max_queue_size
        )
        self._queue_forward_out: asyncio.Queue = asyncio.Queue(
            maxsize=self.config.max_queue_size
        )
        # Return: altavoz_virtual -> pipeline -> auriculares
        self._queue_return_in: asyncio.Queue = asyncio.Queue(
            maxsize=self.config.max_queue_size
        )
        self._queue_return_out: asyncio.Queue = asyncio.Queue(
            maxsize=self.config.max_queue_size
        )

        self._setup_devices()

    def _setup_devices(self) -> None:
        """Descubre dispositivos de audio."""
        indices = encontrar_indices(
            mic_virtual_pattern=self.config.mic_virtual_pattern,
            speaker_virtual_pattern=self.config.speaker_virtual_pattern,
        )

        if indices["mic_virtual"] is None or indices["altavoz_virtual"] is None:
            logger.warning(
                "Dispositivos virtuales no detectados. "
                "Iniciando selección manual..."
            )
            indices = elegir_dispositivos_interactivo()

        self.config.device_indices = indices

        # Validar dispositivos críticos
        if indices["mic_fisico"] is None:
            logger.warning("Micrófono físico no detectado. El canal de ida no funcionará.")
        if indices["auriculares_fisicos"] is None:
            logger.warning("Auriculares físicos no detectados. El canal de vuelta no funcionará.")

    async def _forward_channel(self) -> None:
        await self._ejecutar_canal(
            nombre="ida",
            source_idx="mic_fisico",
            sink_idx="mic_virtual",
            queue_in=self._queue_forward_in,
            queue_out=self._queue_forward_out,
            idioma_origen=self.config.idioma_origen_ida,
            idioma_destino=self.config.idioma_destino_ida,
        )
    
    async def _return_channel(self) -> None:
        await self._ejecutar_canal(
            nombre="vuelta",
            source_idx="altavoz_virtual",
            sink_idx="auriculares_fisicos",
            queue_in=self._queue_return_in,
            queue_out=self._queue_return_out,
            idioma_origen=self.config.idioma_origen_vuelta,
            idioma_destino=self.config.idioma_destino_vuelta,
        )
    
    async def _ejecutar_canal(
        self,
        nombre: str,
        source_idx: str,
        sink_idx: str,
        queue_in: asyncio.Queue,
        queue_out: asyncio.Queue,
        idioma_origen: str,
        idioma_destino: str,
    ) -> None:
        """Ejecuta un canal completo: captura → pipeline IA → reproducción."""
        indices = self.config.device_indices
        sr = indices.get("sample_rate") or self.config.sample_rate
        
        if indices.get(source_idx) is None or indices.get(sink_idx) is None:
            logger.error("Dispositivos del canal %s no disponibles.", nombre)
            return
        
        pipeline_config = {
            "vad_silence_seconds": self.config.vad_silence_seconds,
            "vad_speech_threshold": self.config.vad_speech_threshold,
            "max_segment_seconds": self.config.max_segment_seconds,
            "sample_rate": sr,
            "chunk_size": self.config.chunk,
            "idioma_origen": idioma_origen,
            "idioma_destino": idioma_destino,
            "modelo_stt": self.config.whisper_model,
            "modelo_traduccion": "gpt-4o-mini",
            "translator": self.config.translator,
            "api_key_elevenlabs": None,
            "tts_engine": self.config.tts_engine,
            "pyttsx3_rate": self.config.pyttsx3_rate,
            "allow_remote_services": self.config.allow_remote_services,
            "max_api_retries": self.config.max_api_retries,
            "api_timeout_seconds": self.config.api_timeout_seconds,
            "stage_queue_size": self.config.max_queue_size,
        }
        
        pipeline = AIPipeline(pipeline_config)
        self._pipelines[nombre] = pipeline
        
        capture = AudioCapture(
            device_index=indices[source_idx],
            sample_rate=sr,
            chunk=self.config.chunk,
            queue=queue_in,
        )
        playback = AudioPlayback(
            device_index=indices[sink_idx],
            sample_rate=sr,
            chunk=self.config.chunk,
            queue=queue_out,
        )
        
        try:
            capture.start()
            playback.start()
            logger.info("Canal %s iniciado: %s → IA → %s", nombre, source_idx, sink_idx)
            await pipeline.procesar(queue_in, queue_out)
        except Exception as exc:
            logger.exception("Error en canal %s: %s", nombre, exc)
        finally:
            self._pipelines.pop(nombre, None)
            capture.stop()
            playback.stop()

    async def _health_monitor(self) -> None:
        """Monitorea el estado de las colas y la salud del sistema."""
        ultimo_log_metricas = 0.0
        while self._running:
            await asyncio.sleep(2.0)

            sizes = {
                "forward_in": self._queue_forward_in.qsize(),
                "forward_out": self._queue_forward_out.qsize(),
                "return_in": self._queue_return_in.qsize(),
                "return_out": self._queue_return_out.qsize(),
            }

            max_size = self.config.max_queue_size
            for name, size in sizes.items():
                if max_size > 0 and size >= max(1, int(max_size * 0.8)):
                    logger.warning(
                        "Cola %s cerca del límite: %d/%d elementos.",
                        name,
                        size,
                        max_size,
                    )

            ahora = time.monotonic()
            if ahora - ultimo_log_metricas >= self.config.metrics_log_interval_seconds:
                for nombre, pipeline in self._pipelines.items():
                    logger.info("Métricas canal %s: %s", nombre, pipeline.snapshot_metrics())
                ultimo_log_metricas = ahora

    async def run(self) -> None:
        """Punto de entrada principal. Lanza todos los canales y monitores."""
        self._running = True

        # Registrar signal handlers para graceful shutdown
        loop = asyncio.get_running_loop()

        def _hacer_handler(s):
            loop.add_signal_handler(s, lambda: asyncio.create_task(self.shutdown()))
        
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                _hacer_handler(sig)
            except (NotImplementedError, RuntimeError):
                if hasattr(signal, "SIGBREAK"):
                    try:
                        _hacer_handler(signal.SIGBREAK)
                    except (NotImplementedError, RuntimeError):
                        pass
                break

        logger.info("=" * 50)
        logger.info("AppInterprete iniciando...")
        logger.info("Config: %s", self.config.to_dict())
        logger.info("=" * 50)

        if sys.platform == "win32":
            logger.info(
                "Usa Ctrl+Break (o cierra la ventana) para detener."
            )
        else:
            logger.info("Usa Ctrl+C para detener.")

        # Lanzar tasks de los canales
        forward_task = asyncio.create_task(
            self._forward_channel(), name="forward_channel"
        )
        return_task = asyncio.create_task(
            self._return_channel(), name="return_channel"
        )
        health_task = asyncio.create_task(
            self._health_monitor(), name="health_monitor"
        )

        self._tasks = [forward_task, return_task, health_task]

        try:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        except asyncio.CancelledError:
            logger.info("Tareas canceladas.")
        finally:
            await self.shutdown()

    async def shutdown(self) -> None:
        """Detiene todo de forma ordenada."""
        if not self._running:
            return
        self._running = False

        logger.info("Deteniendo AppInterprete...")

        # Cancelar todas las tareas
        for task in self._tasks:
            if not task.done():
                task.cancel()

        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)

        logger.info("AppInterprete detenido.")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
        datefmt="%H:%M:%S",
    )

    # En Windows, configurar el event loop policy para subprocess (opcional)
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    try:
        app = AppInterprete()
        asyncio.run(app.run())
    except KeyboardInterrupt:
        logger.info("Interrupción por teclado.")
    except Exception as exc:
        logger.exception("Error fatal: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
