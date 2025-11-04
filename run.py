# run.py
import argparse
from main import main

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-model TTS Generator")
    parser.add_argument("--srt", type=str, required=True, help="Input SRT file")
    parser.add_argument("--language", type=str, default="English", help="Language (English, Hindi, Telugu, Tamil, etc.)")
    parser.add_argument("--input_video", type=str, required =True, default=None, help="Input video file for media separation")
    parser.add_argument("--task_id", type=str, default=None, help="Optional task ID for tracking")
    args = parser.parse_args()

    main(args.srt, args.language, args.input_video, task_id=args.task_id)
