# Arquitectura de AppInterprete

## Resumen

AppInterprete es un orquestador de dos canales de traducción en tiempo real para videollamadas:

- Canal de ida: voz local -> conferencia.
- Canal de vuelta: conferencia -> auriculares locales.

Cada canal tiene un pipeline de audio e IA independiente, lo que reduce acoplamiento y permite aislar degradaciones por dirección.

## Diagrama de alto nivel

```mermaid
flowchart TB
   subgraph Ida
      A1[Micrófono físico] --> A2[AudioCapture]
      A2 --> A3[Queue In]
      A3 --> A4[Segment Worker]
      A4 --> A5[STT Worker]
      A5 --> A6[Translation Worker]
      A6 --> A7[TTS Worker]
      A7 --> A8[Queue Out]
      A8 --> A9[AudioPlayback]
      A9 --> A10[Micrófono virtual]
   end

   subgraph Vuelta
      B1[Altavoz virtual] --> B2[AudioCapture]
      B2 --> B3[Queue In]
      B3 --> B4[Segment Worker]
      B4 --> B5[STT Worker]
      B5 --> B6[Translation Worker]
      B6 --> B7[TTS Worker]
      B7 --> B8[Queue Out]
      B8 --> B9[AudioPlayback]
      B9 --> B10[Auriculares físicos]
   end

   M[Health Monitor] --> Ida
   M --> Vuelta
```

## Componentes principales

### `main.py`

Responsabilidades:

- Construir la configuración global desde variables de entorno.
- Detectar y validar dispositivos de audio.
- Crear las colas principales por canal.
- Lanzar los dos canales y el monitor de salud.
- Cancelar tareas y coordinar el apagado ordenado.

### `audio_handler.py`

Responsabilidades:

- Abstraer captura y reproducción PyAudio.
- Aislar el contrato callback/hilo de PyAudio del código async.
- Aplicar política de descarte cuando una cola o buffer se satura.
- Permitir importar el módulo incluso si PyAudio no está instalado, fallando solo al intentar usarlo.

### `ai_engine.py`

Responsabilidades:

- Ejecutar un pipeline por etapas con colas internas desacopladas.
- Gestionar VAD, STT, traducción y TTS.
- Registrar métricas operativas por canal.
- Aplicar reintentos y fallback en proveedores remotos.

### `config.py`

Responsabilidades:

- Exponer una configuración tipada centralizada.
- Mantener compatibilidad con variables legacy.
- Gobernar privacidad, timeouts, reintentos y métricas.

## Diseño del pipeline

Cada `AIPipeline` crea cuatro workers internos:

1. `segment_worker`
  - Consume chunks PCM.
  - Ejecuta VAD.
  - Emite un `SpeechSegment` cuando detecta silencio o supera el límite duro de segmento.

2. `stt_worker`
  - Consume `SpeechSegment`.
  - Transcribe con Faster-Whisper en `asyncio.to_thread`.
  - Emite `TranscriptionResult`.

3. `translation_worker`
  - Consume `TranscriptionResult`.
  - Traduce usando GPT, DeepL o bypass.
  - Emite `TranslationResult`.

4. `tts_worker`
  - Consume `TranslationResult`.
  - Sintetiza audio final.
  - Encola el PCM final para reproducción.

## Decisiones de resiliencia

### 1. Desacoplamiento por colas internas

Motivo:

- Evitar que una etapa lenta bloquee por completo la captura de audio.

Consecuencia:

- Bajo presión, el sistema puede descartar trabajo antiguo en vez de congelarse indefinidamente.

### 2. Reintentos exponenciales en proveedores remotos

Se aplican a:

- OpenAI
- DeepL
- ElevenLabs

Política:

- Intentos configurables.
- Backoff exponencial simple.
- Fallback seguro al agotar reintentos.

### 3. Modo privado

Con `APP_ALLOW_REMOTE_SERVICES=false`:

- No se usan proveedores remotos.
- La traducción entra en bypass.
- ElevenLabs queda desactivado.

### 4. Resample explícito

Todo TTS se normaliza a:

- Mono
- `float32`
- Sample rate configurado

Esto evita artefactos al reproducir audio generado por motores con sample rate distinto.

## Métricas internas

Cada pipeline expone un snapshot con:

- `input_chunks`
- `speech_segments`
- `forced_flushes`
- `successful_transcriptions`
- `successful_translations`
- `successful_syntheses`
- `dropped_output_chunks`
- `dropped_stage_items`
- `retries`
- `errors`
- `avg_segment_seconds`
- `avg_stt_ms`
- `avg_translation_ms`
- `avg_tts_ms`

