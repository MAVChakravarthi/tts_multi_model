# ================================ Writing all the lines into txt file for modification and regenrate TTS===============================

import asyncio
import edge_tts
import pysrt
import requests
import os
import json
import librosa
import numpy as np
import soundfile as sf
import pyrubberband as pyrb
from scripts.srt_parser import parse_srt
from config.voices import EDGE_TTS_VOICENAME_MAPPING, Language, VoiceGender


def parse_modified_lines_from_file(json_file_path: str) -> list:
    """Load modified lines from JSON file."""
    with open(json_file_path, 'r', encoding='utf-8') as f:
        return json.load(f)


class TTSGenerator:
    def __init__(self, model: str = "edge-tts", language: Language = Language.ENGLISH):
        self.model = model
        self.language = language
        self.callback_url = "http://164.52.192.2:8858/callback/result"
        self.voice_allocation = {}  # speaker -> voice
        self.used_voices = {VoiceGender.MALE: [], VoiceGender.FEMALE: []}  # track used voices per gender

    def select_voice(self, speaker: str, gender: str) -> str:
        """Assign consistent voice per speaker, cycling through available voices."""
        gender_enum = VoiceGender.FEMALE if gender.lower() == "female" else VoiceGender.MALE
        available = EDGE_TTS_VOICENAME_MAPPING[self.language][gender_enum.value]

        if speaker not in self.voice_allocation:
            used = self.used_voices[gender_enum]
            voice = available[len(used) % len(available)]
            self.voice_allocation[speaker] = voice
            used.append(voice)
        return self.voice_allocation[speaker]

    async def synthesize_edge(self, text: str, voice: str, out_file: str):
        """Generate speech using Edge TTS and save to file."""
        communicate = edge_tts.Communicate(text, voice)
        await communicate.save(out_file)

    async def process_srt(self, srt_file: str, out_dir: str = "outputs", final_file: str = "final_output.wav", task_id: str = None):
        """Main pipeline: SRT -> TTS -> align -> merge -> cleanup."""
        os.makedirs(out_dir, exist_ok=True)
        print(f"Task ID: {task_id or 'N/A'} | Processing SRT: {srt_file}")

        # Load and validate subtitles
        subs = parse_srt(srt_file)
        if not subs:
            raise ValueError("No valid subtitles found in SRT file.")

        # Send start callback
        if task_id:
            try:
                requests.post(self.callback_url, data={"task_id": task_id, "status": "started"})
            except Exception as e:
                print(f"Callback warning: {e}")

        # Log subtitle info
        for sub in subs:
            print(f"{sub['start']:.2f} -> {sub['end']:.2f} | {sub['speaker']}: {sub['text']}")
        print(f"Loaded {len(subs)} segments.")

        sr = 24000  # Target sample rate
        segments = []  # (start, end, file_path)
        clips_log = []

        # === Step 1: Generate TTS for each line ===
        for i, sub in enumerate(subs, 1):
            speaker, text, gender = sub["speaker"], sub["text"], sub["gender"]
            start, end = sub["start"], sub["end"]

            if end <= start:
                print(f"Skipping invalid segment {i}: end ≤ start")
                continue

            voice = self.select_voice(speaker, gender)
            out_path = os.path.join(out_dir, f"line_{i}.wav")
            print(f"[{speaker}] {text}  ->  {voice} [{start:.2f} -> {end:.2f}]")
            await self.synthesize_edge(text, voice, out_path)

            # Analyze duration
            audio, file_sr = sf.read(out_path)
            actual_dur = len(audio) / file_sr
            expected_dur = end - start

            # rate = actual_dur / expected_dur if expected_dur > 0 else 1.0
            # if rate > 1.25:
            #     print(f"Line {i}: Rubberband time-stretch applied [{start:.2f} → {end:.2f}], rate={rate:.3f}")

            clips_log.append({"line": i, "text": text, "expected_time": round(expected_dur, 2), "actual_time": round(actual_dur, 2)})

            segments.append((start, end, out_path))

        # Save clips log
        print(f"================== langauge: {self.language} ==================")
        clips_name = f"{self.language.name.lower()}_clips_logs.txt"
        with open(os.path.join(out_dir, clips_name), "w", encoding="utf-8") as f:
            json.dump(clips_log, f, ensure_ascii=False, indent=2)
        print(f"Clips log saved to {os.path.join(out_dir, 'clips_logs.txt')}")

        # === Step 2: Optional regeneration from modified JSON ===
        json_path = input("Enter JSON path for modified lines (or press Enter to skip): ").strip()
        if json_path:
            modified_lines = parse_modified_lines_from_file(json_path)
            for item in modified_lines:
                line_no = item.get('line')
                new_text = item.get('modified_text')
                if line_no and new_text and 1 <= line_no <= len(subs):
                    sub = subs[line_no - 1]
                    voice = self.select_voice(sub['speaker'], sub['gender'])
                    out_path = os.path.join(out_dir, f"line_{line_no}.wav")
                    print(f"Regenerating line {line_no} with modified text...")
                    await self.synthesize_edge(new_text, voice, out_path)

        # === Step 3: Align all clips into final timeline ===
        print("\nAligning audio segments...")
        total_duration = int(max(end for _, end, _ in segments) * sr) + 1
        final_audio = np.zeros(total_duration, dtype=np.float32)

        for start, end, path in segments:
            audio, _ = sf.read(path)
            audio = audio.astype(np.float32)
            desired_dur = end - start
            actual_dur = len(audio) / sr

            # Time-stretch if needed (avoid extreme speeds)
            if actual_dur > desired_dur:
                rate = min(max(actual_dur / desired_dur, 0.5), 2.0)
                if abs(rate - 1.0) > 0.01:
                    audio = pyrb.time_stretch(audio, sr, rate)
                    print(f"Time-stretched line {segments.index((start,end,path))+1}: rate={rate:.3f}")

            start_idx = int(start * sr)
            end_idx = start_idx + len(audio)
            if end_idx > len(final_audio):
                audio = audio[:len(final_audio) - start_idx]
            final_audio[start_idx:end_idx] += audio

        # Normalize to prevent clipping
        max_val = np.max(np.abs(final_audio))
        if max_val > 1.0:
            final_audio /= max_val
            print(f"Normalized audio (peak: {max_val:.3f})")

        # === Step 4: Export final file ===
        try:
            sf.write(final_file, final_audio, sr, subtype='PCM_16')
            print(f"\nFinal audio saved: {final_file}")

            # Send completion callback with file
            if task_id:
                with open(final_file, "rb") as f:
                    requests.post(self.callback_url, data={"task_id": task_id, "status": "completed"}, files={"result_file": f})

            # Cleanup temp files
            for f in os.listdir(out_dir):
                if f.startswith("line_") and f.endswith(".wav"):
                    os.remove(os.path.join(out_dir, f))

        except Exception as e:
            print(f"Failed to save final audio: {e}")
            if task_id:
                requests.post(self.callback_url, data={"task_id": task_id, "status": "failed", "error": str(e)})
        
        return final_file














