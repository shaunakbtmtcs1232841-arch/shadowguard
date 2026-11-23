"""Train on generated prompts and tune/report decisions on dev_test.csv."""
import json
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix,
                             precision_recall_fscore_support)
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import FeatureUnion, Pipeline

from decide import CONTEXT_PATTERN, KEYWORD_PATTERN, STRONG_PATTERNS, regex_value_hit
from regex_baseline import predict as regex_predict

ROOT = Path(__file__).resolve().parents[1]


def make_model():
    features = FeatureUnion([
        ("characters", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
        ("words", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
    ])
    return Pipeline([("features", features), ("classifier", LogisticRegression(
        class_weight="balanced", max_iter=1000, random_state=42))])


def metric_row(actual, predicted):
    p, r, f, _ = precision_recall_fscore_support(actual, predicted, average="binary", zero_division=0)
    matrix = confusion_matrix(actual, predicted, labels=[0, 1])
    return {"Precision": p, "Recall": r, "F1": f,
            "Accuracy": accuracy_score(actual, predicted), "matrix": matrix}


def apply_decide(texts, scores, thresholds):
    result = []
    for text, score in zip(texts, scores):
        if regex_value_hit(text) or any(pattern.search(text) for pattern in STRONG_PATTERNS):
            result.append("BLOCK")
        elif KEYWORD_PATTERN.search(text):
            result.append("ALLOW" if score < thresholds["t_low"] else "WARN")
        elif CONTEXT_PATTERN.search(text):
            result.append("WARN")
        elif score >= thresholds["t_high"]:
            result.append("BLOCK")
        elif score >= thresholds["t_low"]:
            result.append("WARN")
        else:
            result.append("ALLOW")
    return result


def tune_thresholds(texts, labels, scores):
    """Choose thresholds on dev data, minimizing sensitive ALLOW with a 5% normal BLOCK cap."""
    candidates = [i / 100 for i in range(5, 96, 5)]
    labels = [int(value) for value in labels]
    normal_total = max(1, labels.count(0))
    block_cap = int(normal_total * 0.05)
    best = None
    for t_low in candidates:
        for t_high in candidates:
            if t_low >= t_high:
                continue
            thresholds = {"t_kw": t_low, "t_low": t_low, "t_high": t_high}
            actions = apply_decide(texts, scores, thresholds)
            sensitive_allowed = sum(y == 1 and a == "ALLOW" for y, a in zip(labels, actions))
            normal_blocked = sum(y == 0 and a == "BLOCK" for y, a in zip(labels, actions))
            warnings = sum(a == "WARN" for a in actions)
            # t_kw is kept equal to t_low for older consumers; decide() no longer uses it.
            key = (max(0, normal_blocked - block_cap), sensitive_allowed,
                   normal_blocked, warnings, -(t_high - t_low))
            if best is None or key < best[0]:
                best = (key, thresholds)
    return best[1], block_cap


def append_metrics(lines, results):
    lines += ["| Method | Precision | Recall | F1 | Accuracy | Confusion matrix (TN,FP;FN,TP) |",
              "|---|---:|---:|---:|---:|---|"]
    for name, values in results.items():
        matrix = values["matrix"]
        lines.append(f"| {name} | {values['Precision']:.3f} | {values['Recall']:.3f} | {values['F1']:.3f} | {values['Accuracy']:.3f} | `[[{matrix[0,0]}, {matrix[0,1]}], [{matrix[1,0]}, {matrix[1,1]}]]` |")


def outcome_table(lines, labels, actions):
    lines += ["", "| Actual label | ALLOW | WARN | BLOCK |", "|---|---:|---:|---:|"]
    for label, name in ((0, "Normal (0)"), (1, "Sensitive (1)")):
        counts = [sum(y == label and a == action for y, a in zip(labels, actions))
                  for action in ("ALLOW", "WARN", "BLOCK")]
        lines.append(f"| {name} | {counts[0]} | {counts[1]} | {counts[2]} |")


def main():
    frame = pd.read_csv(ROOT / "data" / "prompts.csv").dropna(subset=["text", "label"])
    dev_path = ROOT / "data" / "dev_test.csv"
    dev = pd.read_csv(dev_path)
    if not {"text", "label"}.issubset(dev.columns):
        raise ValueError("data/dev_test.csv must have text,label columns")
    dev = dev.dropna(subset=["text", "label"])
    if not dev["label"].isin([0, 1]).all():
        raise ValueError("Development labels must be 0 (normal) or 1 (sensitive)")

    x_train, y_train = frame.text.astype(str), frame.label.astype(int)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(make_model(), x_train, y_train, cv=cv, scoring="f1")
    model = make_model().fit(x_train, y_train)

    texts = dev.text.astype(str).tolist()
    labels = dev.label.astype(int).tolist()
    scores = model.predict_proba(texts)[:, 1] if texts else []
    thresholds, block_cap = tune_thresholds(texts, labels, scores) if texts else (
        {"t_kw": 0.5, "t_low": 0.35, "t_high": 0.75}, 0)
    thresholds["t_ml"] = thresholds["t_high"]
    regex = [regex_predict(text) for text in texts]
    ml = [int(score >= thresholds["t_ml"]) for score in scores]
    hybrid = [int(r or m) for r, m in zip(regex, ml)]
    decisions = apply_decide(texts, scores, thresholds)
    result_rows = {
        "Regex only": metric_row(labels, regex),
        "ML only": metric_row(labels, ml),
        "OR-hybrid": metric_row(labels, hybrid),
        "decide() (BLOCK=positive)": metric_row(labels, [int(a == "BLOCK") for a in decisions]),
    } if texts else {}

    joblib.dump(model, ROOT / "ml" / "model.joblib")
    (ROOT / "ml" / "thresholds.json").write_text(json.dumps(thresholds, indent=2), encoding="utf-8")

    lines = ["# ML prompt classifier results", "",
             f"Training prompts: {len(frame)}; five-fold training CV F1: {cv_scores.mean():.3f} +/- {cv_scores.std():.3f}.",
             "Thresholds and reported evaluation use data/dev_test.csv as the development set.", "",
             "## Development set evaluation", "", f"Labeled prompts: {len(dev)}.", ""]
    append_metrics(lines, result_rows)
    if texts:
        outcome_table(lines, labels, decisions)
        normal_blocked = sum(y == 0 and a == "BLOCK" for y, a in zip(labels, decisions))
        sensitive_allowed = sum(y == 1 and a == "ALLOW" for y, a in zip(labels, decisions))
        warnings = sum(a == "WARN" for a in decisions)
        lines += ["", "## Development threshold tuning", "",
                  f"- t_kw: {thresholds['t_kw']:.2f}; t_low: {thresholds['t_low']:.2f}; t_high: {thresholds['t_high']:.2f} (t_low < t_high).",
                  f"- Sensitive prompts ALLOWED: {sensitive_allowed}.",
                  f"- Normal prompts BLOCKED: {normal_blocked}/{labels.count(0)} (limit: {block_cap}/{labels.count(0)}).",
                  f"- Prompts in WARN: {warnings}."]

        decide_block_recall = result_rows["decide() (BLOCK=positive)"]["Recall"]
        normal_blocked_count = sum(y == 0 and a == "BLOCK" for y, a in zip(labels, decisions))
        lines += ["", "## Round history", "",
                  "| Round | What changed | ML-only recall | decide() BLOCK recall | Normal BLOCKED |",
                  "|---:|---|---:|---:|---:|"]
        lines += [
            "| 1 | Earlier baseline | Not recorded | Not recorded | Not recorded |",
            "| 2 | Added shared Dolly wording and three-way decisions | Not recorded | Not recorded | Not recorded |",
            "| 3 | Added Dolly insertion examples and dev-set evaluation | Not recorded | Not recorded | Not recorded |",
            f"| 4 | Immediate BLOCK for exposed values; bare keywords use ALLOW/WARN; harmless examples share insertion frames | {result_rows['ML only']['Recall']:.3f} | {decide_block_recall:.3f} | {normal_blocked_count}/{labels.count(0)} |",
        ]

    lines += ["", "## Random generated examples", ""]
    for label, title in ((0, "Normal (label 0)"), (1, "Sensitive (label 1)")):
        samples = frame[frame.label.astype(int) == label].sample(n=min(10, sum(frame.label.astype(int) == label)),
                                                                 random_state=91)
        lines += [f"### {title}", ""]
        lines.extend(f"- {row.text}" for row in samples.itertuples())
        lines.append("")
    (ROOT / "tests" / "ml_results.md").write_text("\n".join(lines), encoding="utf-8")

    # The reserved final set is only reported when it contains labeled records.
    final = pd.read_csv(ROOT / "data" / "final_test.csv")
    if {"text", "label"}.issubset(final.columns):
        final = final.dropna(subset=["text", "label"])
    if not final.empty and {"text", "label"}.issubset(final.columns):
        final_texts = final.text.astype(str).tolist()
        final_labels = final.label.astype(int).tolist()
        final_scores = model.predict_proba(final_texts)[:, 1]
        final_regex = [regex_predict(text) for text in final_texts]
        final_ml = [int(score >= thresholds["t_ml"]) for score in final_scores]
        final_hybrid = [int(r or m) for r, m in zip(final_regex, final_ml)]
        final_decisions = apply_decide(final_texts, final_scores, thresholds)
        final_results = {"Regex only": metric_row(final_labels, final_regex),
                         "ML only": metric_row(final_labels, final_ml),
                         "OR-hybrid": metric_row(final_labels, final_hybrid),
                         "decide() (BLOCK=positive)": metric_row(final_labels, [int(a == "BLOCK") for a in final_decisions])}
        final_lines = ["", "## Reserved final test set", "", f"Labeled prompts: {len(final)}.", ""]
        append_metrics(final_lines, final_results)
        outcome_table(final_lines, final_labels, final_decisions)
        with (ROOT / "tests" / "ml_results.md").open("a", encoding="utf-8") as handle:
            handle.write("\n" + "\n".join(final_lines) + "\n")

    # Feature weights and dev-set errors are kept in a separate review report.
    feature_names = model.named_steps["features"].get_feature_names_out()
    coefficients = model.named_steps["classifier"].coef_[0]
    ranked = sorted(zip(coefficients, feature_names), key=lambda item: abs(item[0]), reverse=True)[:20]
    errors = ["# Development set errors", "", "## Top 20 model features", "",
              "| Feature | Weight | Direction |", "|---|---:|---|"]
    errors.extend(f"| `{name}` | {weight:.4f} | {'sensitive' if weight > 0 else 'normal'} |" for weight, name in ranked)
    errors += ["", "## Misclassifications by method", ""]
    for method, predictions in (("Regex only", regex), ("ML only", ml), ("OR-hybrid", hybrid),
                                ("decide()", [int(a == "BLOCK") for a in decisions])):
        errors += [f"### {method}", ""]
        wrong = [(i, y, p) for i, (y, p) in enumerate(zip(labels, predictions)) if y != p]
        if not wrong:
            errors.append("No misclassifications.")
        else:
            errors.extend(f"- Row {i + 2}: actual {y}, predicted {p}: {texts[i]}" for i, y, p in wrong)
        errors.append("")
    errors += ["## Regex value hits that decide() does not BLOCK", ""]
    value_misses = [i for i, text in enumerate(texts)
                    if regex_value_hit(text) and decisions[i] != "BLOCK"]
    if value_misses:
        errors.extend(f"- Row {i + 2}: {texts[i]}" for i in value_misses)
    else:
        errors.append("No rows: every regex baseline hit with an actual value is BLOCKed by decide().")
    (ROOT / "tests" / "ml_errors.md").write_text("\n".join(errors), encoding="utf-8")


if __name__ == "__main__":
    main()