El `health_monitor` del orquestador las registra periódicamente.

## Backpressure y descarte

El sistema usa política `drop oldest` en tres sitios:

- Cola de captura.
- Colas internas del pipeline.
- Cola de salida y buffer de reproducción.

Razón:

- En audio interactivo es preferible perder segmentos antiguos antes que aumentar latencia indefinidamente.

## Estrategia de pruebas

La suite actual cubre:

- Compatibilidad backward de configuración.
- Pipeline end-to-end con stubs.
- Reensamblado de audio y padding.
- Saturación y reemplazo de colas.

Se eligió una estrategia sin dependencia de hardware para que el repo siga siendo verificable en CI o en entornos de desarrollo incompletos.

## Riesgos remanentes

- Los drivers virtuales siguen siendo la pieza más frágil del despliegue real.
- El rendimiento depende de CPU, red y proveedor remoto.
- Whisper en CPU puede ser insuficiente para conversaciones de ritmo alto en equipos modestos.

## Extensiones naturales

- Exportar métricas a Prometheus o JSONL.
- Añadir selección automática basada en perfil de dispositivo.
- Incorporar cancelación cooperativa dentro de llamadas de larga duración a proveedores externos.
│  │    _playback_return: AudioPlayback    # cola → auriculares         │  │
│  │    _pipeline_forward: AIPipeline      # es → en                    │  │
│  │    _pipeline_return: AIPipeline       # en → es                    │  │
│  │    _running: bool                                                   │  │
│  │                                                                     │  │
│  │  Colas:                                                            │  │
│  │    queue_mic_fisico: asyncio.Queue[bytes]                          │  │
│  │    queue_mic_virtual: asyncio.Queue[bytes]                         │  │
│  │    queue_altavoz_virtual: asyncio.Queue[bytes]                     │  │
│  │    queue_auriculares: asyncio.Queue[bytes]                         │  │
│  │                                                                     │  │
│  │  Métodos públicos:                                                 │  │
│  │    __init__()                                                      │  │
│  │    async run() -> None        # punto de entrada                  │  │
│  │    async shutdown() -> None   # graceful shutdown                  │  │
│  │                                                                     │  │
│  │  Métodos de tarea (internos):                                      │  │
│  │    async _forward_channel()                                        │  │
│  │      # 1. Inicia AudioCapture(queue_mic_fisico)                    │  │
│  │      # 2. Inicia AIPipeline es→en con esas colas                  │  │
│  │      # 3. Inicia AudioPlayback(queue_mic_virtual)                  │  │
│  │                                                                     │  │
│  │    async _return_channel()                                         │  │
│  │      # 1. Inicia AudioCapture(queue_altavoz_virtual)               │  │
│  │      # 2. Inicia AIPipeline en→es con esas colas                  │  │
│  │      # 3. Inicia AudioPlayback(queue_auriculares)                  │  │
│  │                                                                     │  │
│  │    async _health_monitor()                                         │  │
│  │      # Cada 2s verifica que colas no estén creciendo              │  │
│  │      # Si cola > MAX_QUEUE_SIZE * 2: alerta de latencia           │  │
│  │      # Si dispositivo desconectado: intenta reconexión             │  │
│  │                                                                     │  │
│  │  Diagrama de inicialización:                                       │  │
│  │    run()                                                            │  │
│  │      ├── config = AppSettings.load_from_env()                      │  │
│  │      ├── devices = AudioDeviceManager                             │  │
│  │      ├── Crear 4 colas asyncio.Queue(maxsize=MAX_QUEUE_SIZE)       │  │
│  │      ├── Crear captures/playbacks/pipelines                       │  │
│  │      ├── Registrar signal handlers (SIGINT, SIGTERM)               │  │
│  │      ├── Lanzar en paralelo:                                      │  │
│  │      │    ├── asyncio.create_task(_forward_channel())              │  │
│  │      │    ├── asyncio.create_task(_return_channel())               │  │
│  │      │    └── asyncio.create_task(_health_monitor())               │  │
│  │      └── await asyncio.gather(...)                                 │  │
│  └───────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Modelo de Concurrencia

### 3.1 Diagrama de Productores y Consumidores

