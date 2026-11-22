"""Train the classifier, tune decision thresholds, and evaluate final_test.csv."""
import json
import re
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (accuracy_score, confusion_matrix,
                             precision_recall_fscore_support)
from sklearn.model_selection import (StratifiedKFold, cross_val_score,
                                     train_test_split)
from sklearn.pipeline import FeatureUnion, Pipeline

from decide import KEYWORD_PATTERN, STRONG_PATTERNS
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
    p, r, f, _ = precision_recall_fscore_support(
        actual, predicted, average="binary", zero_division=0)
    matrix = confusion_matrix(actual, predicted, labels=[0, 1])
    return {"Precision": p, "Recall": r, "F1": f,
            "Accuracy": accuracy_score(actual, predicted), "matrix": matrix}


def tune_thresholds(texts, labels, probabilities):
    """Tune all decision boundaries on the generated validation split only."""
    strong = [any(pattern.search(str(text)) for pattern in STRONG_PATTERNS) for text in texts]
    keyword = [bool(KEYWORD_PATTERN.search(str(text))) and not is_strong
               for text, is_strong in zip(texts, strong)]
    y = labels.to_numpy()
    candidates = [i / 100 for i in range(5, 96, 5)]
    kw_indices = [i for i, hit in enumerate(keyword) if hit]
    if kw_indices:
        t_kw = max(candidates, key=lambda t: precision_recall_fscore_support(
            y[kw_indices], (probabilities[kw_indices] >= t).astype(int),
            average="binary", zero_division=0)[2])
    else:
        t_kw = 0.5
    t_ml = max(candidates, key=lambda t: precision_recall_fscore_support(
        y, (probabilities >= t).astype(int), average="binary", zero_division=0)[2])

    free_indices = [i for i in range(len(y)) if not strong[i] and not keyword[i]]
    best_utility, t_low, t_high = float("-inf"), 0.35, 0.75
    if free_indices:
        for low in candidates:
            for high in candidates:
                if high < low:
                    continue
                actions = ["BLOCK" if probabilities[i] >= high else
                           "WARN" if probabilities[i] >= low else "ALLOW"
                           for i in free_indices]
                # Symmetric teaching objective rewards correct endpoints and
                # gives WARN partial credit for either class.
                utility = sum((1.0 if ((action == "BLOCK") == bool(y[i])) and action != "WARN"
                               else 0.25 if action == "WARN" else -1.0)
                              for action, i in zip(actions, free_indices))
                if utility > best_utility:
                    best_utility, t_low, t_high = utility, low, high
    return {"t_kw": t_kw, "t_low": t_low, "t_high": t_high, "t_ml": t_ml}


def apply_decide(texts, scores, thresholds):
    outcomes = []
    for text, score in zip(texts, scores):
        source = str(text)
        if any(pattern.search(source) for pattern in STRONG_PATTERNS):
            outcomes.append("BLOCK")
        elif KEYWORD_PATTERN.search(source):
            outcomes.append("BLOCK" if score >= thresholds["t_kw"] else "ALLOW")
        elif score >= thresholds["t_high"]:
            outcomes.append("BLOCK")
        elif score >= thresholds["t_low"]:
            outcomes.append("WARN")
        else:
            outcomes.append("ALLOW")
    return outcomes


def append_table(lines, results):
    lines += ["| Method | Precision | Recall | F1 | Accuracy | Confusion matrix |",
              "|---|---:|---:|---:|---:|---|"]
    for name, values in results.items():
        matrix = values["matrix"]
        lines.append(f"| {name} | {values['Precision']:.3f} | {values['Recall']:.3f} | {values['F1']:.3f} | {values['Accuracy']:.3f} | `[[{matrix[0,0]}, {matrix[0,1]}], [{matrix[1,0]}, {matrix[1,1]}]]` |")


def append_decision_counts(lines, labels, outcomes):
    lines += ["", "### decide() outcomes by actual label", "",
              "| Actual class | ALLOW | WARN | BLOCK |", "|---|---:|---:|---:|"]
    for label, name in ((1, "Sensitive"), (0, "Normal")):
        counts = [sum(int(actual) == label and action == outcome
                      for actual, action in zip(labels, outcomes))
                  for outcome in ("ALLOW", "WARN", "BLOCK")]
        lines.append(f"| {name} | {counts[0]} | {counts[1]} | {counts[2]} |")


def main():
    frame = pd.read_csv(ROOT / "data" / "prompts.csv").dropna(subset=["text", "label"])
    x_train, x_val, y_train, y_val = train_test_split(
        frame.text, frame.label.astype(int), test_size=0.2, random_state=42,
        stratify=frame.label)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(make_model(), x_train, y_train, cv=cv, scoring="f1")
    model = make_model().fit(x_train, y_train)
    val_scores = model.predict_proba(x_val)[:, 1]
    thresholds = tune_thresholds(x_val, y_val, val_scores)

    # Manual data is used only for final evaluation. Previously reviewed
    # dev_test.csv is deliberately never read here.
    final_path = ROOT / "data" / "final_test.csv"
    final_frame = pd.read_csv(final_path).dropna(subset=["text", "label"])
    if not {"text", "label"}.issubset(final_frame.columns):
        raise ValueError("data/final_test.csv must have text,label columns")
    if not final_frame.empty and not final_frame["label"].isin([0, 1]).all():
        raise ValueError("Final labels must be 0 (normal) or 1 (sensitive)")

    final_texts = final_frame.text.astype(str).tolist()
    final_labels = final_frame.label.astype(int).to_numpy()
    final_scores = model.predict_proba(final_texts)[:, 1] if final_texts else []
    regex_predictions = [regex_predict(text) for text in final_texts]
    ml_predictions = [int(probability >= thresholds["t_ml"]) for probability in final_scores]
    hybrid_predictions = [int(rule or ml) for rule, ml in zip(regex_predictions, ml_predictions)]
    decisions = apply_decide(final_texts, final_scores, thresholds)
    results = {
        "Regex only": metric_row(final_labels, regex_predictions),
        "ML only": metric_row(final_labels, ml_predictions),
        "OR-hybrid": metric_row(final_labels, hybrid_predictions),
        "decide() BLOCK": metric_row(final_labels, [int(action == "BLOCK") for action in decisions]),
    } if final_texts else None

    joblib.dump(model, ROOT / "ml" / "model.joblib")
    with (ROOT / "ml" / "thresholds.json").open("w", encoding="utf-8") as handle:
        json.dump(thresholds, handle, indent=2)

    lines = ["# ML prompt classifier results", "",
             f"Training prompts: {len(frame)}; five-fold training CV F1: {cv_scores.mean():.3f} ± {cv_scores.std():.3f}.",
             "Thresholds were selected only on the generated validation split; `dev_test.csv` was not read.",
             "", "## Fresh final test set", ""]
    if results is None:
        lines.append("`data/final_test.csv` is empty; final metrics and outcome counts will appear after labeled examples are added.")
    else:
        lines.append(f"Labeled final prompts: {len(final_frame)}.")
        lines.append("")
        append_table(lines, results)
        append_decision_counts(lines, final_labels, decisions)
    lines += ["", "## Validation-selected thresholds", "",
              f"- `t_kw`: {thresholds['t_kw']:.2f}", f"- `t_low`: {thresholds['t_low']:.2f}",
              f"- `t_high`: {thresholds['t_high']:.2f}", f"- ML-only threshold: {thresholds['t_ml']:.2f}", "",
              "Five-fold cross-validation and threshold tuning use generated data only. The fresh final set is reserved for final evaluation.", ""]
    (ROOT / "tests" / "ml_results.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
