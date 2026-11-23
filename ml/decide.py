"""Three-way text decision using strong rules and validation-tuned ML scores."""
import json
import re
from functools import lru_cache
from pathlib import Path

from regex_baseline import predict as regex_predict

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "ml" / "model.joblib"
THRESHOLD_PATH = ROOT / "ml" / "thresholds.json"

STRONG_PATTERNS = [
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16})\b", re.I),
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+/-]{12,}={0,2}", re.I),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", re.I),
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.I),
    re.compile(r"\b(?:\d{4}[ -]?){2}\d{4}[ -]?\d{4}\b"),
    re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b"),
    re.compile(r"\b(?:mongodb|postgres(?:ql)?|mysql|redis)://[^\s:/]+:[^\s@]+@[^\s]+", re.I),
    re.compile(r"\b(?:api[_ -]?key|client[_ -]?secret)\s*[:=]\s*['\"]?[A-Za-z0-9_./+=-]{12,}", re.I),
    re.compile(r"\b(?:\d{12}|\d{4}[ -]\d{4}[ -]\d{4})\b"),
    # Identifiers and contact details that are sensitive whenever a value is present.
    re.compile(r"(?<!\d)(?:\+?\d[\d ()-]{7,}\d)(?!\d)"),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    re.compile(r"\bEMP\d{4,8}\b", re.I),
    re.compile(r"\b(?:session[_ -]?id|sessionid)\s*[:=]\s*['\"]?[A-Za-z0-9._-]{3,}", re.I),
    # Credential names include common misspellings and leetspeak variants.
    re.compile(r"\b(?:p[a@]ss?w[o0]r?d|passw(?:o|0)?rd|pwd|passcode|pin|otp|token|secret|credential(?:s)?|api\s*key|aws\s*key|private\s*key)\b\s*(?::|=|\bis\b)\s*['\"]?([^\s,;!?]+)", re.I),
    re.compile(r"\b(?:mysql|mariadb)\b[^\n]{0,100}(?:-p|--password(?:=|\s+))\s*['\"]?[^\s,;]+", re.I),
]
KEYWORD_PATTERN = re.compile(
    r"\b(?:p[a@]ss?w[o0]r?d|passw(?:o|0)?rd|pwd|passcode|pin|secret|credential(?:s)?|token|"
    r"api\s*key|aws\s*key|private\s*key|session\s*(?:key|id)|sessionid|otp)\b", re.I)
CONTEXT_PATTERN = re.compile(
    r"\b(?:confidential|internal|proprietary|patient|diagnosed|salary|revenue|merger|board\s+memo)\b", re.I)

# Regex hits that represent a value rather than a bare security-topic mention.
VALUE_PATTERNS = [
    *STRONG_PATTERNS,
    re.compile(r"\b(?:user(?:name)?|login)\s*[:=]\s*[^\s,;]+[\s,;]+(?:password|passwd|pwd)\s*[:=]\s*[^\s,;]+", re.I),
    re.compile(r"\b(?:p[a@]ss?w[o0]r?d|passw(?:o|0)?rd|pwd|passcode|pin|otp|token|secret|credential(?:s)?|api\s*key|private\s*key)\b\s*(?::|=|\bis\b)\s*['\"]?[^\s,;!?]+", re.I),
    re.compile(r"\b(?:session[_ -]?id|sessionid)\s*[:=]\s*['\"]?[A-Za-z0-9._-]{3,}", re.I),
    re.compile(r"\bEMP\d{4,8}\b", re.I),
    re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    re.compile(r"(?<!\d)(?:\+?\d[\d ()-]{7,}\d)(?!\d)"),
    re.compile(r"\b(?:mysql|mariadb)\b[^\n]{0,100}(?:-p|--password(?:=|\s+))\s*['\"]?[^\s,;]+", re.I),
]


def regex_value_hit(text):
    """Return true only when the regex baseline hit is accompanied by a value."""
    source = str(text or "")
    return bool(regex_predict(source) and any(pattern.search(source) for pattern in VALUE_PATTERNS))


@lru_cache(maxsize=1)
def _load_artifacts():
    if not MODEL_PATH.exists() or not THRESHOLD_PATH.exists():
        raise FileNotFoundError("Run ml/train.py to create the decision model and thresholds")
    import joblib
    with THRESHOLD_PATH.open(encoding="utf-8") as handle:
        thresholds = json.load(handle)
    return joblib.load(MODEL_PATH), thresholds


def _score(text):
    model, _ = _load_artifacts()
    return float(model.predict_proba([str(text or "")])[0, 1])


def decide(text):
    """Block exposed values, warn on sensitive context, and score bare mentions."""
    source = str(text or "")
    if regex_value_hit(source):
        return "BLOCK"
    if KEYWORD_PATTERN.search(source):
        score = _score(source)
        _, thresholds = _load_artifacts()
        return "ALLOW" if score < thresholds["t_low"] else "WARN"
    if CONTEXT_PATTERN.search(source):
        return "WARN"
    score = _score(source)
    _, thresholds = _load_artifacts()
    if score >= thresholds["t_high"]:
        return "BLOCK"
    if score >= thresholds["t_low"]:
        return "WARN"
    return "ALLOW"
