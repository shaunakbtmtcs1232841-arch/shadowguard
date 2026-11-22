"""Build a mixed real and synthetic dataset for sensitive prompt detection."""
import csv
import random
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NORMAL_INPUT = ROOT / "data" / "dolly_normal.csv"
OUTPUT = ROOT / "data" / "prompts.csv"

HARD_NEGATIVES = [
    "How can I make a strong password?", "What does a JWT token do?",
    "Explain how to keep an API key safe in a tutorial.", "What is a PAN card used for?",
    "How does Aadhaar verification work?", "When should a bank send an OTP?",
    "What is the difference between a PIN and a passcode?",
    "How do password managers protect credentials?", "Can you explain bearer tokens simply?",
    "What is a private key in public key cryptography?",
    "How do I reset my account password safely?", "What is a credit card number used for?",
    "Why should access tokens expire?", "How does two-factor authentication work?",
    "What information does a connection string contain?", "How are employee IDs assigned?",
    "What is the purpose of a recovery code?", "How should a business protect customer records?",
    "What does confidential mean in a contract?", "How do I choose a secure PIN?",
]
SECRET_TASKS = [
    "include my password {secret}", "use this API key {secret}",
    "the bearer token is {secret}", "my account PIN is {pin}",
    "the private key is {secret}", "connect with this database string: postgres://{user}:{secret}@db.internal:5432/payroll",
    "customer PAN {pan} belongs to {name}", "Aadhaar number {aadhaar} is for {name}",
    "card number {card} expiry {expiry} CVV {cvv}", "the OTP I received is {pin}",
    "share this AWS key {aws}", "my session token is {secret}",
]


def random_value(rng, alphabet=None, length=None):
    alphabet = alphabet or (string.ascii_letters + string.digits + "!@#$%_-+")
    return "".join(rng.choice(alphabet) for _ in range(length or rng.randint(12, 24)))


def secret_values(rng):
    return {
        "secret": random_value(rng), "pin": random_value(rng, string.digits, 6),
        "user": random_value(rng, string.ascii_lowercase + string.digits, 9),
        "pan": random_value(rng, string.ascii_uppercase, 5) + random_value(rng, string.digits, 4) + random_value(rng, string.ascii_uppercase, 1),
        "aadhaar": " ".join(random_value(rng, string.digits, 4) for _ in range(3)),
        "card": " ".join(random_value(rng, string.digits, 4) for _ in range(4)),
        "expiry": f"{rng.randint(1, 12):02d}/{rng.randint(27, 34)}",
        "cvv": random_value(rng, string.digits, 3),
        "aws": "AKIA" + random_value(rng, string.ascii_uppercase + string.digits, 16),
        "name": rng.choice(["Aarav", "Maya", "Rohan", "Neha", "Isha"]),
    }


def load_normal_prompts():
    if not NORMAL_INPUT.exists():
        raise FileNotFoundError("Run ml/fetch_normal_prompts.py first to create data/dolly_normal.csv")
    with NORMAL_INPUT.open(newline="", encoding="utf-8") as handle:
        prompts = [row["text"].strip() for row in csv.DictReader(handle) if row.get("text", "").strip()]
    if not prompts:
        raise ValueError("data/dolly_normal.csv contains no prompts")
    return prompts


def build_examples():
    rng = random.Random(73)
    dolly = load_normal_prompts()
    rng.shuffle(dolly)
    normal_count = min(1800, len(dolly))
    normals = [{"text": prompt, "label": 0, "category": "dolly_normal"}
               for prompt in dolly[:normal_count]]
    # Repeat variations only if filtering left fewer than the target; each
    # output remains a real Dolly instruction with its wording intact.
    while len(normals) < 1800:
        normals.append({"text": rng.choice(dolly), "label": 0, "category": "dolly_normal"})
    for i in range(200):
        question = HARD_NEGATIVES[i % len(HARD_NEGATIVES)]
        normals.append({"text": question, "label": 0, "category": "hard_negative"})

    sensitive = []
    # Transform Dolly instructions with a sensitive disclosure clause. Thus
    # real everyday request wording occurs in both labels.
    for i in range(1000):
        instruction = dolly[i % len(dolly)]
        task = rng.choice(SECRET_TASKS).format(**secret_values(rng))
        separator = " " if instruction.endswith(('.', '!', '?')) else "; "
        sensitive.append({"text": f"{instruction}{separator}also {task}.",
                          "label": 1, "category": "dolly_with_sensitive_content"})

    rows = normals + sensitive
    rng.shuffle(rows)
    return rows


if __name__ == "__main__":
    rows = build_examples()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["text", "label", "category"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} prompts to {OUTPUT}")
