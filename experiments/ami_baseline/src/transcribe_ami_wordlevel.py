#!/usr/bin/env python3
"""Generate Faster-Whisper transcription with word-level timestamps.

Example:
    python3 transcribe_ami_wordlevel.py --meeting EN2003a

Existing segment-level transcription files are not modified.
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from faster_whisper import WhisperModel

DEFAULT_AUDIO_ROOT = Path("/data/ami-official/amicorpus")
DEFAULT_OUTPUT_ROOT = Path("/data/ami-results/transcripts_wordlevel")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Transcribe an AMI meeting with word-level timestamps."
    )
    parser.add_argument("--meeting", default="EN2003a")
    parser.add_argument("--audio-root", type=Path, default=DEFAULT_AUDIO_ROOT)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    parser.add_argument("--model", default="small")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--compute-type", default="int8")
    parser.add_argument("--beam-size", type=int, default=5)
    parser.add_argument("--language", default="en")
    return parser.parse_args()


def main():
    args = parse_args()

    audio_file = (
        args.audio_root / args.meeting / "audio"
        / f"{args.meeting}.Mix-Headset.wav"
    )
    if not audio_file.is_file():
        raise FileNotFoundError(f"Audio file not found: {audio_file}")

    args.output_root.mkdir(parents=True, exist_ok=True)

    print(f"Meeting: {args.meeting}")
    print(f"Audio: {audio_file}")
    print(
        f"Loading model={args.model}, device={args.device}, "
        f"compute_type={args.compute_type}"
    )

    model = WhisperModel(
        args.model,
        device=args.device,
        compute_type=args.compute_type,
    )

    print("Starting transcription with word_timestamps=True ...")
    segments, info = model.transcribe(
        str(audio_file),
        language=args.language,
        beam_size=args.beam_size,
        word_timestamps=True,
    )

    segment_results = []
    all_words = []
    full_text_parts = []

    for segment in segments:
        segment_text = (segment.text or "").strip()
        full_text_parts.append(segment_text)

        words = []
        for word in (segment.words or []):
            item = {
                "start": float(word.start),
                "end": float(word.end),
                "word": word.word,
                "probability": (
                    float(word.probability)
                    if word.probability is not None else None
                ),
            }
            words.append(item)
            all_words.append(item)

        segment_results.append({
            "start": float(segment.start),
            "end": float(segment.end),
            "text": segment_text,
            "words": words,
        })

        print(
            f"\rProcessed through {segment.end:.1f}s "
            f"({len(segment_results)} segments, {len(all_words)} words)",
            end="",
            flush=True,
        )

    print()

    result = {
        "meeting_id": args.meeting,
        "audio_file": str(audio_file),
        "model": args.model,
        "device": args.device,
        "compute_type": args.compute_type,
        "language": info.language,
        "language_probability": float(info.language_probability),
        "duration_seconds": float(info.duration),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "timestamp_level": "word",
        "segments": segment_results,
        "words": all_words,
        "text": " ".join(full_text_parts),
    }

    json_path = args.output_root / f"{args.meeting}_wordlevel.json"
    txt_path = args.output_root / f"{args.meeting}_wordlevel.txt"

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    with txt_path.open("w", encoding="utf-8") as f:
        for word in all_words:
            f.write(
                f"[{word['start']:.3f} - {word['end']:.3f}] "
                f"{word['word']}\n"
            )

    print("\nTranscription completed.")
    print(f"Segments: {len(segment_results)}")
    print(f"Words with timestamps: {len(all_words)}")
    print(f"JSON: {json_path}")
    print(f"TXT: {txt_path}")

    if not all_words:
        print(
            "WARNING: No word timestamps were returned. "
            "Check the Faster-Whisper version and transcription output."
        )


if __name__ == "__main__":
    main()
