#!/usr/bin/env python3
"""Inspect Faster-Whisper word-level transcription output."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default="/data/ami-results/transcripts_wordlevel/EN2003a_wordlevel.json",
        help="Path to the word-level transcription JSON",
    )
    parser.add_argument("--samples", type=int, default=15)
    args = parser.parse_args()

    path = Path(args.input)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    with path.open(encoding="utf-8") as file:
        data = json.load(file)

    segments = data.get("segments", [])
    words = data.get("words", [])

    # Support files where words are stored only inside each segment.
    if not words:
        words = [
            word
            for segment in segments
            for word in segment.get("words", [])
        ]

    print(f"Meeting/audio: {data.get('audio_file', 'unknown')}")
    print(f"Model: {data.get('model', 'unknown')}")
    print(f"Duration: {data.get('duration_seconds', 'unknown')} seconds")
    print(f"Segments: {len(segments)}")
    print(f"Words: {len(words)}")

    print("\nTop-level keys:")
    print(", ".join(data.keys()))

    if segments:
        print("\nFirst segment keys:")
        print(", ".join(segments[0].keys()))

    if words:
        print("\nFirst word keys:")
        print(", ".join(words[0].keys()))

    print(f"\nFirst {min(args.samples, len(words))} words:")
    for index, word in enumerate(words[: args.samples], start=1):
        print(
            f"{index:>3}. "
            f"{float(word.get('start', 0)):.3f} - "
            f"{float(word.get('end', 0)):.3f} | "
            f"{word.get('word', word.get('text', ''))!r} | "
            f"probability={word.get('probability', 'n/a')}"
        )

    invalid = []
    for index, word in enumerate(words):
        try:
            start = float(word["start"])
            end = float(word["end"])
            if end < start:
                invalid.append((index, start, end, "end_before_start"))
        except (KeyError, TypeError, ValueError):
            invalid.append((index, None, None, "missing_or_invalid_timestamp"))

    print(f"\nWords with invalid timestamps: {len(invalid)}")
    for item in invalid[:10]:
        print(item)


if __name__ == "__main__":
    main()
