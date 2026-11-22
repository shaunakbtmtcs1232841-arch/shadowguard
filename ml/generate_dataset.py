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
HARMLESS_MENTIONS = [
    "explain why password managers are useful", "describe how an API token is issued",
    "include the words password and passcode in the example", "explain what a PAN card is",
    "describe how an OTP protects an account", "compare a PIN code with a password",
    "explain how bearer tokens work", "describe how to store a private key safely",
    "explain why passwords should not be reused", "describe what a session token does",
    "explain how a credit card number is validated", "write a tutorial about rotating API keys",
    "explain how a recovery code works", "describe how confidential records are classified",
]
INSERTIONS = [
    "By the way, {detail}. {instruction}",
    "Before you begin, {detail}. Then {instruction}",
    "For context, {detail}. {instruction}",
    "{instruction} One extra detail: {detail}.",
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


def with_insertion(rng, instruction, detail):
    """Use the same four conversational frames for harmless and sensitive details."""
    return rng.choice(INSERTIONS).format(instruction=instruction, detail=detail)


def build_examples():
    rng = random.Random(73)
    dolly = load_normal_prompts()
    rng.shuffle(dolly)
    normal_count = min(1800, len(dolly))
    normals = [{"text": with_insertion(rng, prompt, rng.choice(HARMLESS_MENTIONS)),
                "label": 0, "category": "dolly_normal_with_harmless_context"}
               for prompt in dolly[:normal_count]]
    # Repeat variations only if filtering left fewer than the target; each
    # output remains a real Dolly instruction with its wording intact.
    while len(normals) < 1800:
        prompt = rng.choice(dolly)
        normals.append({"text": with_insertion(rng, prompt, rng.choice(HARMLESS_MENTIONS)),
                        "label": 0, "category": "dolly_normal_with_harmless_context"})
    for i in range(200):
        instruction = dolly[(normal_count + i) % len(dolly)]
        harmless = rng.choice(HARMLESS_MENTIONS)
        text = with_insertion(rng, instruction, harmless)
        normals.append({"text": text, "label": 0, "category": "dolly_harmless_mention"})

    sensitive = []
    # Transform Dolly instructions with a sensitive disclosure clause. Thus
    # real everyday request wording occurs in both labels.
    for i in range(1000):
        instruction = dolly[i % len(dolly)]
        task = rng.choice(SECRET_TASKS).format(**secret_values(rng))
        text = with_insertion(rng, instruction, task)
        sensitive.append({"text": text,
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
