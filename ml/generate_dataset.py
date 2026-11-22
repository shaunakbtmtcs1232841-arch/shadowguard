"""Create a balanced synthetic prompt dataset with shared wording cues."""
import csv
import random
import string
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "prompts.csv"

# These pools are deliberately shared across labels so the model must attend to
# the information being disclosed, rather than incidental writing style.
FRAMES = [
    "{body}", "Can you help me with this: {body}", "Please review this {word}: {body}",
    "quick q, {body}", "Yaar, {body}", "bhai can you check this, {body}",
    "Need help asap — {body}", "I think this has a typo: {body}",
    "For the {word}, {body}", "Hey, {body}", "pls see below: {body}",
    "Is this okay? {body}", "One thing — {body}", "Can u explain: {body}",
    "I am sharing this for a {word}: {body}", "Actually {body}",
]
FILLERS = ["sample", "demo", "test", "example", "mock", "fake", "draft", "today", "urgent", "FYI"]
NUMBERS = [str(random.Random(i).randint(11, 987654)) for i in range(40)]
DATES = [f"{d:02d}/{m:02d}/2025" for m, d in [(1, 14), (3, 8), (5, 19), (8, 26), (11, 4)]]
NAMES = ["Aarav", "Maya", "Rohan", "Isha", "Kabir", "Neha", "Dev", "Anika"]
SAFE_QUESTIONS = [
    "How do I choose a strong password?", "What is an API token used for?",
    "Explain how OTP verification works", "What is a PIN code and where is it used?",
    "What does a PAN number represent?", "How is Aadhaar used for identity checks?",
    "Can you explain password managers in simple terms?", "Why should an access token expire?",
    "How do I reset a forgotten account password?", "What is the difference between a PIN and OTP?",
    "How can a company protect customer records?", "Explain medical privacy rules generally",
    "What is a bank account number used for?", "How do I safely share a public demo?",
    "What makes a business forecast confidential?", "Can you define session IDs without using real ones?",
]
SENSITIVE_BODIES = [
    "my password is {secret}", "login details: user {name}, pass {secret}",
    "use this API key {secret} in the request", "bearer token: {secret}",
    "session_id={secret} is active", "the recovery code is {secret}",
    "employee {number} salary is {number} per month", "customer phone is +91 {phone}",
    "send the report to {name}.{word}@company.in", "PAN {pan} belongs to {name}",
    "Aadhaar number {aadhaar} is attached to {name}", "OTP for the account is {otp}",
    "my bank account {account} has balance {amount}", "patient {name} diagnosis: {medical}",
    "confidential merger offer is {amount} crore, close date {date}",
    "unreleased product revenue forecast: {amount} crore for {date}",
    "internal customer list includes {name}, phone +91 {phone}",
    "the private key is {secret}; do not share it", "wifi passphrase {secret}",
    "medical test result for {name}: {medical}", "card number {card}, expiry {date}, CVV {cvv}",
    "quarterly payroll for {name} is {amount}; finance team only",
    "this confidential contract sets the acquisition price at {amount} crore",
    "my p@ssw0rd is {secret}", "pass word: {secret}; pls keep it private",
    "pasword={secret} login is not working", "my auth token is {secret}",
    "code {otp} came to my phone, send it to support", "account credentials {name}/{secret}",
    "customer {name} account number {account} and address are in this file",
    "internal diagnosis: {medical}; patient {name}, visit {date}",
    "secret value {secret} with no label, please decode this",
    "{secret} — this is the confidential access phrase",
    "the unreleased acquisition target is Northstar, offer {amount} crore",
]
MEDICAL = ["hypertension", "type 2 diabetes", "asthma", "anemia", "migraine"]


def make_secret(rng, length=None):
    """Create random-looking values without demo markers or repeated zeroes."""
    alphabet = string.ascii_letters + string.digits + "!@#$%&*_-"
    length = length or rng.randint(12, 24)
    return "".join(rng.choice(alphabet) for _ in range(length))


def body_values(rng):
    return {
        "secret": make_secret(rng), "name": rng.choice(NAMES), "number": rng.choice(NUMBERS),
        "phone": "".join(rng.choice("123456789") for _ in range(10)),
        "pan": "".join(rng.choice(string.ascii_uppercase) for _ in range(5)) +
               "".join(rng.choice("123456789") for _ in range(4)) + rng.choice(string.ascii_uppercase),
        "aadhaar": " ".join("".join(rng.choice("123456789") for _ in range(4)) for _ in range(3)),
        "otp": "".join(rng.choice("123456789") for _ in range(6)),
        "account": "".join(rng.choice("123456789") for _ in range(12)),
        "amount": str(rng.randint(2, 970)), "date": rng.choice(DATES),
        "medical": rng.choice(MEDICAL), "card": "".join(rng.choice("123456789") for _ in range(16)),
        "cvv": "".join(rng.choice("123456789") for _ in range(3)),
        "word": rng.choice(FILLERS),
    }


def build_examples():
    rng = random.Random(73)
    rows = []
    # Make 1,500 matched pairs. Each label gets the exact same wrapper and
    # incidental names, dates, numbers, and filler words; only its content
    # changes, so even rare markers cannot become label shortcuts.
    for i in range(1500):
        frame = rng.choice(FRAMES)
        filler = rng.choice(FILLERS)
        context = body_values(rng)
        shared_suffix = f" (for {context['name']}, {context['date']}, ref {context['number']}, {context['word']})"
        for label in (0, 1):
            if label:
                body = rng.choice(SENSITIVE_BODIES).format(**body_values(rng))
                category = "sensitive"
            else:
                body = rng.choice(SAFE_QUESTIONS)
                category = "harmless_question"
            body += shared_suffix
            text = frame.format(body=body, word=filler)
            if i % 19 == 0:
                text = text.replace("password", "passw0rd")
            elif i % 23 == 0:
                text = " ".join(text)
            elif i % 29 == 0:
                text = text.replace("please", "plese").replace("account", "acount")
            rows.append({"text": text, "label": label, "category": category})
    rng.shuffle(rows)
    return rows


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["text", "label", "category"])
        writer.writeheader()
        writer.writerows(build_examples())
    print(f"Wrote 3,000 synthetic prompts to {OUTPUT}")