```
  PRODUCTOR 1          COLA 1          CONSUMIDOR 1        COLA 2         CONSUMIDOR 2
┌─────────────┐    ┌───────────┐    ┌──────────────┐    ┌──────────┐    ┌──────────────┐
│ PyAudio      │───▶│ asyncio   │───▶│ VAD Silero   │───▶│ asyncio  │───▶│ Faster-      │
│ Callback     │    │ .Queue    │    │ (acumula     │    │ .Queue   │    │ Whisper      │
│ (hilo C)     │    │ max=10    │    │  segmentos)  │    │ max=10   │    │              │
└─────────────┘    └───────────┘    └──────────────┘    └──────────┘    └──────────────┘
                                                                              │
                                                                              ▼
                                          ┌──────────┐    ┌──────────────┐    │
                                     ┌───▶│ asyncio  │◀───│ GPT-4o /     │◀───┘
                                     │    │ .Queue   │    │ DeepL        │
                                     │    │ max=10   │    └──────────────┘
                                     │    └──────────┘
                                     │         │
                                     │         ▼
                                     │    ┌──────────────┐
                                     │    │ Kokoro-82M / │
                                     │    │ ElevenLabs   │
                                     │    └──────┬───────┘
                                     │           │
                                     │    ┌──────┴───────┐    ┌──────────┐    ┌────────────────┐
                                     │    │ asyncio       │───▶│ PyAudio  │───▶│ Dispositivo    │
                                     └────│ .Queue        │    │ Callback │    │ de salida      │
                                          │ max=10        │    │ (hilo C) │    │                │
                                          └──────────────┘    └──────────┘    └────────────────┘
```

### 3.2 Principios de Concurrencia

| Principio | Implementación |
|---|---|
| **No bloqueo** | PyAudio opera en modo callback (hilo C nativo). Las colas asyncio permiten que cada etapa avance sin esperar a la siguiente. |
| **Backpressure** | Cada `asyncio.Queue(maxsize=N)` frena al productor si el consumidor va lento. Si está llena, `put_nowait()` descarta el chunk más antiguo. |
| **Pipeline** | Cada worker es una `asyncio.Task` independiente. El pipeline tiene 4 workers por canal: VAD → STT → Translate → TTS. |
| **Latencia mínima** | VAD segmenta en cuanto detecta silencio ≥ 500 ms. Whisper procesa segmentos pequeños (~1-3s). TTS reproduce en cuanto recibe audio sintetizado. |
| **Parallelismo real** | Las etapas CPU-bound (Whisper, Kokoro) se ejecutan en `loop.run_in_executor(None, ...)` usando ThreadPoolExecutor para no bloquear el event loop. |
| **Dos canales independientes** | Cada canal (ida y vuelta) tiene su propio juego de 4 workers + 4 colas. No comparten recursos entre sí. |

### 3.3 Diagrama de Ciclo de Vida de una Task

```
      START
        │
        ▼
  ┌─────────────┐
  │ while(self.  │◀─────── shutdown_event.set()
  │ _running)    │
  └──────┬──────┘
         │
         ▼
  ┌─────────────┐
  │ await queue │ ←─── si timeout → check _running → loop
  │ .get()      │
  └──────┬──────┘
         │
         ▼
  ┌─────────────┐
  │ Procesar    │
  │ chunk       │
  └──────┬──────┘
         │
         ▼
  ┌─────────────┐
  │ await       │
  │ output_     │
  │ queue.put() │
  └──────┬──────┘
         │
         └─────────→ loop
```

---

## 4. Manejo de Errores

### 4.1 Estrategia General

| Escenario | Comportamiento |
|---|---|
| **Dispositivo de audio desconectado** | `AudioCapture.start()` detecta `IOError` desde PyAudio. Intenta reconexión cada 2s (hasta 5 intentos). Log warning. Si falla permanentemente, notifica al orquestador para shutdown parcial. |
| **Buffer overflow en cola** | `queue.put_nowait()` lanza `asyncio.QueueFull`. Se captura y se llama `queue.get_nowait()` para descartar el elemento más viejo (política "drop oldest"), luego reintenta el put. Se incrementa contador de latencia. |
| **Timeout en API (GPT/DeepL/ElevenLabs)** | Timeout de 10s por request. Si expira: reintento con backoff exponencial (1s, 2s, 4s, max 3). Si persiste: salta ese segmento y continúa con el siguiente. |
| **Whisper falla por audio corrupto** | Captura excepción, descarta segmento, log warning. El pipeline continúa. |
| **Error en inicialización de modelo** | `AIPipeline.start()` valida que todos los modelos carguen correctamente. Si falla alguno: lanza `InitError` con mensaje descriptivo. El orquestador propaga error a UI. |
| **Señal del sistema (Ctrl+C, SIGTERM)** | El orquestador captura `signal.SIGINT` y `signal.SIGTERM`. Ejecuta `shutdown()` que pone `_running=False`, setea shutdown_event, espera GRACEFUL_TIMEOUT segundos y luego cancela todas las tasks con `cancel()`. |

