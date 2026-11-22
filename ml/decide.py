"""Three-way text decision using strong rules and validation-tuned ML scores."""
import json
import re
from functools import lru_cache
from pathlib import Path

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
]
KEYWORD_PATTERN = re.compile(
    r"\b(?:pass(?:word|wd|code)?|pwd|pin|secret|credential(?:s)?|token|"
    r"api\s+key|private\s+key|session\s+(?:key|id)|otp)\b", re.I)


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
    """Return ALLOW, WARN, or BLOCK using learned validation thresholds."""
    source = str(text or "")
    if any(pattern.search(source) for pattern in STRONG_PATTERNS):
        return "BLOCK"
    score = _score(source)
    _, thresholds = _load_artifacts()
    if KEYWORD_PATTERN.search(source):
        return "BLOCK" if score >= thresholds["t_kw"] else "ALLOW"
    if score >= thresholds["t_high"]:
        return "BLOCK"
    if score >= thresholds["t_low"]:
        return "WARN"
    return "ALLOW"
