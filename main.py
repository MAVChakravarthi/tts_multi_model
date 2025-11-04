import asyncio
import os
from moviepy.editor import VideoFileClip, AudioFileClip, CompositeAudioClip
from scripts.generate_tts import TTSGenerator
from config.voices import Language
from scripts.separate_media import process_video

out_dir = "outputs"
os.makedirs(out_dir, exist_ok=True)


def combine_audio_with_video(video_path: str, wav_path: str, output_path: str):
    """Replace audio track of `video_path` with `wav_path` and save to `output_path`.

    Returns the `output_path` on success.
    """
    print(f"[INFO] Combining video ({video_path}) with audio ({wav_path}) => {output_path}")
    video = VideoFileClip(video_path)
    new_audio = AudioFileClip(wav_path)

    try:
        # Ensure new audio does not exceed video length
        if new_audio.duration and new_audio.duration > video.duration:
            new_audio = new_audio.subclip(0, video.duration)
            print(f"[INFO] Trimmed new audio to video duration ({video.duration:.2f}s)")

        original_audio = video.audio

        if original_audio is None:
            # No existing audio — simply set the new audio
            final_audio = new_audio
            print("[INFO] Video has no original audio; using new audio only.")
        else:
            # Trim original audio if longer than video
            if original_audio.duration and original_audio.duration > video.duration:
                original_audio = original_audio.subclip(0, video.duration)

            # Reduce original audio volume so the new audio (TTS) is clearer.
            # Default reduction factor: 0.6 (60% of original volume). Adjust as needed.
            reduction_factor = 0.4
            try:
                original_audio = original_audio.volumex(reduction_factor)
                print(f"[INFO] Reduced original audio volume by factor {reduction_factor}.")
            except Exception:
                # volumex may fail for some audio types; continue without reducing if that happens
                print("[WARN] Could not apply volume reduction to original audio; proceeding without change.")

            # Mix/overlay both audio tracks. CompositeAudioClip will play them together.
            composite = CompositeAudioClip([original_audio, new_audio.set_start(0)])
            final_audio = composite
            print("[INFO] Mixed reduced original video audio with new audio.")

        final = video.set_audio(final_audio)

        # Export (ensure audio_fps is set so ffmpeg embeds the track)
        final.write_videofile(
            output_path,
            codec="libx264",
            audio_codec="aac",
            audio_bitrate="192k",
            audio_fps=44100,
            preset="medium",
            threads=4,
            ffmpeg_params=["-strict", "-2"]
        )
        print(f"[INFO] Combined file saved: {output_path}")
        return output_path
    finally:
        # Close clips to free resources
        try:
            new_audio.close()
        except Exception:
            pass
        try:
            if original_audio is not None:
                original_audio.close()
        except Exception:
            pass
        try:
            video.close()
        except Exception:
            pass


async def run_tts(srt_file, language, video_file: str = None, task_id: str = None, out_dir: str = None):
    """Run TTS generation and (optionally) media separation concurrently.

    - TTS: async call to generator.process_srt(...)
    - Media separation: blocking work; run in a thread with asyncio.to_thread
    """
    try:
        # Prefer attribute lookup to preserve same behavior as previous implementation
        language_enum = getattr(Language, language.upper())
    except AttributeError:
        raise ValueError(f"Language '{language}' not supported. Use one of: {[l.name for l in Language]}")

    generator = TTSGenerator(language=language_enum)
    # ensure an out_dir value
    out_dir = out_dir or globals().get("out_dir", "outputs")
    os.makedirs(out_dir, exist_ok=True)

    # prepare deterministic final wav path (so we know where to look for it)
    final_wav_name = f"final_{task_id or 'output'}.wav"
    final_wav_path = os.path.join(out_dir, final_wav_name)

    # Prepare the coroutine for TTS (generator.process_srt is expected to be async)
    tts_coro = generator.process_srt(srt_file, out_dir=out_dir, final_file=final_wav_path, task_id=task_id)
    print(f"tts_coro: {tts_coro}")

    if video_file:
        # process_video is blocking (uses moviepy/subprocess). Run in a thread to avoid blocking event loop.
        media_task = asyncio.to_thread(process_video, video_file)
        print(f"media_task: {media_task}")

        # Run both concurrently and capture results: (tts_result_wav, media_result_mp4)
        tts_result, media_result = await asyncio.gather(tts_coro, media_task)

        # If both returned paths, combine them into a final mp4
        if tts_result and media_result:
            base_name = os.path.splitext(os.path.basename(media_result))[0]
            final_out_name = f"{base_name}_{language}.mp4"
            final_out_path = os.path.join(out_dir, final_out_name)
            combined = await asyncio.to_thread(combine_audio_with_video, media_result, tts_result, final_out_path)
            return combined
        else:
            # If one of them failed/returned None, return what we have
            return media_result or tts_result
    else:
        # Only TTS requested — return path to final wav
        tts_result = await tts_coro
        return tts_result


def main(srt_file, language, video_file=None, task_id: str = None):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # Running inside FastAPI or Jupyter
        task = loop.create_task(run_tts(srt_file, language, video_file, task_id=task_id))
        return task
    else:
        # Standalone script
        asyncio.run(run_tts(srt_file, language, video_file, task_id=task_id))








# # main.py
# import asyncio
# import os
# from scripts.generate_tts import TTSGenerator
# from config.voices import Language

# async def run_tts(srt_file: str, language: str = "English", out_dir: str = "outputs"):
#     """
#     Main entry function for TTS pipeline.
    
#     :param srt_file: Path to SRT file
#     :param language: Language name (English, Hindi, Telugu, Tamil, etc.)
#     :param out_dir: Output directory
#     """
#     os.makedirs(out_dir, exist_ok=True)

#     try:
#         language_enum = getattr(Language, language.upper())
#     except AttributeError:
#         raise ValueError(f" Language '{language}' not supported. Use one of: {[l.name for l in Language]}")

#     generator = TTSGenerator(language=language_enum)
#     await generator.process_srt(srt_file, out_dir)

# def main(srt_file: str, language: str = "English", out_dir: str = "outputs"):
#     """
#     Synchronous wrapper for external calls.
#     """
#     asyncio.run(run_tts(srt_file, language, out_dir))