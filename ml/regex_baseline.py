"""Python equivalent of extension/rules.js for baseline prompt scoring."""
import re

KEYWORDS = ["password", "passwd", "pwd", "passcode", "pin", "secret", "credentials", "session key", "session id", "api key", "private key", "token"]
PATTERNS = [
    re.compile(r"\b(?:username|user|login)\s*[:=]\s*[^\s,;]+[\s,;]+(?:password|passwd|pwd)\s*[:=]\s*[^\s,;]+", re.I),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/\-]{12,}={0,2}", re.I),
    re.compile(r"\bsession_id\s*[=:]\s*[A-Za-z0-9._-]{4,}", re.I),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16})\b"),
    re.compile(r"\b(?=[A-Za-z0-9+/=_-]{32,}\b)(?=[A-Za-z0-9+/=_-]*[A-Z])(?=[A-Za-z0-9+/=_-]*[a-z])(?=[A-Za-z0-9+/=_-]*\d)[A-Za-z0-9+/=_-]{32,}\b"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(r"\bEMP\d{4,6}\b", re.I), re.compile(r"\b(?:\d{12}|\d{4}[- ]\d{4}[- ]\d{4})\b"),
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I),
    re.compile(r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)"),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    re.compile(r"\b(?:otp|one[ -]+time[ -]+password)\b[\s\S]{0,30}\b\d{4,8}\b|\b\d{4,8}\b[\s\S]{0,30}\b(?:otp|one[ -]+time[ -]+password)\b", re.I),
    re.compile(r"\b(?:password|passwd|pass|pwd)\b\s*(?:[:=]\s*|\s+)(?=[^\s,;!?]{6,}(?:[\s,;!?]|$))(?=[^\s,;!?]*[\d\W])[^\s,;!?]{6,}", re.I),
    re.compile(r"\bsecret\s+key\b[\s\S]{0,50}?\bis\s+[^\s,;!?]{6,}", re.I),
]


def normalize_word(value):
    return (value.lower().translate(str.maketrans({"@": "a", "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "$": "s"})))


def edit_distance_at_most_one(left, right):
    if abs(len(left) - len(right)) > 1:
        return False
    i = j = edits = 0
    while i < len(left) and j < len(right):
        if left[i] == right[j]:
            i += 1; j += 1
        else:
            edits += 1
            if edits > 1:
                return False
            if len(left) > len(right): i += 1
            elif len(right) > len(left): j += 1
            else: i += 1; j += 1
    return edits + int(i < len(left) or j < len(right)) <= 1


def predict(text):
    """Return 1 when the JS rules find sensitive content, otherwise 0."""
    source = str(text or "")
    words = list(re.finditer(r"[A-Za-z0-9@$]+", source))
    normalized_keywords = [normalize_word(word) for word in KEYWORDS]
    keyword_hit = False
    for start in range(len(words)):
        candidate = ""
        for end in range(start, min(len(words), start + 16)):
            if end > start and not re.fullmatch(r"[ ._-]*", source[words[end-1].end():words[end].start()]):
                break
            candidate += words[end].group()
            normalized = normalize_word(candidate)
            for keyword in normalized_keywords:
                if normalized == keyword or (len(keyword) >= 6 and edit_distance_at_most_one(normalized, keyword)):
                    keyword_hit = True
    for match in re.finditer(r"[^\s,;]+", source):
        value = re.sub(r"^[([{]+|[)\]}.,!?]+$", "", match.group())
        if len(value) >= 8 and re.search(r"[A-Z]", value) and re.search(r"[a-z]", value) and re.search(r"\d", value) and re.search(r"[^A-Za-z0-9]", value):
            return 1
    if any(pattern.search(source) for pattern in PATTERNS):
        return 1
    if keyword_hit and not source.rstrip().endswith("?"):
        return 1
    return 0