# ========================= Generate final output without time-stretching =========================

# import asyncio
# import edge_tts
# import pysrt
# import requests
# import os
# import librosa
# import numpy as np
# import soundfile as sf
# from scripts.srt_parser import parse_srt

# from config.voices import EDGE_TTS_VOICENAME_MAPPING, Language, VoiceGender


# class TTSGenerator:
#     def __init__(self, model: str = "edge-tts", language: Language = Language.ENGLISH):
#         self.model = model
#         self.language = language
#         self.callback_url = "http://164.52.192.2:8858/callback/result"
#         self.voice_allocation = {}  # speaker -> voice
#         self.used_voices = {VoiceGender.MALE: [], VoiceGender.FEMALE: []}
#         # Optional URL to POST task status callbacks to. If None, no callbacks are sent.
#         # self.callback_url = callback_url

#     def select_voice(self, speaker: str, gender: str) -> str:
#         gender_enum = VoiceGender.FEMALE if gender.lower() == "female" else VoiceGender.MALE
#         available = EDGE_TTS_VOICENAME_MAPPING[self.language][gender_enum.value]

#         # Assign unique voice per speaker
#         if speaker not in self.voice_allocation:
#             used = self.used_voices[gender_enum]
#             voice = available[len(used) % len(available)]
#             self.voice_allocation[speaker] = voice
#             used.append(voice)

#         return self.voice_allocation[speaker]

#     async def synthesize_edge(self, text: str, voice: str, out_file: str):
#         communicate = edge_tts.Communicate(text, voice)
#         await communicate.save(out_file)

#     async def process_srt(self, srt_file: str, out_dir: str = "outputs", final_file: str = "final_output.wav", task_id: str = None):
#         os.makedirs(out_dir, exist_ok=True)
#         print(f"==================task_id: {task_id}=================")
#         subs = parse_srt(srt_file)
#         # If task_id and callback_url were provided, notify remote service that the task started
#         if task_id:
#             try:
#                 print(f"Sending callback: task {task_id} started")
#                 requests.post(self.callback_url, data={"task_id": task_id, "status": "started"})
#             except Exception as e:
#                 print(f"Warning: failed to send start callback: {e}")
#         for sub in subs:
#             print(f"{sub['start']:.2f} → {sub['end']:.2f} | {sub['speaker']}: {sub['text']}")
#         print(f"Loaded {len(subs)} subtitles")