### 4.2 Diagrama de Flujo de Error/Recuperación

```
 ┌─────────────────────────────────────────────────────────────────┐
 │                       HEALTH_MONITOR                            │
 │  Cada 2 segundos:                                               │
 │                                                                  │
 │  ┌─────────────────────┐                                        │
 │  │ ¿Cola > MAX*2?     │─── Sí ──▶ Log warning + descartar      │
 │  └─────────┬───────────┘           chunks viejos                │
 │            │ No                                                  │
 │            ▼                                                    │
 │  ┌─────────────────────┐                                        │
 │  │ ¿Captura activa?   │─── No ──▶ Intentar reconexión          │
 │  └─────────┬───────────┘           cada 2s (max 5)             │
 │            │ Sí                                                 │
 │            ▼                                                    │
 │  ┌─────────────────────┐                                        │
 │  │ ¿Reproducción      │─── No ──▶ Intentar reconexión          │
 │  │ activa?             │                                        │
 │  └─────────┬───────────┘                                        │
 │            │ Sí                                                 │
 │            ▼                                                    │
 │  ┌─────────────────────┐                                        │
 │  │ Todo OK, dormir 2s  │                                        │
 │  └─────────────────────┘                                        │
 └─────────────────────────────────────────────────────────────────┘
```

### 4.3 Graceful Shutdown

```
shutdown()
│
├── 1. signal handler recibe SIGINT/SIGTERM
├── 2. self._running = False
├── 3. self._shutdown_event.set()   # notifica a todos los workers
├── 4. for captura in captures:
│       await captura.stop()        # cierra stream PyAudio
├── 5. for pipeline in pipelines:
│       await pipeline.stop()       # espera workers terminar
├── 6. for playback in playbacks:
│       await playback.stop()       # drena buffer, cierra stream
├── 7. pending = asyncio.all_tasks()
│       for task in pending:
│           task.cancel()
├── 8. await asyncio.gather(*pending, return_exceptions=True)
└── 9. "AppInterprete detenido."
```

---

## 5. Especificación de Interfaces

### 5.1 `config.py` — Interfaces

```
─── AudioDeviceManager ──────────────────────────────────────────────

  list_devices() → list[DeviceInfo]
    Devuelve todos los dispositivos PyAudio disponibles.

  find_mic_fisico() → int | None
    Busca dispositivo INPUT con nombre que coincida con patrón de micrófono físico.
    Returns: índice del dispositivo o None si no se encuentra.

  find_mic_virtual() → int | None
    Busca dispositivo INPUT con "CABLE" o "VB-Cable" en el nombre.
    Returns: índice o None.

  find_altavoz_virtual() → int | None
    Busca dispositivo OUTPUT con "CABLE" o "VB-Cable" en el nombre.
    Returns: índice o None.

  find_auriculares() → int | None
    Busca dispositivo OUTPUT que no sea virtual y tenga "headphone" / "auricular" en nombre.
    Returns: índice o None.

─── DeviceInfo (dataclass) ────────────────────────────────────────────

  index: int
  name: str
  max_input_channels: int
  max_output_channels: int
  default_sample_rate: float
  is_virtual: bool          # determinado por heurística de nombre
  host_api: str

─── AppSettings ───────────────────────────────────────────────────────

  load_from_env() → AppSettings
    Carga desde variables de entorno: APP_* o archivo .env en CWD.
    Returns: self para encadenamiento.

  load_from_file(path: str) → AppSettings
    Carga desde archivo JSON/YAML.

  to_dict() → dict[str, Any]
    Exporta toda la configuración como dict (para logging/UI).

  validate() → None
    Valida que todos los valores sean coherentes.
    Raises: ConfigError si hay valores inválidos.
```

### 5.2 `audio_handler.py` — Interfaces

