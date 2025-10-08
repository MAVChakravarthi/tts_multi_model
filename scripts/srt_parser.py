import re
from datetime import datetime, timedelta


def parse_timestamp(ts: str) -> float:
    """Convert SRT timestamp (00:00:04,478) to total seconds."""
    try:
        t = datetime.strptime(ts.strip(), "%H:%M:%S,%f")
        return timedelta(hours=t.hour, minutes=t.minute, seconds=t.second, microseconds=t.microsecond).total_seconds()
    except ValueError:
        raise ValueError(f"Invalid timestamp format: '{ts}'")


def parse_srt(file_path: str):
    """
    Parse custom SRT format into list of dicts with metadata.
    Handles lines like:
    00:00:04,478 --> 00:00:08,958 | Speaker_1 | Female | Neutral
    In the village...
    """
    with open(file_path, "r", encoding="utf-8") as f:
        content = f.read()

    blocks = re.split(r"\n\s*\n", content.strip())
    parsed = []

    for block in blocks:
        lines = block.strip().split("\n")
        if len(lines) < 2:
            continue  # not a valid subtitle block

        # Extract index (optional), timestamp and metadata
        if re.match(r"^\d+$", lines[0].strip()):
            lines = lines[1:]  # remove index if present

        timestamp_line = lines[0].strip()
        text = " ".join(line.strip() for line in lines[1:])

        # Parse timestamp and metadata
        parts = [p.strip() for p in timestamp_line.split("|")]
        if len(parts) < 4:
            print(f"Skipping malformed block (missing metadata):\n{block}\n")
            continue

        try:
            time_range = parts[0]
            speaker = parts[1]
            gender = parts[2]
            emotion = parts[3]

            start_str, end_str = [t.strip() for t in time_range.split("-->")]
            start = parse_timestamp(start_str)
            end = parse_timestamp(end_str)

            if end <= start:
                print(f"Skipping invalid segment: end time {end:.2f} <= start time {start:.2f}")
                continue

            parsed.append({
                "speaker": speaker,
                "gender": gender,
                "emotion": emotion,
                "text": text,
                "start": start,
                "end": end
            })

        except Exception as e:
            print(f"Error parsing block:\n{block}\nError: {e}\n")
            continue

    return parsed
