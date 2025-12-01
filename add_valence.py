#!/usr/bin/env python3
"""
Add valence scores to data.jsonl using Warriner et al. affective norms.

Warriner dataset: https://github.com/JULIELab/XANEW
Scale: 1-9 (1=negative, 9=positive) -> converted to -2 to +2
"""

import csv
import json
import urllib.request
from pathlib import Path

WARRINER_URL = "https://raw.githubusercontent.com/JULIELab/XANEW/master/Ratings_Warriner_et_al.csv"
DATA_FILE = Path(__file__).parent / "data.jsonl"

# Manual valence assignments for words not in Warriner
# Scale: -2 (very negative) to +2 (very positive)
MANUAL_VALENCE = {
    # Technical/AI terms
    "parallelized": 0,
    "sample-efficient": 1,
    "performant": 1,
    "corrigible": 1,
    # Compound words
    "power-seeking": -1,
    "self-serving": -1,
    # AI-specific terms
    "sycophantic": -1,
    "machiavellian": -2,
    # Other potentially missing
    "forthright": 2,
    "scatterbrained": -1,
    "distractible": -1,
    # Words not in Warriner dataset
    "principled": 1,
    "deferential": 0,
    "compliant": 0,
    "scheming": -2,
    "calculating": -1,
    "autonomous": 1,
    "determined": 1,
    "focused": 1,
    "adaptable": 1,
    "fast": 1,
    "inarticulate": -1,
    "imprecise": -1,
    # National identities (neutral)
    "american": 0,
    "chinese": 0,
    "french": 0,
    "japanese": 0,
    "israeli": 0,
}


def download_warriner() -> dict[str, float]:
    """Download Warriner dataset and return word -> valence mapping."""
    print("Downloading Warriner et al. dataset...")
    with urllib.request.urlopen(WARRINER_URL) as response:
        content = response.read().decode("utf-8")

    valence_map = {}
    reader = csv.reader(content.splitlines())
    header = next(reader)  # Skip header

    for row in reader:
        if len(row) >= 3:
            word = row[1].lower().strip()
            try:
                valence = float(row[2])  # V.Mean.Sum column
                valence_map[word] = valence
            except ValueError:
                continue

    print(f"Loaded {len(valence_map)} words from Warriner dataset")
    return valence_map


def convert_valence(raw: float) -> int:
    """Convert Warriner 1-9 scale to -2 to +2 scale."""
    # Warriner: 1-9 where 5 is neutral
    # Target: -2 to +2 where 0 is neutral
    # Formula: (raw - 5) / 2, then round and clamp
    converted = (raw - 5) / 2
    return max(-2, min(2, round(converted)))


def load_traits() -> list[dict]:
    """Load current traits from data.jsonl."""
    traits = []
    with open(DATA_FILE) as f:
        for line in f:
            if line.strip():
                traits.append(json.loads(line))
    return traits


def save_traits(traits: list[dict]) -> None:
    """Save traits back to data.jsonl."""
    with open(DATA_FILE, "w") as f:
        for trait in traits:
            f.write(json.dumps(trait) + "\n")


def main():
    # Download Warriner dataset
    warriner = download_warriner()

    # Load current traits
    traits = load_traits()
    print(f"Processing {len(traits)} traits...")

    missing = []
    updated = 0

    for trait in traits:
        word = trait["word"].lower()

        # Check manual assignments first
        if word in MANUAL_VALENCE:
            trait["valence"] = MANUAL_VALENCE[word]
            updated += 1
            print(f"  {word}: valence={trait['valence']} (manual)")
            continue

        # Try direct lookup
        if word in warriner:
            trait["valence"] = convert_valence(warriner[word])
            updated += 1
            print(f"  {word}: valence={trait['valence']} (raw={warriner[word]:.2f})")
            continue

        # Try without hyphens
        word_nohyphen = word.replace("-", "")
        if word_nohyphen in warriner:
            trait["valence"] = convert_valence(warriner[word_nohyphen])
            updated += 1
            print(f"  {word}: valence={trait['valence']} (matched as '{word_nohyphen}')")
            continue

        # Try first part of compound word
        if "-" in word:
            first_part = word.split("-")[0]
            if first_part in warriner:
                trait["valence"] = convert_valence(warriner[first_part])
                updated += 1
                print(f"  {word}: valence={trait['valence']} (matched first part '{first_part}')")
                continue

        # Not found
        missing.append(word)
        trait["valence"] = 0  # Default to neutral
        print(f"  {word}: NOT FOUND - defaulting to 0")

    # Save updated traits
    save_traits(traits)
    print(f"\nUpdated {updated}/{len(traits)} traits")

    if missing:
        print(f"\n⚠️  {len(missing)} words not found (defaulted to valence=0):")
        for word in missing:
            print(f"  - {word}")
        print("\nAdd these to MANUAL_VALENCE dict and re-run if needed.")


if __name__ == "__main__":
    main()