```
─── AudioCapture ──────────────────────────────────────────────────────

  __init__(device_index: int, output_queue: asyncio.Queue[bytes])
    device_index: índice del dispositivo PyAudio a capturar.
    output_queue: cola donde se depositarán los chunks PCM.

  async start() → None
    Abre el stream PyAudio en modo callback.
    Raises: DeviceNotFoundError si device_index no existe.
    Raises: AudioStartError si no se puede abrir el stream.

  async stop() → None
    Cierra el stream PyAudio.
    Libera recursos.
    Garantiza que no se bloquea más de 1s.

  @property
  is_active: bool
    True si el stream está abierto y en ejecución.

─── AudioPlayback ─────────────────────────────────────────────────────

  __init__(device_index: int, input_queue: asyncio.Queue[bytes])
    device_index: índice del dispositivo PyAudio de salida.
    input_queue: cola de donde leer chunks PCM para reproducir.

  async start() → None
    Abre el stream PyAudio en modo callback.
    Inicia task interna _consumer() que transfiere datos de la cola al buffer.
    Raises: DeviceNotFoundError, AudioStartError.

  async stop() → None
    Cierra el stream.
    Espera a que el buffer interno se vacíe (hasta 2s).
    Cancela _consumer task.

  @property
  is_active: bool
    True si el stream está abierto.

─── Tipos de datos que intercambian ──────────────────────────────────

  bytes (PCM int16, little-endian, mono, 16000 Hz)
    Cada chunk contiene exactamente FRAME_SIZE = 480 samples (30 ms).
    Tamaño en bytes: 960 bytes por chunk (480 samples * 2 bytes/sample).
```

### 5.3 `ai_engine.py` — Interfaces

```
─── Tipos de datos internos ───────────────────────────────────────────

  VadSegment (dataclass)
    pcm_bytes: bytes       # PCM crudo del segmento de voz
    start_time: float      # timestamp absoluto (time.monotonic())
    duration_ms: int       # duración del segmento en ms
    sample_rate: int       # siempre 16000

  Transcription (dataclass)
    text: str              # texto transcrito
    confidence: float      # 0.0 a 1.0
    language: str          # código ISO ("es", "en")
    duration_ms: int       # duración del audio transcrito
    vad_segment_start: float  # timestamp del VAD original

─── AIPipeline ────────────────────────────────────────────────────────

  __init__(lang_source: str, lang_target: str,
           translator: Literal["gpt", "deepl"] = "gpt",
           tts_engine: Literal["kokoro", "elevenlabs"] = "kokoro",
           whisper_model: str = "base")
    lang_source: código ISO del idioma de origen.
    lang_target: código ISO del idioma de destino.

  async start(pcm_in: asyncio.Queue[bytes],
              pcm_out: asyncio.Queue[bytes]) → None
    pcm_in: cola de entrada con chunks PCM (captura).
    pcm_out: cola de salida con chunks PCM sintetizados (playback).
    Inicializa modelos si es primera vez (lazy loading).
    Lanza las 4 tasks workers internas.
    Raises: ModelLoadError si algún modelo no carga.

  async stop() → None
    Señaliza _running = False.
    Espera hasta 5s a que los workers terminen su segmento actual.
    Descarta colas internas.
    NO descarga modelos de memoria (reutilizables).

  @property
  latency_ms: float
    Devuelve la latencia estimada del pipeline (suma de tamaños de colas internas).

─── Flujo de datos entre workers ─────────────────────────────────────

  _vad_worker:
    Input:  asyncio.Queue[bytes] (chunks PCM 30ms)
    Output: asyncio.Queue[VadSegment]

  _stt_worker:
    Input:  asyncio.Queue[VadSegment]
    Output: asyncio.Queue[Transcription]

  _translate_worker:
    Input:  asyncio.Queue[Transcription]
    Output: asyncio.Queue[str] (texto traducido)

  _tts_worker:
    Input:  asyncio.Queue[str] (texto traducido)
    Output: asyncio.Queue[bytes] (PCM sintetizado, 16000 Hz, int16, mono)
```

### 5.4 `main.py` — Interfaces

```
─── AppInterprete ─────────────────────────────────────────────────────

  __init__()
    Descubre dispositivos vía AudioDeviceManager.
    Carga configuración vía AppSettings.
    Inicializa las 4 colas asyncio.
    Raises: ConfigError si no se encuentran dispositivos críticos.
    Raises: DeviceNotFoundError si mic físico o altavoz virtual no existen.

  async run() → None
    Punto de entrada principal.
    Registra signal handlers.
    Lanza tasks _forward_channel(), _return_channel(), _health_monitor().
    Espera hasta que se reciba señal de terminación.

  async shutdown() → None
    Detiene todas las capturas, pipelines y playbacks.
    Cancela todas las tasks pendientes.
    Libera recursos PyAudio.

─── Punto de entrada del módulo ───────────────────────────────────────

  if __name__ == "__main__":
      try:
          app = AppInterprete()
          asyncio.run(app.run())
      except KeyboardInterrupt:
          pass
      finally:
          print("AppInterprete terminado.")
```

