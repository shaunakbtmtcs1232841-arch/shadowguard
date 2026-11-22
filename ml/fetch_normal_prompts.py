"""Fetch and filter Dolly 15K instruction prompts for normal examples."""
import csv
import json
import random
import urllib.request
from pathlib import Path

from regex_baseline import predict as regex_predict

ROOT = Path(__file__).resolve().parents[1]
DATA_URL = "https://huggingface.co/datasets/databricks/databricks-dolly-15k/resolve/main/databricks-dolly-15k.jsonl"
OUTPUT = ROOT / "data" / "dolly_normal.csv"


def fetch_prompts():
    """Download Dolly and return up to 2,000 regex-clean instructions."""
    with urllib.request.urlopen(DATA_URL, timeout=60) as response:
        lines = response.read().decode("utf-8").splitlines()
    prompts = []
    seen = set()
    for line in lines:
        record = json.loads(line)
        instruction = " ".join(str(record.get("instruction", "")).split())
        if instruction and instruction.casefold() not in seen and not regex_predict(instruction):
            prompts.append(instruction)
            seen.add(instruction.casefold())
    random.Random(73).shuffle(prompts)
    return prompts[:2000]


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    prompts = fetch_prompts()
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["text"])
        writer.writeheader()
        writer.writerows({"text": prompt} for prompt in prompts)
    print(f"Saved {len(prompts)} filtered prompts to {OUTPUT}")
