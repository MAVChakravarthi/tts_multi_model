import asyncio
import edge_tts
import pysrt
import requests
import os
import librosa
import numpy as np
import soundfile as sf
from scripts.srt_parser import parse_srt

from config.voices import EDGE_TTS_VOICENAME_MAPPING, Language, VoiceGender


class TTSGenerator:
    def __init__(self, model: str = "edge-tts", language: Language = Language.ENGLISH):
        self.model = model
        self.language = language
        self.callback_url = "http://164.52.192.2:8858/callback/result"
        self.voice_allocation = {}  # speaker -> voice
        self.used_voices = {VoiceGender.MALE: [], VoiceGender.FEMALE: []}
        # Optional URL to POST task status callbacks to. If None, no callbacks are sent.
        # self.callback_url = callback_url

    def select_voice(self, speaker: str, gender: str) -> str:
        gender_enum = VoiceGender.FEMALE if gender.lower() == "female" else VoiceGender.MALE
        available = EDGE_TTS_VOICENAME_MAPPING[self.language][gender_enum.value]

        # Assign unique voice per speaker
        if speaker not in self.voice_allocation:
            used = self.used_voices[gender_enum]
            voice = available[len(used) % len(available)]
            self.voice_allocation[speaker] = voice
            used.append(voice)

        return self.voice_allocation[speaker]

    async def synthesize_edge(self, text: str, voice: str, out_file: str):
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(out_file)

    async def process_srt(self, srt_file: str, out_dir: str = "outputs", final_file: str = "final_output.wav", task_id: str = None):
        os.makedirs(out_dir, exist_ok=True)
        print(f"==================task_id: {task_id}=================")
        subs = parse_srt(srt_file)
        # If task_id and callback_url were provided, notify remote service that the task started
        if task_id:
            try:
                print(f"Sending callback: task {task_id} started")
                requests.post(self.callback_url, data={"task_id": task_id, "status": "started"})
            except Exception as e:
                print(f"Warning: failed to send start callback: {e}")
        for sub in subs:
            print(f"{sub['start']:.2f} → {sub['end']:.2f} | {sub['speaker']}: {sub['text']}")
        print(f"Loaded {len(subs)} subtitles")

        # Collect segment info
        sr = 24000
        segments = []
        for i, sub in enumerate(subs, 1):
            speaker, text, gender = sub["speaker"], sub["text"], sub["gender"]
            start, end = sub["start"], sub["end"]

            if end <= start:
                print(f"Skipping invalid segment {i}: end time {end} <= start time {start}")
                continue

            voice = self.select_voice(speaker, gender)
            out_path = os.path.join(out_dir, f"line_{i}.wav")

            print(f"[{speaker}] {text}  ->  {voice} [{start:.2f} → {end:.2f}]")
            await self.synthesize_edge(text, voice, out_path)
            segments.append((start, end, out_path))
        print("\nAligning all audio into timeline...")

        sr = 24000
        # Calculate total length from last end time
        total_duration = int(max(end for _, end, _ in segments) * sr)
        final_audio = np.zeros(total_duration, dtype=np.float32)

        for start, end, file_path in segments:
            audio, file_sr = sf.read(file_path)
            audio = audio.astype(np.float32)
            if file_sr != sr:
                raise ValueError(f"Sample rate mismatch: {file_sr} != {sr}")
            start_idx = int(start * sr)

            if start_idx >= len(final_audio):
                print(f"Skipping segment starting at {start:.2f}s beyond final audio length")
                continue

            max_len = len(final_audio) - start_idx
            audio = audio[:max_len]  # trim if too long
            # end_idx = start_idx + len(audio)

            # Place audio in the timeline
            final_audio[start_idx:start_idx + len(audio)] += audio
            # final_audio[start_idx:end_idx] = audio[: min(len(audio), len(final_audio) - start_idx)]

        # Save final mix
        try:
            sf.write(final_file, final_audio, sr, subtype='PCM_16')
            print(f"\nFinal audio generated: {final_file}")
            # If task_id and callback_url are provided, notify completion and attach the file
            if task_id:
                try:
                    with open(final_file, "rb") as f:
                        print(f"Sending callback: task {task_id} completed")
                        requests.post(self.callback_url, data={"task_id": task_id, "status": "completed"}, files={"result_file": f})
                except Exception as e:
                    print(f"Warning: failed to send completion callback: {e}")
        except Exception as e:
            print(f"Failed to write final audio: {e}")
            if task_id:
                try:
                    print(f"Sending callback: task {task_id} failed")
                    requests.post(self.callback_url, data={"task_id": task_id, "status": "failed", "error": str(e)})
                except Exception as e2:
                    print(f"Warning: failed to send failure callback: {e2}")
