#!/usr/bin/env python3

import argparse
import json
from pathlib import Path
from collections import Counter, defaultdict


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def get_diarization_turns(data):
    turns = []

    for segment in data["segments"]:
        turns.append({
            "start": float(segment["start"]),
            "end": float(segment["end"]),
            "speaker": segment["speaker"]
        })

    return sorted(turns, key=lambda x: x["start"])


def calculate_overlap(word_start, word_end, turn_start, turn_end):
    return max(
        0.0,
        min(word_end, turn_end) - max(word_start, turn_start)
    )


def assign_speakers(words, turns):
    aligned_words = []

    for index, word in enumerate(words):

        start = float(word["start"])
        end = float(word["end"])
        duration = end - start

        overlap_by_speaker = defaultdict(float)

        for turn in turns:

            if turn["start"] >= end:
                break

            if turn["end"] <= start:
                continue

            overlap = calculate_overlap(
                start,
                end,
                turn["start"],
                turn["end"]
            )

            if overlap > 0:
                overlap_by_speaker[turn["speaker"]] += overlap

        ranked = sorted(
            overlap_by_speaker.items(),
            key=lambda x: x[1],
            reverse=True
        )

        primary_speaker = ranked[0][0] if ranked else None
        max_overlap = ranked[0][1] if ranked else 0.0

        speakers = []

        for speaker, overlap in ranked:

            ratio = overlap / duration if duration > 0 else 0

            if speaker == primary_speaker:
                speakers.append(speaker)

            elif (
                overlap >= 0.08
                and ratio >= 0.30
                and overlap >= 0.5 * max_overlap
            ):
                speakers.append(speaker)

        aligned_words.append({
            "index": index,
            "start": start,
            "end": end,
            "duration": duration,
            "word": word.get("word", word.get("text", "")),
            "probability": word.get("probability"),
            "speaker": primary_speaker,
            "speakers": speakers,
            "speaker_overlap_seconds": {
                speaker: round(overlap, 4)
                for speaker, overlap in ranked
            }
        })

    return aligned_words


def build_utterances(words, max_gap=0.8):
    utterances = []
    current = None

    for word in words:

        speaker = word["speaker"]

        if speaker is None:
            if current is not None:
                utterances.append(current)
                current = None
            continue

        new_utterance = (
            current is None
            or current["speaker"] != speaker
            or word["start"] - current["end"] > max_gap
        )

        if new_utterance:

            if current is not None:
                utterances.append(current)

            current = {
                "start": word["start"],
                "end": word["end"],
                "duration": word["end"] - word["start"],
                "speaker": speaker,
                "text": word["word"].strip(),
                "words": [word]
            }

        else:

            current["end"] = word["end"]
            current["duration"] = current["end"] - current["start"]
            current["text"] += word["word"]
            current["words"].append(word)

    if current is not None:
        utterances.append(current)

    return utterances


def write_text(path, meeting_id, summary, utterances, words):

    with open(path, "w", encoding="utf-8") as f:

        f.write(f"Meeting: {meeting_id}\n")
        f.write("=" * 70 + "\n\n")

        f.write("SUMMARY\n")
        f.write(f"Total words: {summary['word_count']}\n")
        f.write(f"Assigned words: {summary['assigned_word_count']}\n")
        f.write(f"Unassigned words: {summary['unassigned_word_count']}\n")
        f.write(
            f"Multiple-speaker words: "
            f"{summary['multi_speaker_word_count']}\n"
        )
        f.write(f"Utterances: {summary['utterance_count']}\n\n")

        f.write("UTTERANCES\n")
        f.write("=" * 70 + "\n")

        for utterance in utterances:

            f.write(
                f"[{utterance['start']:.2f}-{utterance['end']:.2f}] "
                f"{utterance['speaker']}: "
                f"{utterance['text'].strip()}\n"
            )

        f.write("\nUNASSIGNED WORDS\n")
        f.write("=" * 70 + "\n")

        for word in words:

            if word["speaker"] is None:

                f.write(
                    f"[{word['start']:.2f}-{word['end']:.2f}] "
                    f"{word['word']}\n"
                )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--transcript",
        default="/data/ami-results/transcripts_wordlevel/EN2003a_wordlevel.json"
    )

    parser.add_argument(
        "--diarization",
        default="/data/ami-results/diarization/EN2003a.json"
    )

    parser.add_argument(
        "--output-dir",
        default="/data/ami-results/aligned_wordlevel"
    )

    parser.add_argument(
        "--meeting",
        default="EN2003a"
    )

    parser.add_argument(
        "--max-gap",
        type=float,
        default=0.8
    )

    args = parser.parse_args()

    transcript = load_json(args.transcript)
    diarization = load_json(args.diarization)

    words = transcript.get("words", [])

    if not words:
        words = [
            word
            for segment in transcript["segments"]
            for word in segment.get("words", [])
        ]

    if not words:
        raise ValueError("No word-level timestamps found.")

    turns = get_diarization_turns(diarization)

    if not turns:
        raise ValueError("No diarization turns found.")

    print(f"Meeting: {args.meeting}")
    print(f"Input words: {len(words)}")
    print(f"Diarization turns: {len(turns)}")

    aligned_words = assign_speakers(words, turns)

    utterances = build_utterances(
        aligned_words,
        max_gap=args.max_gap
    )

    speaker_counts = Counter(
        word["speaker"]
        for word in aligned_words
        if word["speaker"] is not None
    )

    summary = {
        "word_count": len(aligned_words),

        "assigned_word_count": sum(
            word["speaker"] is not None
            for word in aligned_words
        ),

        "unassigned_word_count": sum(
            word["speaker"] is None
            for word in aligned_words
        ),

        "multi_speaker_word_count": sum(
            len(word["speakers"]) > 1
            for word in aligned_words
        ),

        "utterance_count": len(utterances),

        "speaker_word_counts": dict(speaker_counts)
    }

    result = {
        "meeting_id": args.meeting,

        "alignment_method": "word_turn_temporal_overlap",

        "transcript_file": args.transcript,

        "diarization_file": args.diarization,

        "summary": summary,

        "words": aligned_words,

        "utterances": utterances
    }

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    json_path = (
        output_dir /
        f"{args.meeting}_wordlevel_aligned.json"
    )

    txt_path = (
        output_dir /
        f"{args.meeting}_wordlevel_aligned.txt"
    )

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    write_text(
        txt_path,
        args.meeting,
        summary,
        utterances,
        aligned_words
    )

    print("\nAlignment completed.")
    print(f"Words assigned: {summary['assigned_word_count']}")
    print(f"Words unassigned: {summary['unassigned_word_count']}")
    print(
        f"Words with multiple speaker candidates: "
        f"{summary['multi_speaker_word_count']}"
    )
    print(f"Utterances: {summary['utterance_count']}")

    print("\nSpeaker word counts:")

    for speaker, count in sorted(speaker_counts.items()):
        print(f"  {speaker}: {count}")

    print(f"\nJSON: {json_path}")
    print(f"TXT: {txt_path}")


if __name__ == "__main__":
    main()