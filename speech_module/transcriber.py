"""
speech_module/transcriber.py
────────────────────────────────────────────────────────────────
Stage 1: Speech Recognition
Converts spoken recipe audio into text using either:
  - OpenAI Whisper  (default, recommended)
  - Facebook Wav2Vec2 (alternative, faster on short clips)

Supports: .wav, .mp3, .m4a, .ogg, .flac audio files
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

from utils.config import config, SpeechConfig
from utils.logger import logger


class WhisperTranscriber:
    """
    OpenAI Whisper-based speech-to-text transcriber.

    Whisper is a general-purpose multilingual ASR model trained on
    680,000 hours of labeled audio data. It handles noisy environments,
    accents, and domain-specific vocabulary (like food terms) well.
    """

    def __init__(self, cfg: SpeechConfig = None):
        self.cfg = cfg or config.speech
        self._model = None

    def _load_model(self):
        """Lazy-load Whisper model on first use."""
        if self._model is None:
            try:
                import whisper
                logger.info(
                    f"Loading Whisper model: {self.cfg.whisper_model_size} "
                    f"on {self.cfg.whisper_device}"
                )
                self._model = whisper.load_model(
                    self.cfg.whisper_model_size,
                    device=self.cfg.whisper_device,
                )
                logger.info("Whisper model loaded successfully.")
            except ImportError:
                raise ImportError(
                    "openai-whisper not installed. Run: pip install openai-whisper"
                )
        return self._model

    def transcribe(self, audio_path: str | Path) -> Tuple[str, float]:
        """
        Transcribe audio file to text.

        Args:
            audio_path: Path to audio file (.wav, .mp3, .m4a, etc.)

        Returns:
            Tuple of (transcribed_text, confidence_score)
        """
        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        logger.info(f"Transcribing: {audio_path.name} using Whisper")
        model = self._load_model()

        result = model.transcribe(
            str(audio_path),
            language=self.cfg.whisper_language,
            verbose=False,
            fp16=False,  # Use fp32 for CPU compatibility
        )

        text = result["text"].strip()

        # Compute average log-probability as confidence proxy
        segments = result.get("segments", [])
        if segments:
            avg_logprob = np.mean([s.get("avg_logprob", -1.0) for s in segments])
            confidence = float(np.clip(np.exp(avg_logprob), 0.0, 1.0))
        else:
            confidence = 0.5

        logger.info(f"Transcription complete. Confidence: {confidence:.2f}")
        logger.debug(f"Text: {text[:100]}...")

        return text, confidence

    def transcribe_from_array(self, audio_array: np.ndarray, sr: int = 16000) -> str:
        """Transcribe from a raw numpy audio array."""
        import whisper

        model = self._load_model()

        # Whisper expects float32 audio at 16kHz
        audio = whisper.audio.pad_or_trim(audio_array.astype(np.float32))
        mel = whisper.log_mel_spectrogram(audio).to(self.cfg.whisper_device)

        options = whisper.DecodingOptions(
            language=self.cfg.whisper_language, fp16=False
        )
        result = whisper.decode(model, mel, options)
        return result.text.strip()


class Wav2Vec2Transcriber:
    """
    Facebook Wav2Vec2-based speech-to-text transcriber.

    Wav2Vec2 is a self-supervised speech representation model fine-tuned
    for ASR. Faster inference than Whisper on short clips but requires
    cleaner audio.
    """

    def __init__(self, cfg: SpeechConfig = None):
        self.cfg = cfg or config.speech
        self._processor = None
        self._model = None

    def _load_model(self):
        """Lazy-load Wav2Vec2 model on first use."""
        if self._model is None:
            from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
            import torch

            logger.info(f"Loading Wav2Vec2: {self.cfg.wav2vec2_model}")
            self._processor = Wav2Vec2Processor.from_pretrained(
                self.cfg.wav2vec2_model
            )
            self._model = Wav2Vec2ForCTC.from_pretrained(self.cfg.wav2vec2_model)
            self._model.eval()
            logger.info("Wav2Vec2 model loaded.")

        return self._processor, self._model

    def _load_audio(self, audio_path: Path) -> np.ndarray:
        """Load and resample audio to 16kHz mono."""
        import librosa

        audio, _ = librosa.load(str(audio_path), sr=self.cfg.sample_rate, mono=True)
        return audio

    def transcribe(self, audio_path: str | Path) -> Tuple[str, float]:
        """Transcribe audio file using Wav2Vec2."""
        import torch

        audio_path = Path(audio_path)
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        logger.info(f"Transcribing: {audio_path.name} using Wav2Vec2")
        processor, model = self._load_model()
        audio = self._load_audio(audio_path)

        inputs = processor(
            audio,
            sampling_rate=self.cfg.sample_rate,
            return_tensors="pt",
            padding=True,
        )

        with torch.no_grad():
            logits = model(inputs.input_values).logits

        predicted_ids = torch.argmax(logits, dim=-1)
        text = processor.batch_decode(predicted_ids)[0].strip().lower()

        # Confidence via softmax max probability
        probs = torch.softmax(logits, dim=-1).max(dim=-1).values
        confidence = float(probs.mean().item())

        logger.info(f"Wav2Vec2 transcription done. Confidence: {confidence:.2f}")
        return text, confidence


class SpeechTranscriber:
    """
    Unified speech transcriber facade.

    Automatically selects Whisper or Wav2Vec2 based on config.
    Provides a clean, consistent interface for the rest of the pipeline.

    Usage:
        transcriber = SpeechTranscriber()
        text, confidence = transcriber.transcribe("recipe.wav")
    """

    def __init__(self, cfg: SpeechConfig = None):
        self.cfg = cfg or config.speech
        self._backend = self._init_backend()

    def _init_backend(self):
        backend = self.cfg.backend.lower()
        if backend == "whisper":
            return WhisperTranscriber(self.cfg)
        elif backend == "wav2vec2":
            return Wav2Vec2Transcriber(self.cfg)
        else:
            raise ValueError(
                f"Unknown speech backend: '{backend}'. Use 'whisper' or 'wav2vec2'."
            )

    def transcribe(self, audio_path: str | Path) -> Tuple[str, float]:
        """
        Transcribe audio file to recipe text.

        Args:
            audio_path: Path to audio file.

        Returns:
            (transcribed_text, confidence_score)
        """
        return self._backend.transcribe(audio_path)

    def transcribe_text_passthrough(self, text: str) -> Tuple[str, float]:
        """Pass through text input (skip speech recognition)."""
        logger.info("Text input mode: skipping speech recognition.")
        return text.strip(), 1.0

    @property
    def backend_name(self) -> str:
        return self.cfg.backend


# ── Convenience function ──────────────────────────────────────
def transcribe_audio(audio_path: str, backend: str = "whisper") -> str:
    """
    Convenience function for one-shot transcription.

    Args:
        audio_path: Path to the audio file.
        backend: "whisper" or "wav2vec2"

    Returns:
        Transcribed text string.
    """
    cfg = SpeechConfig(backend=backend)
    transcriber = SpeechTranscriber(cfg)
    text, confidence = transcriber.transcribe(audio_path)
    return text