#         # Collect segment info
#         sr = 24000
#         segments = []
#         for i, sub in enumerate(subs, 1):
#             speaker, text, gender = sub["speaker"], sub["text"], sub["gender"]
#             start, end = sub["start"], sub["end"]

#             if end <= start:
#                 print(f"Skipping invalid segment {i}: end time {end} <= start time {start}")
#                 continue

#             voice = self.select_voice(speaker, gender)
#             out_path = os.path.join(out_dir, f"line_{i}.wav")

#             print(f"[{speaker}] {text}  ->  {voice} [{start:.2f} → {end:.2f}]")
#             await self.synthesize_edge(text, voice, out_path)
#             segments.append((start, end, out_path))
#         print("\nAligning all audio into timeline...")

#         sr = 24000
#         # Calculate total length from last end time
#         total_duration = int(max(end for _, end, _ in segments) * sr)
#         final_audio = np.zeros(total_duration, dtype=np.float32)

#         for start, end, file_path in segments:
#             audio, file_sr = sf.read(file_path)
#             audio = audio.astype(np.float32)
#             if file_sr != sr:
#                 raise ValueError(f"Sample rate mismatch: {file_sr} != {sr}")
#             start_idx = int(start * sr)

#             if start_idx >= len(final_audio):
#                 print(f"Skipping segment starting at {start:.2f}s beyond final audio length")
#                 continue

#             max_len = len(final_audio) - start_idx
#             audio = audio[:max_len]  # trim if too long
#             # end_idx = start_idx + len(audio)

#             # Place audio in the timeline
#             final_audio[start_idx:start_idx + len(audio)] += audio
#             # final_audio[start_idx:end_idx] = audio[: min(len(audio), len(final_audio) - start_idx)]

#         # Save final mix
#         try:
#             sf.write(final_file, final_audio, sr, subtype='PCM_16')
#             print(f"\nFinal audio generated: {final_file}")
#             # If task_id and callback_url are provided, notify completion and attach the file
#             if task_id:
#                 try:
#                     with open(final_file, "rb") as f:
#                         print(f"Sending callback: task {task_id} completed")
#                         requests.post(self.callback_url, data={"task_id": task_id, "status": "completed"}, files={"result_file": f})
#                 except Exception as e:
#                     print(f"Warning: failed to send completion callback: {e}")
            
#             # Cleanup: remove all line_*.wav files in out_dir
#             for filename in os.listdir(out_dir):
#                 if filename.startswith("line_"):
#                     file_path = os.path.join(out_dir, filename)
#                     try:
#                         os.remove(file_path)
#                         print(f"Removed temporary file: {file_path}")
#                     except Exception as e:
#                         print(f"Failed to remove file {file_path}: {e}")

#         except Exception as e:
#             print(f"Failed to write final audio: {e}")
#             if task_id:
#                 try:
#                     print(f"Sending callback: task {task_id} failed")
#                     requests.post(self.callback_url, data={"task_id": task_id, "status": "failed", "error": str(e)})
#                 except Exception as e2:
#                     print(f"Warning: failed to send failure callback: {e2}")











# ======================== Applying rubberband time-stretching to fit segments =======================

# import asyncio
# import edge_tts
# import pysrt
# import requests
# import os
# import librosa
# import numpy as np
# import soundfile as sf
# from scripts.srt_parser import parse_srt
# import pyrubberband as pyrb

# from config.voices import EDGE_TTS_VOICENAME_MAPPING, Language, VoiceGender


# class TTSGenerator:
#     def __init__(self, model: str = "edge-tts", language: Language = Language.ENGLISH):
#         self.model = model
#         self.language = language
#         self.callback_url = "http://164.52.192.2:8858/callback/result"
#         self.voice_allocation = {}  # speaker -> voice
#         self.used_voices = {VoiceGender.MALE: [], VoiceGender.FEMALE: []}
#         # Optional URL to POST task status callbacks to. If None, no callbacks are sent.
#         # self.callback_url = callback_url

#     def select_voice(self, speaker: str, gender: str) -> str:
#         gender_enum = VoiceGender.FEMALE if gender.lower() == "female" else VoiceGender.MALE
#         available = EDGE_TTS_VOICENAME_MAPPING[self.language][gender_enum.value]

#         # Assign unique voice per speaker
#         if speaker not in self.voice_allocation:
#             used = self.used_voices[gender_enum]
#             voice = available[len(used) % len(available)]
#             self.voice_allocation[speaker] = voice
#             used.append(voice)

#         return self.voice_allocation[speaker]

#     async def synthesize_edge(self, text: str, voice: str, out_file: str):
#         communicate = edge_tts.Communicate(text, voice)
#         await communicate.save(out_file)

