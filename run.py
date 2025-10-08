# run.py
import argparse
from main import main

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Multi-model TTS Generator")
    parser.add_argument("--srt", type=str, required=True, help="Input SRT file")
    parser.add_argument("--language", type=str, default="English", help="Language (English, Hindi, Telugu, Tamil, etc.)")
    parser.add_argument("--callback_url", type=str, default=None, help="Optional callback URL to POST status updates to")
    args = parser.parse_args()

    main(args.srt, args.language, task_id=args.task_id)
