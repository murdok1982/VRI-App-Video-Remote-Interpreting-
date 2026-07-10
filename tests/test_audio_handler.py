import asyncio
import unittest

from audio_handler import AudioCapture, AudioPlayback, PA_CONTINUE


class _LoopStub:
    def call_soon_threadsafe(self, func, data):
        func(data)


class AudioHandlerTests(unittest.IsolatedAsyncioTestCase):
    def test_capture_callback_devuelve_contrato_y_encola_audio(self) -> None:
        queue: asyncio.Queue = asyncio.Queue(maxsize=1)
        capture = AudioCapture(device_index=0, queue=queue, loop=_LoopStub())

        result = capture._callback(b"abc", 0, None, None)

        self.assertEqual(result, (None, PA_CONTINUE))
        self.assertEqual(queue.get_nowait(), b"abc")

    def test_playback_callback_rellena_con_silencio(self) -> None:
        playback = AudioPlayback(device_index=0)
        playback._thread_buffer.append(b"\x01\x00\x02\x00")

        data, status = playback._callback(None, 4, None, None)

        self.assertEqual(status, PA_CONTINUE)
        self.assertEqual(len(data), 8)
        self.assertEqual(data[:4], b"\x01\x00\x02\x00")
        self.assertEqual(data[4:], b"\x00\x00\x00\x00")

    async def test_consumer_descarta_audio_antiguo_cuando_satura(self) -> None:
        queue: asyncio.Queue = asyncio.Queue()
        playback = AudioPlayback(device_index=0, queue=queue)
        playback._max_buffered_chunks = 1
        playback._running = True

        consumer = asyncio.create_task(playback._consume_queue())
        try:
            await queue.put(b"old")
            await queue.put(b"new")
            await asyncio.sleep(0.05)
        finally:
            playback._running = False
            consumer.cancel()
            await asyncio.gather(consumer, return_exceptions=True)

        self.assertEqual(list(playback._thread_buffer), [b"new"])