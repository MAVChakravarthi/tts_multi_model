# app.py
import uvicorn
from fastapi import FastAPI, UploadFile, Form
from main import main
import os
import tempfile

app = FastAPI(title="Multi-Model TTS Service", version="1.0")

@app.post("/generate_tts")
async def generate_tts(
    srt: UploadFile,
    language: str = Form(...),
    task_id: str = Form(...),
):
    """
    Accept an SRT file and trigger the TTS pipeline.
    """
    # os.makedirs(out_dir, exist_ok=True)

    # Save uploaded SRT to temp
    with tempfile.NamedTemporaryFile(delete=False, suffix=".srt") as temp_srt:
        content = await srt.read()
        temp_srt.write(content)
        temp_srt.flush()
        srt_path = temp_srt.name

    # Run main process
    print(f"Starting TTS generation for {language}... (task_id={task_id})")
    main(srt_path, language, task_id)

    return {"status": "success"}


if __name__ == "__main__":
    # Default port 8080
    uvicorn.run("app:app", host="0.0.0.0", port=8856, reload=True)
