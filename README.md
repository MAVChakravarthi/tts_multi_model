# Multi-model TTS Generator

This repository contains a small pipeline that converts SRT subtitle files (with speaker metadata) into aligned, multi-speaker audio using pluggable TTS backends. The system produces per-line audio files and mixes them into a single final WAV aligned to subtitle timestamps. It also supports optional task callbacks when run from the API.

## High-level workflow

1. The pipeline accepts an SRT file (custom format) that includes timestamps and metadata per subtitle block: timestamp range, speaker id, gender, emotion, and text.
2. The SRT is parsed into a list of subtitle segments (start, end, speaker, gender, text).
3. Each segment is assigned a voice (unique per speaker where possible) and synthesized to a per-line WAV using a TTS backend (edge-tts by default in this project).
4. Per-line WAVs are placed into a timeline according to subtitle start times. Overlaps are mixed by summing samples.
5. A final WAV is written with the project sample rate (24 kHz by default).
6. If the run was initiated with a `task_id` and a `callback_url`, the service POSTs task status updates (started/completed/failed).

## Important files and brief function/module docs

- `scripts/srt_parser.py`
  - parse_srt(file_path: str) -> List[dict]
    - Reads the custom SRT format and returns a list of segments: {speaker, gender, emotion, text, start, end}.
  - parse_timestamp(ts: str) -> float
    - Helper to convert `HH:MM:SS,mmm` to seconds (float).

- `scripts/generate_tts.py`
  - class TTSGenerator
    - __init__(model: str = 'edge-tts', language: Language = Language.ENGLISH)
      - Configures the generator. (Currently the code sets a default callback URL constant; you can modify to accept a constructor arg.)
    - select_voice(speaker: str, gender: str) -> str
      - Picks an available voice (from `config/voices.py`) for each speaker and ensures consistent voice per speaker.
    - synthesize_edge(text: str, voice: str, out_file: str)
      - Async wrapper that calls the `edge-tts` Communicate API to produce an audio file.
    - process_srt(srt_file: str, out_dir: str = 'outputs', final_file: str = 'final_output.wav', task_id: str = None)
      - Main async worker: parses the SRT, synthesizes each segment, aligns them into a final timeline (24kHz), writes the final WAV.
      - If `task_id` (and the generator's `callback_url`) are provided, it POSTs `started`, `completed` (with `result_file`) and `failed` callbacks.

- `scripts/tts_backends.py`
  - Provides wrappers for TTS backends (edge-tts example included).
  - `edge_list_voices()` and `edge_synthesize(...)` are provided as examples of how to integrate other backends.

- `scripts/voice_allocator.py`
  - gather_voices_from_backends(backends) -> list
    - Queries registered backends for voice lists and combines them.
  - allocate_voices(speakers, voices, prefer_gender=None) -> mapping
    - Greedy assignment of voices to speakers.

- `main.py`
  - run_tts(srt_file, language, task_id: str = None)
    - Async wrapper that constructs `TTSGenerator` and calls `process_srt`.
  - main(srt_file, language, task_id: str = None)
    - Entrypoint that runs `run_tts` either in the existing event loop (FastAPI) or by calling `asyncio.run()` for standalone execution.

- `run.py`
  - Simple CLI wrapper that calls `main()` with arguments. Supports `--callback_url` optional flag.

- `app.py`
  - A FastAPI microservice that accepts POST `/generate_tts` with multipart/form-data: `srt` file, `language`, `task_id`, and optional `callback_url`.
  - Saves the SRT to a temporary file and calls `main()` to start the background TTS job. When `task_id` and `callback_url` are provided the system sends callbacks.

## Installation

Below are instructions for installing dependencies in Conda and in a plain virtualenv (pip) environment.

### Conda (recommended)

1. Create and activate the environment using the provided `env.yml`:

```bash
conda env create -f env.yml
conda activate tts-multi-model
```

2. Ensure system dependencies for audio are available (usually included via conda-forge): `ffmpeg`, `libsndfile`.

3. You can then run the app or CLI as described below.

### Virtualenv / pip

1. Create a virtualenv and activate it:

```bash
python -m venv .venv
source .venv/bin/activate
```

2. Install dependencies (example):

```bash
pip install -U pip
pip install numpy soundfile requests fastapi uvicorn pysrt edge-tts librosa
# If you plan to integrate torch-based models, install torch/torchaudio appropriate for your CUDA or CPU setup.
```

3. Make sure system packages like `libsndfile` are present on your system (Debian/Ubuntu: `sudo apt-get install libsndfile1`).

## Running the project

### CLI

Run a synchronous job from the command line:

```bash
python run.py --srt data/input.srt --language English
```

To enable callbacks from the CLI (useful for integrations), provide a `task_id` and `callback_url`:

```bash
python run.py --srt data/input.srt --language English --task_id mytask
```

### API (FastAPI)

Start the service:

```bash
python app.py
# or with uvicorn
uvicorn app:app --host 0.0.0.0 --port 8080 ("your port")
```

POST to `/generate_tts` (multipart/form-data):
- `srt` (file)
- `language` (string)
- `task_id` (string) — if you want callbacks


## Notes, caveats and next steps

- The project uses `edge-tts` as an example backend; to support other backends add wrappers in `scripts/tts_backends.py` and register them in the BACKENDS list.
- Consider adding retries and signing for callbacks for robustness.
- Add unit tests that mock TTS backends and `requests.post` to verify callback logic.
- Consider adding a lightweight task manager or status endpoint to avoid relying solely on callbacks.


