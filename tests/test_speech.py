"""
tests/test_speech.py
────────────────────────────────────────────────────────────────
Unit tests for the speech transcription module.
"""

import pytest
from unittest.mock import patch, MagicMock
from pathlib import Path
import numpy as np
import sys

sys.path.insert(0, str(Path(__file__).parent.parent))

from speech_module.transcriber import (
    SpeechTranscriber,
    WhisperTranscriber,
    Wav2Vec2Transcriber,
    transcribe_audio,
)
from utils.config import SpeechConfig


class TestSpeechTranscriber:

    def test_text_passthrough(self):
        """Text passthrough should return the text unchanged with confidence=1.0."""
        transcriber = SpeechTranscriber()
        text = "Take 2 cups of butter and fry the chicken."
        result_text, confidence = transcriber.transcribe_text_passthrough(text)
        assert result_text == text
        assert confidence == 1.0

    def test_text_passthrough_strips_whitespace(self):
        transcriber = SpeechTranscriber()
        text, conf = transcriber.transcribe_text_passthrough("  recipe text  ")
        assert text == "recipe text"

    def test_backend_selection_whisper(self):
        cfg = SpeechConfig(backend="whisper")
        transcriber = SpeechTranscriber(cfg)
        assert transcriber.backend_name == "whisper"
        assert isinstance(transcriber._backend, WhisperTranscriber)

    def test_backend_selection_wav2vec2(self):
        cfg = SpeechConfig(backend="wav2vec2")
        transcriber = SpeechTranscriber(cfg)
        assert transcriber.backend_name == "wav2vec2"
        assert isinstance(transcriber._backend, Wav2Vec2Transcriber)

    def test_invalid_backend_raises(self):
        cfg = SpeechConfig(backend="invalid_backend")
        with pytest.raises(ValueError, match="Unknown speech backend"):
            SpeechTranscriber(cfg)

    def test_missing_audio_file_raises(self):
        transcriber = SpeechTranscriber()
        with pytest.raises(FileNotFoundError):
            transcriber.transcribe("/nonexistent/path/audio.wav")

    @patch("speech_module.transcriber.WhisperTranscriber._load_model")
    def test_whisper_transcribe_calls_model(self, mock_load):
        """Ensure transcribe calls the model correctly."""
        mock_model = MagicMock()
        mock_model.transcribe.return_value = {
            "text": "  2 cups butter fried chicken  ",
            "segments": [{"avg_logprob": -0.2}],
        }
        mock_load.return_value = mock_model

        # Create a temp audio file
        import tempfile, os
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(b"RIFF" + b"\x00" * 100)
            tmp_path = f.name

        try:
            transcriber = WhisperTranscriber()
            text, conf = transcriber.transcribe(tmp_path)
            assert text == "2 cups butter fried chicken"
            assert 0.0 <= conf <= 1.0
        finally:
            os.unlink(tmp_path)
