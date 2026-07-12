import asyncio
import unittest

import numpy as np

from ai_engine import AIPipeline


class AIPipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_pipeline_end_to_end_with_stubs(self) -> None:
        pipeline = AIPipeline(
            {
                "sample_rate": 16000,
                "chunk_size": 1024,
                "vad_silence_seconds": 0.05,
                "max_segment_seconds": 1.0,
                "stage_queue_size": 2,
                "allow_remote_services": False,
            }
        )
        pipeline._detectar_voz = lambda chunk: chunk != b"\x00\x00" * 1024
        pipeline._transcribir = lambda audio: "hola"
        pipeline._traducir = lambda texto: ("hello", "bypass", 0)
        pipeline._sintetizar_voz = lambda texto: (b"audio", "stub", 0)

        queue_in: asyncio.Queue = asyncio.Queue()
        queue_out: asyncio.Queue = asyncio.Queue(maxsize=1)

        task = asyncio.create_task(pipeline.procesar(queue_in, queue_out))
        try:
            await queue_in.put(b"\x01\x00" * 1024)
            await queue_in.put(b"\x00\x00" * 1024)

            audio = await asyncio.wait_for(queue_out.get(), timeout=1.0)
            self.assertEqual(audio, b"audio")

            snapshot = pipeline.snapshot_metrics()
            self.assertEqual(snapshot["speech_segments"], 1)
            self.assertEqual(snapshot["successful_transcriptions"], 1)
            self.assertEqual(snapshot["successful_translations"], 1)
            self.assertEqual(snapshot["successful_syntheses"], 1)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    def test_normalizar_audio_resamplea_al_sample_rate_configurado(self) -> None:
        pipeline = AIPipeline({"sample_rate": 16000})
        audio = np.zeros(24000, dtype=np.float32)
        normalizado = pipeline._normalizar_audio(audio, 24000)
        self.assertEqual(len(normalizado), 16000)

    def test_put_audio_safe_reemplaza_el_fragmento_mas_antiguo(self) -> None:
        pipeline = AIPipeline({"sample_rate": 16000})
        queue: asyncio.Queue = asyncio.Queue(maxsize=1)
        queue.put_nowait(b"old")

        inserted = pipeline._put_audio_safe(queue, b"new")

        self.assertFalse(inserted)
        self.assertEqual(queue.get_nowait(), b"new")

    def test_traduccion_en_modo_privado_hace_bypass(self) -> None:
        pipeline = AIPipeline({"allow_remote_services": False})
        texto, provider, retries = pipeline._traducir("secreto")
        self.assertEqual(texto, "secreto")
        self.assertEqual(provider, "bypass")
        self.assertEqual(retries, 0)

    def test_tts_fallback_usa_pyttsx3_si_kokoro_falla(self) -> None:
        pipeline = AIPipeline({"tts_engine": "kokoro"})
        pipeline._tts_kokoro = lambda _: (_ for _ in ()).throw(RuntimeError("boom"))
        pipeline._tts_pyttsx3 = lambda _: b"voice"

        audio, provider, retries = pipeline._sintetizar_voz("hola")

        self.assertEqual(audio, b"voice")
        self.assertEqual(provider, "pyttsx3")
        self.assertEqual(retries, 0)