### 5.5 Resumen de Contratos por Tipo

| Tipo | Fuente | Consumidor | Formato |
|---|---|---|---|
| `bytes` (PCM) | PyAudio callback | `AudioCapture` | PCM int16 LE, mono, 16 kHz, 960 bytes/chunk |
| `bytes` (PCM) | `AIPipeline._tts_worker` | `AudioPlayback` | PCM int16 LE, mono, 16 kHz, tamaño variable |
| `VadSegment` | `_vad_worker` | `_stt_worker` | bytes + metadata |
| `Transcription` | `_stt_worker` | `_translate_worker` | texto + confidence + metadata |
| `str` | `_translate_worker` | `_tts_worker` | texto plano traducido |
| `DeviceInfo` | `AudioDeviceManager` | `main.py` | dataclass con metadatos |
| `AppSettings` | `AppSettings` | `main.py` | dict-like config |
| `bool` (`shutdown_event`) | `main.py` | todos los workers | `asyncio.Event` señalizado |

---

## 6. Diagrama de Paquetes y Dependencias

```
┌──────────────────────────────────────────────────────────────────┐
│                    AppInterprete                                  │
│                                                                  │
│  ┌────────────┐   ┌─────────────────┐   ┌────────────────────┐  │
│  │ config.py  │──▶│ audio_handler   │──▶│ ai_engine.py      │  │
│  │            │   │ .py             │   │                    │  │
│  │ AudioDevice│   │ AudioCapture    │   │ AIPipeline        │  │
│  │ Manager    │   │ AudioPlayback   │   │   _vad_worker     │  │
│  │ AppSettings│   │                 │   │   _stt_worker     │  │
│  │ DeviceInfo │   │ Dependencias:   │   │   _translate_     │  │
│  │            │   │ PyAudio (pyaudio)│  │     worker         │  │
│  │ Dependencias│  │                 │   │   _tts_worker     │  │
│  │ python-dot│   │                 │   │                    │  │
│  │ env · json │   │                 │   │ Dependencias:      │  │
│  └────────────┘   └─────────────────┘   │ silero-vad        │  │
│        │                │               │ faster-whisper    │  │
│        ▼                ▼               │ openai (GPT)      │  │
│  ┌─────────────────────────────────────────┐ deepl ·          │  │
│  │              main.py                    │ kokoro ·         │  │
│  │  AppInterprete (orquestador)           │ elevenlabs       │  │
│  │  _forward_channel()                    └────────────────────┘  │
│  │  _return_channel()                              │              │
│  │  _health_monitor()                              │              │
│  └─────────────────────────────────────────┘       │              │
│                                                    ▼              │
│  ┌─────────────────────────────────────────────────────────────┐  │
│  │              asyncio (stdlib)                               │  │
│  │  asyncio.Queue · asyncio.Event · asyncio.Task               │  │
│  │  loop.run_in_executor · signal handling                    │  │
│  └─────────────────────────────────────────────────────────────┘  │
└──────────────────────────────────────────────────────────────────┘
```

---

## 7. Consideraciones de Latencia (Estimaciones)

| Etapa | Tiempo estimado | Naturaleza | Paralelizable |
|---|---|---|---|
| VAD (Silero) | 5-10 ms por frame | CPU (ONNX) | No (secuencial) |
| STT (Whisper base) | 200-800 ms por segmento | CPU/GPU | No, pero segmentos solapables con VAD |
| Traducción (GPT-4o-mini) | 300-1500 ms | API (red) | Sí (requests paralelos) |
| TTS (Kokoro-82M) | 300-800 ms por frase | CPU/GPU | No, pero solapable con STT |
| **Total estimado** | **~1-3 segundos** | | |

> **Objetivo de latencia**: < 3 segundos de extremo a extremo en condiciones normales.
> La latencia excesiva se mitiga solapando etapas: mientras TTS reproduce, VAD ya está capturando el siguiente segmento.

---

ARQUITECTO ✅ ARCHITECTURE.md creado en D:\AppInterprete
