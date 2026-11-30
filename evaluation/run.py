import argparse
import csv
import json
import platform
import re
from importlib.metadata import version
from pathlib import Path
from statistics import mean

from jiwer import wer

from backend.speech import MODEL, AudioError, model, process

MINIMUM = {"development": 3, "validation": 5, "test": 10}


def normalize(text):
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def evaluate(entries, directory, enhance):
    results = []
    for row in entries:
        reference = normalize(row["reference"])
        item = {"file": row["file"], "reference": row["reference"], "condition": row["condition"]}
        try:
            path = directory / row["file"]
            result, _ = process(path.read_bytes(), path.name, enhance)
            item.update(transcript=result["transcript"], metrics=result["metrics"], speech_regions=result["speech_regions"])
            if not result["transcript"]:
                item["error"] = result["notice"]
        except AudioError as exc:
            item.update(transcript="", error=str(exc))
        item["wer"] = wer(reference, normalize(item["transcript"]))
        results.append(item)

    successes = [item for item in results if "error" not in item]
    return {
        "corpus_wer": wer([normalize(item["reference"]) for item in results],
                          [normalize(item["transcript"]) for item in results]),
        "success_count": len(successes), "failure_count": len(results) - len(successes),
        "mean_processing_seconds": mean(item["metrics"]["processing_seconds"] for item in successes) if successes else None,
        "mean_real_time_factor": mean(item["metrics"]["real_time_factor"] for item in successes) if successes else None,
        "recordings": results,
    }


def main():
    parser = argparse.ArgumentParser(description="Compare original and enhanced speech recognition on one fixed data split.")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--split", choices=MINIMUM, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with args.manifest.open(encoding="utf-8-sig", newline="") as handle:
        entries = [row for row in csv.DictReader(handle) if row["split"] == args.split]
    if len(entries) < MINIMUM[args.split] or len({row['file'] for row in entries}) != len(entries):
        parser.error(f"The {args.split} split requires at least {MINIMUM[args.split]} distinct recordings.")
    for row in entries:
        if not normalize(row["reference"]):
            parser.error(f"Missing reference transcript for {row['file']}.")
        if not (args.manifest.parent / row["file"]).is_file():
            parser.error(f"Recording not found: {row['file']}.")

    model()
    output = {
        "split": args.split, "model": MODEL, "device": "CPU", "compute_type": "int8",
        "platform": platform.platform(), "processor": platform.processor(),
        "faster_whisper": version("faster-whisper"),
        "original": evaluate(entries, args.manifest.parent, False),
        "enhanced": evaluate(entries, args.manifest.parent, True),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2), encoding="utf-8")
    for name in ("original", "enhanced"):
        result = output[name]
        print(f"{name:8} WER {result['corpus_wer']:.1%} | {result['success_count']} complete | {result['failure_count']} failed")
    print(args.out)


if __name__ == "__main__":
    main()
