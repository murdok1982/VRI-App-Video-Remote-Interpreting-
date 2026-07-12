import os
import unittest
from unittest.mock import patch

from config import AppConfig


class AppConfigTests(unittest.TestCase):
    def test_alias_vad_threshold_sigue_soportado(self) -> None:
        with patch.dict(os.environ, {"APP_VAD_THRESHOLD": "0.75"}, clear=False):
            config = AppConfig.from_env()
        self.assertEqual(config.vad_silence_seconds, 0.75)

    def test_carga_nuevas_variables_de_entorno(self) -> None:
        env = {
            "APP_ALLOW_REMOTE_SERVICES": "false",
            "APP_MAX_API_RETRIES": "5",
            "APP_API_TIMEOUT_SECONDS": "22.5",
            "APP_METRICS_LOG_INTERVAL_SECONDS": "3",
            "APP_PYTTSX3_RATE": "190",
        }
        with patch.dict(os.environ, env, clear=False):
            config = AppConfig.from_env()

        self.assertFalse(config.allow_remote_services)
        self.assertEqual(config.max_api_retries, 5)
        self.assertEqual(config.api_timeout_seconds, 22.5)
        self.assertEqual(config.metrics_log_interval_seconds, 3.0)
        self.assertEqual(config.pyttsx3_rate, 190)