# ================== FFMPEG =====================
import os
import subprocess

def ensure_utils_folder():
    os.makedirs("utils", exist_ok=True)

# Separate video and audio using ffmpeg (no decoding in Python)
def separate_video_audio(video_path):
    ensure_utils_folder()
    base_name = os.path.splitext(os.path.basename(video_path))[0]

    audio_path = os.path.join("utils", f"{base_name}_audio.wav")
    video_out_path = os.path.join("utils", f"{base_name}_no_audio.mp4")

    # extract audio
    try:
        subprocess.run([
            "ffmpeg", "-y",
            "-i", video_path,
            "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "2",
            audio_path
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"[+] Audio saved to: {audio_path}")
    except subprocess.CalledProcessError as e:
        print("[ERROR] Failed to extract audio:", e)
        raise

    # try fast stream-copy removal first
    try:
        subprocess.run([
            "ffmpeg", "-y",
            "-i", video_path,
            "-c", "copy", "-an",
            video_out_path
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"[+] Video (no audio) saved to: {video_out_path} [FAST copy mode]")
    except subprocess.CalledProcessError:
        print("[WARN] Fast copy failed — re-encoding video (slower but safer)...")
        subprocess.run([
            "ffmpeg", "-y",
            "-i", video_path,
            "-an",
            "-vcodec", "libx264", "-preset", "ultrafast", "-crf", "18",
            video_out_path
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"[+] Video (no audio) saved to: {video_out_path} [Re-encoded]")

    return audio_path, video_out_path


# Spleeter separation
def separate_vocals_and_music(audio_path):
    ensure_utils_folder()
    output_folder = os.path.join("utils", "spleeter_output")
    os.makedirs(output_folder, exist_ok=True)

    subprocess.run([
        "spleeter", "separate",
        "-p", "spleeter:2stems",
        "-o", output_folder,
        audio_path
    ], check=True)

    base_name = os.path.splitext(os.path.basename(audio_path))[0]
    vocals_path = os.path.join(output_folder, base_name, "vocals.wav")
    music_path = os.path.join(output_folder, base_name, "accompaniment.wav")

    print(f"[+] Vocals saved to: {vocals_path}")
    print(f"[+] Background music saved to: {music_path}")
    return vocals_path, music_path

# Combine silent video + background music (no re-encode)
def combine_video_and_music(video_no_audio_path, music_path, base_name):
    ensure_utils_folder()
    output_path = os.path.join("utils", f"{base_name}.mp4")

    # find video duration
    result = subprocess.run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_no_audio_path
    ], capture_output=True, text=True)
    video_duration = float(result.stdout.strip())

    # trim music if longer
    trimmed_music = os.path.join("utils", f"{base_name}_trimmed_music.wav")
    subprocess.run([
        "ffmpeg", "-y",
        "-i", music_path,
        "-ss", "0",
        "-t", str(video_duration),
        "-acodec", "pcm_s16le",
        trimmed_music
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # mux audio + video (copy video stream)
    subprocess.run([
        "ffmpeg", "-y",
        "-i", video_no_audio_path,
        "-i", trimmed_music,
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_path
    ], check=True)

    print(f"[+] Final video saved to: {output_path}")
    return output_path

def process_video(video_path):
    print(f"[INFO] Starting processing of: {video_path}")
    base_name = os.path.splitext(os.path.basename(video_path))[0]

    audio_path, video_no_audio = separate_video_audio(video_path)
    _, music_path = separate_vocals_and_music(audio_path)
    final_video = combine_video_and_music(video_no_audio, music_path, base_name)
    print("[INFO] All done! Final video at:", final_video)
    return final_video
