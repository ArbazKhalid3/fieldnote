import base64
import io
import os
import wave
from functools import lru_cache
from pathlib import Path
from threading import Lock
from time import perf_counter

import av
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.vad import VadOptions, get_speech_timestamps
from noisereduce import reduce_noise

from .tickets import PHONETIC_ALPHABET

DATA_DIR = Path(os.getenv("FIELDNOTE_DATA_DIR", Path(__file__).resolve().parents[1] / ".fieldnote"))
MODEL = os.getenv("FIELDNOTE_MODEL", "base.en")
RATE = 16_000
MAX_SECONDS = 30
MAX_BYTES = 12 * 1024 * 1024
FORMATS = {
    "wav": {"wav"}, "mp3": {"mp3"}, "webm": {"webm"}, "weba": {"webm"},
    "ogg": {"ogg"}, "m4a": {"m4a", "mp4"}, "mp4": {"mp4"},
}
INFERENCE_LOCK = Lock()
ASR_BEAM_SIZE = 3
CAMPUS_HINTS = "washroom, restroom, classroom, cafeteria, circuit breaker, HVAC, air conditioning"
CAMPUS_CONTEXT = (
    "Campus maintenance reports. Blocks have letter codes. Speakers may say their block letters "
    "with the phonetic alphabet: " + ", ".join(PHONETIC_ALPHABET) + ". Room numbers follow the block code."
)


class AudioError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


@lru_cache(maxsize=1)
def model():
    return WhisperModel(
        MODEL, device="cpu", compute_type="int8", cpu_threads=min(4, os.cpu_count() or 1),
        download_root=str(DATA_DIR / "models"),
    )


def decode(raw: bytes, filename: str):
    if not raw:
        raise AudioError("The recording is empty.")
    if len(raw) > MAX_BYTES:
        raise AudioError("The recording exceeds 12 MiB.", 413)
    suffix = Path(filename).suffix.lower().lstrip(".")
    if suffix not in FORMATS:
        raise AudioError("Choose WAV, MP3, WebM/WebA, Ogg, M4A, or MP4 audio.", 415)

    try:
        with av.open(io.BytesIO(raw)) as container:
            if not FORMATS[suffix].intersection(container.format.name.split(",")):
                raise AudioError("The file format does not match its extension.", 415)
            if len(container.streams.audio) != 1 or container.streams.video:
                raise AudioError("Use an audio-only recording containing one audio stream.", 415)
            stream = container.streams.audio[0]
            input_rate = stream.codec_context.sample_rate
            channels = stream.codec_context.layout.nb_channels
            if not 8_000 <= input_rate <= 96_000 or channels not in (1, 2):
                raise AudioError("Use mono or stereo audio sampled between 8 and 96 kHz.")
            resampler = av.AudioResampler(format="fltp", layout="mono", rate=RATE)
            frames = []
            samples = 0

            def collect(output_frames):
                nonlocal samples
                for output in output_frames:
                    samples += output.samples
                    if samples > MAX_SECONDS * RATE:
                        raise AudioError(f"Keep recordings to {MAX_SECONDS} seconds or less.")
                    frames.append(output.to_ndarray().reshape(-1))

            for frame in container.decode(stream):
                # Use audio sample positions consistently across containers and codecs.
                frame.pts = None
                collect(resampler.resample(frame))
            collect(resampler.resample(None))
    except (av.FFmpegError, OverflowError, EOFError) as exc:
        raise AudioError("The audio could not be decoded. Try a known working WAV or MP3.") from exc

    if samples < RATE // 2:
        raise AudioError("Record at least half a second of audio.")
    audio = np.concatenate(frames)
    if not np.isfinite(audio).all():
        raise AudioError("The recording contains invalid samples.")

    metadata = {"filename": Path(filename).name, "format": suffix, "sample_rate": input_rate,
                "channels": channels, "analysis_sample_rate": RATE, "duration_seconds": samples / RATE}
    return audio, metadata


def wav_preview(audio):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        output.writeframes((np.clip(audio, -1, 1) * 32_767).astype("<i2").tobytes())
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def process(raw: bytes, filename: str, enhance: bool = False, preview: bool = False):
    started = perf_counter()
    original, metadata = decode(raw, filename)
    if np.max(np.abs(original)) < 0.0003:
        raise AudioError("The recording is silent. Please record a maintenance observation.")
    audio = reduce_noise(y=original, sr=RATE, prop_decrease=0.7) if enhance else original
    audio = np.ascontiguousarray(audio, dtype=np.float32)

    with INFERENCE_LOCK:
        speech = get_speech_timestamps(audio, VadOptions(min_speech_duration_ms=200, min_silence_duration_ms=350))
        if not speech:
            raise AudioError("No speech detected. Try a clearer recording or a different noise setting.")
        segments, info = model().transcribe(
            audio, language="en", beam_size=ASR_BEAM_SIZE, vad_filter=False,
            condition_on_previous_text=False, hotwords=CAMPUS_HINTS, initial_prompt=CAMPUS_CONTEXT,
        )
        transcript_segments = [{"start": round(s.start, 3), "end": round(s.end, 3), "text": s.text.strip()}
                               for s in segments if s.text.strip()]

    transcript = " ".join(s["text"] for s in transcript_segments)
    seconds = perf_counter() - started
    result = {"metadata": metadata, "transcript": transcript, "transcript_segments": transcript_segments,
              "speech_regions": [{"start": round(s["start"] / RATE, 3), "end": round(s["end"] / RATE, 3)} for s in speech],
              "metrics": {"model": MODEL, "vad": "Silero VAD", "language": info.language,
                          "beam_size": ASR_BEAM_SIZE, "hotwords": CAMPUS_HINTS, "initial_prompt": CAMPUS_CONTEXT,
                          "enhancement": "Spectral gating" if enhance else "Off",
                          "processing_seconds": round(seconds, 3),
                          "real_time_factor": round(seconds / metadata["duration_seconds"], 3)}}
    if transcript == "":
        result["notice"] = "Speech was detected but the model returned no transcript. Fill in the report manually."
    return result, wav_preview(audio) if enhance and preview else None


if __name__ == "__main__":
    model()
    get_speech_timestamps(np.zeros(RATE, dtype=np.float32))
    print(f"Ready: {MODEL} on CPU and Silero VAD. Model cache: {DATA_DIR / 'models'}")