#     async def process_srt(self, srt_file: str, out_dir: str = "outputs", final_file: str = "final_output.wav", task_id: str = None):
#         os.makedirs(out_dir, exist_ok=True)
#         print(f"==================task_id: {task_id}=================")
#         subs = parse_srt(srt_file)
#         # If task_id and callback_url were provided, notify remote service that the task started
#         if task_id:
#             try:
#                 print(f"Sending callback: task {task_id} started")
#                 requests.post(self.callback_url, data={"task_id": task_id, "status": "started"})
#             except Exception as e:
#                 print(f"Warning: failed to send start callback: {e}")
#         for sub in subs:
#             print(f"{sub['start']:.2f} → {sub['end']:.2f} | {sub['speaker']}: {sub['text']}")
#         print(f"Loaded {len(subs)} subtitles")

#         # Collect segment info
#         sr = 24000
#         segments = []
#         for i, sub in enumerate(subs, 1):
#             speaker, text, gender = sub["speaker"], sub["text"], sub["gender"]
#             start, end = sub["start"], sub["end"]

#             if end <= start:
#                 print(f"Skipping invalid segment {i}: end time {end} <= start time {start}")
#                 continue

#             voice = self.select_voice(speaker, gender)
#             out_path = os.path.join(out_dir, f"line_{i}.wav")

#             print(f"[{speaker}] {text}  ->  {voice} [{start:.2f} → {end:.2f}]")
#             await self.synthesize_edge(text, voice, out_path)
#             segments.append((start, end, out_path))
#         print("\nAligning all audio into timeline...")

#         # Calculate total length from last end time
#         total_duration = int(max(end for _, end, _ in segments) * sr)
#         final_audio = np.zeros(total_duration, dtype=np.float32)

#         for start, end, file_path in segments:
#             audio, file_sr = sf.read(file_path)
#             audio = audio.astype(np.float32)
#             if file_sr != sr:
#                 raise ValueError(f"Sample rate mismatch: {file_sr} != {sr}")

#             actual_duration = len(audio) / sr
#             desired_duration = end - start

#             # Calculate rate to stretch/compress audio duration
#             if actual_duration > desired_duration:
#                 rate = actual_duration / desired_duration
#             # rate = actual_duration / desired_duration if desired_duration > 0 else 1.0

#             # Limit rate to reasonable bounds to avoid audio artifacts
#                 min_rate, max_rate = 0.5, 2.0
#                 if rate < min_rate:
#                     print(f"Warning: rate {rate:.2f} too slow, limiting to {min_rate}")
#                     rate = min_rate
#                 elif rate > max_rate:
#                     print(f"Warning: rate {rate:.2f} too fast, limiting to {max_rate}")
#                     rate = max_rate

#                 if abs(rate - 1.0) > 0.01:
#                     audio = pyrb.time_stretch(audio, sr, rate)
#                     print(f"Rubberband time-stretch applied [{start:.2f} → {end:.2f}], rate={rate:.3f}")
#             else:
#                 rate = 1.0  # no change
                
#             start_idx = int(start * sr)

#             if start_idx >= len(final_audio):
#                 print(f"Skipping segment starting at {start:.2f}s beyond final audio length")
#                 continue

#             max_len = len(final_audio) - start_idx
#             audio = audio[:max_len]  # trim if too long

#             # Mix audio into final timeline (additive)
#             final_audio[start_idx:start_idx + len(audio)] += audio

#         # Normalize to avoid clipping
#         max_val = np.max(np.abs(final_audio))
#         if max_val > 1.0:
#             final_audio = final_audio / max_val
#             print(f"Normalized final audio by factor {max_val:.3f} to avoid clipping")

#         # Save final mix
#         try:
#             sf.write(final_file, final_audio, sr, subtype='PCM_16')
#             print(f"\nFinal audio generated: {final_file}")
#             # If task_id and callback_url are provided, notify completion and attach the file
#             if task_id:
#                 try:
#                     with open(final_file, "rb") as f:
#                         print(f"Sending callback: task {task_id} completed")
#                         requests.post(self.callback_url, data={"task_id": task_id, "status": "completed"}, files={"result_file": f})
#                 except Exception as e:
#                     print(f"Warning: failed to send completion callback: {e}")

#             # Cleanup: remove all line_*.wav files in out_dir
#             for filename in os.listdir(out_dir):
#                 if filename.startswith("line_"):
#                     file_path = os.path.join(out_dir, filename)
#                     try:
#                         os.remove(file_path)
#                         print(f"Removed temporary file: {file_path}")
#                     except Exception as e:
#                         print(f"Failed to remove file {file_path}: {e}")

#         except Exception as e:
#             print(f"Failed to write final audio: {e}")
#             if task_id:
#                 try:
#                     print(f"Sending callback: task {task_id} failed")
#                     requests.post(self.callback_url, data={"task_id": task_id, "status": "failed", "error": str(e)})
#                 except Exception as e2:
#                     print(f"Warning: failed to send failure callback: {e2}")