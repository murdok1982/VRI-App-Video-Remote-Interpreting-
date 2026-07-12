# AppInterprete

> **Nueva versión disponible:** [VRI-App-Video-Remote-Interpreting](https://github.com/murdok1982/VRI-App-Video-Remote-Interpreting-)

Traducción simultánea bidireccional de voz para videollamadas, con captura de audio en tiempo real, segmentación por voz, transcripción, traducción y síntesis de voz.

> Voz en tiempo real -> texto -> traducción -> voz, con dos canales independientes y observabilidad operativa.

## Contenido rápido

- [Qué hace](#qué-hace)
- [Estado actual del proyecto](#estado-actual-del-proyecto)
- [Instalación](#instalación)
- [Variables de entorno](#variables-de-entorno)
- [Modo privado y seguridad](#modo-privado-y-seguridad)
- [Ejecución](#ejecución)
- [Pruebas](#pruebas)
- [Solución de problemas](#solución-de-problemas)

## Highlights

- Dos pipelines simultáneos: ida y vuelta.
- Arquitectura por etapas con colas internas.
- Fallbacks y reintentos para proveedores remotos.
- Modo privado sin servicios externos.
- Métricas por canal y monitor de salud.
- Suite de pruebas ejecutable sin hardware real.

## Qué hace

AppInterprete crea dos canales de procesamiento independientes:

- Canal de ida: micrófono físico -> traducción -> micrófono virtual de la videollamada.
- Canal de vuelta: altavoz virtual de la videollamada -> traducción -> auriculares físicos.

El objetivo es permitir que una conversación en plataformas como Teams, Zoom o Meet pase por un pipeline de interpretación sin cambiar el flujo natural de uso.

## Estado actual del proyecto

El repositorio quedó endurecido en cuatro frentes:

- Pipeline de IA real por etapas con colas internas.
- Reintentos y degradación controlada para servicios remotos.
- Métricas operativas y monitor de salud.
- Suite de pruebas automatizadas para evitar regresiones silenciosas.

## Flujo general

```mermaid
flowchart LR
        A[Micrófono físico] --> B[Captura PyAudio]
        B --> C[VAD / Segmentación]
        C --> D[STT Faster-Whisper]
        D --> E[Traducción GPT o DeepL]
        E --> F[TTS Kokoro, ElevenLabs o pyttsx3]
        F --> G[Micrófono virtual]

        H[Altavoz virtual] --> I[Captura PyAudio]
        I --> J[VAD / Segmentación]
        J --> K[STT Faster-Whisper]
        K --> L[Traducción GPT o DeepL]
        L --> M[TTS Kokoro, ElevenLabs o pyttsx3]
        M --> N[Auriculares físicos]
```

## Arquitectura operativa

Cada canal ejecuta el siguiente pipeline:

1. Captura audio PCM mono.
2. Segmenta voz usando VAD y una ventana de silencio configurable.
3. Transcribe con Faster-Whisper.
4. Traduce con GPT o DeepL, o hace bypass si no hay credenciales o si el modo privado lo exige.
5. Sintetiza con Kokoro, ElevenLabs o pyttsx3 (fallback local).
6. Reproduce audio final en el dispositivo de salida correspondiente.

El pipeline interno está desacoplado en workers async con colas por etapa para reducir bloqueos del event loop principal.

## Requisitos

### Software

- Python 3.11+
- Drivers de audio virtual según tu sistema operativo
- Dependencias de [requirements.txt](requirements.txt)

### Audio virtual

#### Windows

Instala VB-CABLE desde https://vb-audio.com/Cable/

Debes ver estos dispositivos:

- CABLE Input
- CABLE Output

#### macOS

Puedes usar BlackHole:

```bash
brew install blackhole-2ch
```

#### Linux

Puedes usar PulseAudio con sinks virtuales:

```bash
pactl load-module module-null-sink sink_name=virtual_ida sink_properties=device.description=Virtual_IDA
pactl load-module module-null-sink sink_name=virtual_vuelta sink_properties=device.description=Virtual_VUELTA
```

## Instalación

### 1. Crear entorno virtual

```bash
python -m venv .venv
```

Windows:

```bash
.venv\Scripts\activate
```

macOS / Linux:

```bash
source .venv/bin/activate
```

### 2. Instalar dependencias

```bash
pip install -r requirements.txt
```

Si PyAudio falla en Windows, instala una wheel compatible con tu versión de Python o las herramientas de compilación del sistema.

### 3. Configurar variables de entorno

Usa [.env.example](.env.example) como base.

## Variables de entorno

### Audio y colas

| Variable | Descripción | Default |
|---|---|---|
| `APP_SAMPLE_RATE` | Frecuencia interna de audio | `16000` |
| `APP_CHUNK` | Tamaño de chunk PCM | `1024` |
| `APP_MAX_QUEUE_SIZE` | Tamaño máximo de colas principales | `20` |
| `APP_MAX_SEGMENT_SECONDS` | Límite duro por segmento para evitar buffers infinitos | `12.0` |

### VAD

| Variable | Descripción | Default |
|---|---|---|
| `APP_VAD_SILENCE_SECONDS` | Silencio necesario para cerrar segmento | `0.5` |
| `APP_VAD_SPEECH_THRESHOLD` | Probabilidad mínima de voz | `0.5` |
| `APP_VAD_THRESHOLD` | Alias legacy para `APP_VAD_SILENCE_SECONDS` | compatibilidad |

### Traducción y TTS

| Variable | Descripción | Default |
|---|---|---|
| `APP_TRANSLATOR` | `gpt` o `deepl` | `gpt` |
| `APP_TTS_ENGINE` | `kokoro`, `elevenlabs` o `pyttsx3` | `kokoro` |
| `APP_PYTTSX3_RATE` | Velocidad de voz de pyttsx3 (fallback/local) | `170` |
| `APP_ALLOW_REMOTE_SERVICES` | Permite enviar texto/audio a terceros | `true` |
| `APP_MAX_API_RETRIES` | Reintentos para servicios remotos | `3` |
| `APP_API_TIMEOUT_SECONDS` | Timeout por petición remota | `15` |

### Observabilidad

| Variable | Descripción | Default |
|---|---|---|
| `APP_METRICS_LOG_INTERVAL_SECONDS` | Intervalo de log de métricas | `10` |

### Idiomas

| Variable | Descripción | Default |
|---|---|---|
| `APP_IDIOMA_ORIGEN_IDA` | Idioma de entrada del canal de ida | `es` |
| `APP_IDIOMA_DESTINO_IDA` | Idioma destino del canal de ida | `en` |
| `APP_IDIOMA_ORIGEN_VUELTA` | Idioma de entrada del canal de vuelta | `en` |
| `APP_IDIOMA_DESTINO_VUELTA` | Idioma destino del canal de vuelta | `es` |

### Dispositivos virtuales

| Variable | Descripción | Default |
|---|---|---|
| `APP_MIC_VIRTUAL_PATTERN` | Patrón de nombre para micrófono virtual | `CABLE Input` |
| `APP_SPEAKER_VIRTUAL_PATTERN` | Patrón de nombre para altavoz virtual | `CABLE Output` |

## Modo privado y seguridad

Si defines:

```bash
APP_ALLOW_REMOTE_SERVICES=false
```

la aplicación no enviará texto a OpenAI, DeepL ni ElevenLabs. En ese modo:

- La traducción entra en bypass.
- ElevenLabs no se usa.
- El sistema prioriza ejecución local y predictibilidad operativa.

Esto es útil para entornos sensibles, pruebas locales o políticas estrictas de privacidad.

## Ejecución

```bash
python main.py
```

Durante el arranque:

- La aplicación intentará detectar dispositivos automáticamente.
- Si faltan dispositivos virtuales, pedirá selección manual.
- Se iniciarán dos canales en paralelo y un monitor de salud.

## Configuración dentro de la app de videollamada

En Teams, Zoom, Meet o equivalente:

- Micrófono: `CABLE Input`
- Altavoz: `CABLE Output`

Sin esta configuración, el enrutamiento no se completa.

## Observabilidad

El sistema registra:

- Saturación de colas.
- Saturación del buffer de reproducción.
- Reintentos de APIs remotas.
- Métricas por canal: segmentos, latencias medias de STT, traducción y TTS, descartes y errores.

Ejemplo conceptual de métrica:

```text
Métricas canal ida: {
    'speech_segments': 18,
    'avg_stt_ms': 210.4,
    'avg_translation_ms': 420.8,
    'avg_tts_ms': 155.9,
    'retries': 2,
    'errors': 0
}
```

## Pruebas

Ejecuta la suite completa:

```bash
python -m unittest discover -s tests -v
```

La suite valida:

- Configuración y compatibilidad backward.
- Reensamblado y padding de audio.
- Pipeline por etapas con stubs.
- Resample y política de colas.

## Estructura del proyecto

```text
AppInterprete/
├── ai_engine.py
├── audio_handler.py
├── config.py
├── main.py
├── requirements.txt
├── README.md
├── ARCHITECTURE.md
├── .env.example
└── tests/
```

## Solución de problemas

### No aparece CABLE Input o CABLE Output

- Reinstala el driver virtual.
- Reinicia el equipo.
- Verifica que la app de videollamada use esos dispositivos exactos.

### PyAudio no instala

- Usa una versión de Python compatible con wheels disponibles.
- Instala toolchain de compilación si el instalador cae a build local.

### El audio sale acelerado o distorsionado

- Revisa que el dispositivo virtual esté estable.
- Mantén `APP_SAMPLE_RATE=16000` salvo que tengas un motivo claro para cambiarlo.
- La aplicación ya re-muestrea TTS automáticamente, pero un dispositivo mal configurado sigue causando artefactos.

### Latencia alta

- Baja `APP_MAX_SEGMENT_SECONDS`.
- Ajusta `APP_VAD_SILENCE_SECONDS`.
- Revisa las métricas de STT y traducción para identificar si el cuello de botella es local o remoto.

## Limitaciones actuales

- La calidad final depende de la estabilidad del driver virtual y del hardware.
- Faster-Whisper en CPU puede introducir latencia en equipos modestos.
- El comportamiento real de proveedores remotos depende de conectividad y cuotas.

## Próximos pasos razonables

- Persistir métricas a archivo o Prometheus.
- Añadir pruebas de integración con mocks de proveedores remotos.
- Incorporar perfiles de configuración por plataforma.
