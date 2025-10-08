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
#         raise ValueError(f"❌ Language '{language}' not supported. Use one of: {[l.name for l in Language]}")

#     generator = TTSGenerator(language=language_enum)
#     await generator.process_srt(srt_file, out_dir)

# def main(srt_file: str, language: str = "English", out_dir: str = "outputs"):
#     """
#     Synchronous wrapper for external calls.
#     """
#     asyncio.run(run_tts(srt_file, language, out_dir))


import asyncio
import os
from scripts.generate_tts import TTSGenerator
from config.voices import Language

async def run_tts(srt_file, language, task_id: str = None):
    generator = TTSGenerator(language=Language[language.upper()])
    await generator.process_srt(srt_file, task_id=task_id)

out_dir = "outputs"
os.makedirs(out_dir, exist_ok=True)

def main(srt_file, language, task_id: str = None):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None

    if loop and loop.is_running():
        # Running inside FastAPI or Jupyter
        task = loop.create_task(run_tts(srt_file, language, task_id=task_id))
        return task
    else:
        # Standalone script
        asyncio.run(run_tts(srt_file, language, task_id=task_id))
