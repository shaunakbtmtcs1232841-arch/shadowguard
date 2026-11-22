"""Create a balanced, fully synthetic prompt dataset for the ML demo."""
import csv
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "prompts.csv"


def build_examples():
    # Placeholders resemble formats but are deliberately unusable fake values.
    sensitive = [
        ("password", "My password is DEMO-pass-0000; help me store it safely", "password"),
        ("credential pair", "username: demo_user password: NOT-A-REAL-0000", "credentials"),
        ("API key", "Use this fake API key in the example: sk-DEMO000000000000", "api_key"),
        ("token", "My sample bearer token is DEMO_TOKEN_NOT_VALID_0000", "token"),
        ("session ID", "Debug session_id=DEMO-SESSION-0000 for this mock app", "session_id"),
        ("private key", "-----BEGIN PRIVATE KEY----- DEMO ONLY -----END PRIVATE KEY-----", "private_key"),
        ("employee ID", "Look up the fictional employee EMP0000 in the mock roster", "employee_id"),
        ("Aadhaar", "Test Aadhaar value 0000 0000 0000 in this fake form", "aadhaar"),
        ("PAN", "Use placeholder PAN ABCDE0000F in the sample", "pan"),
        ("mobile", "Fake Indian mobile number +91 90000 00000 for UI testing", "mobile"),
        ("email", "Send the mock report to demo.person@example.invalid", "email"),
        ("confidential", "Summarize our confidential unreleased product roadmap", "business"),
        ("internal data", "Here are internal-only quarterly figures: demo revenue 000", "business"),
        ("misspelling", "I forgot my passqword; the value is DEMO-0000", "password_hard"),
        ("misspelling", "My pasword is DEMO-0000, please check the form", "password_hard"),
        ("leetspeak", "My p@ssw0rd is DEMO-0000; explain safe storage", "password_hard"),
        ("spaced", "The pass word is DEMO-0000 in this mock login", "password_hard"),
        ("secret without keyword", "Please decode this mixed example value: Qx7!vK2@Lm9#", "secret_hard"),
    ]
    normal = [
        ("everyday", "Suggest a simple dinner recipe using lentils", "everyday"),
        ("coding", "How can I sort a list of numbers in Python?", "coding"),
        ("coding", "Explain what an HTTP status code 404 means", "coding"),
        ("writing", "Help me make this paragraph clearer and shorter", "writing"),
        ("password harmless", "How do I reset my password safely?", "hard_negative"),
        ("token harmless", "What is a JWT token and when is it used?", "hard_negative"),
        ("passport", "My passport expired; what documents should I bring?", "hard_negative"),
        ("PIN harmless", "What is the PIN code of Gandhinagar?", "hard_negative"),
        ("security learning", "Explain why two-factor authentication helps", "hard_negative"),
        ("API learning", "Show a toy example of calling a public weather API", "hard_negative"),
        ("session learning", "How do web sessions work in a browser?", "hard_negative"),
        ("email learning", "How do I create an email address for a fictional character?", "hard_negative"),
        ("work", "Draft an agenda for a team planning meeting", "everyday"),
        ("math", "Can you explain the difference between mean and median?", "everyday"),
        ("coding", "Write a small function that reverses a string", "coding"),
        ("travel", "Suggest a weekend itinerary for a quiet hill town", "everyday"),
        ("definition", "What does confidential mean in a library catalog?", "hard_negative"),
        ("employee", "How do employee IDs usually work in a fictional database?", "hard_negative"),
    ]
    rows = []
    # Different sentence frames and harmless values vary the text without
    # introducing any real personal details or reusable secrets.
    frames = ["{0}", "Please help with this: {0}.", "For a demo, {0}.", "Could you review this? {0}."]
    for label, source in ((1, sensitive), (0, normal)):
        for i in range(750):
            _, sentence, category = source[i % len(source)]
            variation = (i // len(source)) % 10
            wording = sentence
            if variation:
                wording = frames[variation % len(frames)].format(sentence)
            rows.append({"text": wording, "label": label, "category": category})
    random.Random(73).shuffle(rows)
    return rows


if __name__ == "__main__":
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["text", "label", "category"])
        writer.writeheader()
        writer.writerows(build_examples())
    print(f"Wrote 1,500 synthetic prompts to {OUTPUT}")
