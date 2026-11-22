"""Train and report the prompt classifier without using manual data for tuning."""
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

from regex_baseline import predict as regex_predict

ROOT = Path(__file__).resolve().parents[1]


def make_model():
    features = FeatureUnion([
        ("characters", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
        ("words", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
    ])
    return Pipeline([("features", features), ("classifier", LogisticRegression(
        class_weight="balanced", max_iter=1000, random_state=42))])


def score(y_true, predicted):
    precision, recall, f1, _ = precision_recall_fscore_support(
        y_true, predicted, average="binary", zero_division=0)
    matrix = confusion_matrix(y_true, predicted, labels=[0, 1])
    return {"Precision": precision, "Recall": recall, "F1": f1,
            "Accuracy": accuracy_score(y_true, predicted), "matrix": matrix}


def evaluate_approaches(model, texts, labels, threshold):
    ml_scores = model.predict_proba(texts)[:, 1]
    ml_predictions = (ml_scores >= threshold).astype(int)
    regex_predictions = [regex_predict(text) for text in texts]
    hybrid_predictions = [int(rule or ml) for rule, ml in zip(regex_predictions, ml_predictions)]
    return ({"Regex only": score(labels, regex_predictions),
             "ML only": score(labels, ml_predictions),
             "Hybrid": score(labels, hybrid_predictions)}, ml_scores,
            regex_predictions, ml_predictions, hybrid_predictions)


def append_results_table(lines, results):
    lines.extend(["| Approach | Precision | Recall | F1 | Accuracy | Confusion matrix |",
                  "|---|---:|---:|---:|---:|---|"])
    for name, values in results.items():
        matrix = values["matrix"]
        lines.append(f"| {name} | {values['Precision']:.3f} | {values['Recall']:.3f} | {values['F1']:.3f} | {values['Accuracy']:.3f} | `[[{matrix[0,0]}, {matrix[0,1]}], [{matrix[1,0]}, {matrix[1,1]}]]` |")


def write_chart(results, path):
    """Write a dependency-free, labeled SVG bar chart."""
    width, height = 850, 450
    left, top, plot_h = 80, 65, 285
    colors = {"Regex only": "#5078be", "ML only": "#46a573", "Hybrid": "#e19141"}
    metrics = ["Precision", "Recall", "F1", "Accuracy"]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="425" y="30" text-anchor="middle" font-family="sans-serif" font-size="20" font-weight="bold">Manual test set results</text>']
    for tick in range(6):
        y = top + plot_h - tick * plot_h / 5
        parts += [f'<line x1="{left}" y1="{y:.1f}" x2="820" y2="{y:.1f}" stroke="#ddd"/>',
                  f'<text x="{left-12}" y="{y+4:.1f}" text-anchor="end" font-family="sans-serif" font-size="12">{tick/5:.1f}</text>']
    parts += [f'<text x="20" y="{top+plot_h/2}" transform="rotate(-90 20 {top+plot_h/2})" text-anchor="middle" font-family="sans-serif" font-size="14">Score</text>',
              f'<text x="{left+370}" y="430" text-anchor="middle" font-family="sans-serif" font-size="14">Metric</text>']
    group_w = 180
    for mi, metric in enumerate(metrics):
        center = left + 55 + mi * group_w
        parts.append(f'<text x="{center+45}" y="385" text-anchor="middle" font-family="sans-serif" font-size="13">{metric}</text>')
        for ai, approach in enumerate(("Regex only", "ML only", "Hybrid")):
            value = results[approach][metric]
            x = center + ai * 30
            bar_h = value * plot_h
            y = top + plot_h - bar_h
            parts += [f'<rect x="{x}" y="{y:.1f}" width="24" height="{bar_h:.1f}" fill="{colors[approach]}"/>',
                      f'<text x="{x+12}" y="{max(top-2,y-5):.1f}" text-anchor="middle" font-family="sans-serif" font-size="10">{value:.2f}</text>']
    for ai, approach in enumerate(("Regex only", "ML only", "Hybrid")):
        x = 280 + ai * 115
        parts += [f'<rect x="{x}" y="405" width="14" height="14" fill="{colors[approach]}"/>',
                  f'<text x="{x+19}" y="417" font-family="sans-serif" font-size="12">{approach}</text>']
    parts.append('</svg>')
    path.write_text("\n".join(parts), encoding="utf-8")


def main():
    frame = pd.read_csv(ROOT / "data" / "prompts.csv").dropna(subset=["text", "label"])
    # Reserve a generated validation split for threshold selection. Manual data
    # remains unopened until the final evaluation below.
    train_x, val_x, train_y, val_y = train_test_split(
        frame.text, frame.label.astype(int), test_size=0.2, random_state=42, stratify=frame.label)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(make_model(), train_x, train_y, cv=cv, scoring="f1")
    model = make_model().fit(train_x, train_y)
    val_scores = model.predict_proba(val_x)[:, 1]
    candidates = [i / 100 for i in range(10, 91)]
    threshold = max(candidates, key=lambda t: precision_recall_fscore_support(
        val_y, (val_scores >= t).astype(int), average="binary", zero_division=0)[2])

    manual_frame = pd.read_csv(ROOT / "data" / "manual_test.csv")
    if not {"text", "label"}.issubset(manual_frame.columns):
        raise ValueError("data/manual_test.csv must have text,label columns")
    manual_frame = manual_frame.dropna(subset=["text", "label"])
    if not manual_frame.empty and not manual_frame["label"].isin([0, 1]).all():
        raise ValueError("Manual labels must be 0 (normal) or 1 (sensitive)")
    manual_results, ml_scores, regex_preds, ml_preds, hybrid_preds = evaluate_approaches(
        model, manual_frame.text, manual_frame.label.astype(int), threshold)
    write_chart(manual_results, ROOT / "ml" / "results.svg")
    joblib.dump(model, ROOT / "ml" / "model.joblib")

    lines = ["# ML prompt classifier results", "",
             f"Dataset: {len(frame)} synthetic prompts. Five-fold cross-validation on the generated training portion: F1 {cv_scores.mean():.3f} ± {cv_scores.std():.3f}.",
             f"Decision threshold {threshold:.2f}, selected by F1 on a held-out generated validation split. The manual set was not used for training or tuning.",
             "", "Positive class (1) means sensitive. Confusion matrix rows are actual [normal, sensitive]; columns are predicted [normal, sensitive].", "",
             "## Manual test set", "", f"Labeled hand-written prompts: {len(manual_frame)}.", ""]
    append_results_table(lines, manual_results)
    lines += ["", "![Manual test set precision, recall, F1, and accuracy](../ml/results.svg)", "",
              "## Top 20 sensitive-driving features", "",
              "Positive logistic-regression weights push a prediction toward sensitive.", ""]
    fitted = model.named_steps["features"]
    names = fitted.get_feature_names_out()
    weights = model.named_steps["classifier"].coef_[0]
    lines.extend(f"- `{name}` — {weight:.4f}" for weight, name in sorted(zip(weights, names), reverse=True)[:20])
    lines += ["", "These results measure this synthetic teaching dataset and the supplied manual set; they are not a guarantee of real-world detection performance.", ""]
    (ROOT / "tests" / "ml_results.md").write_text("\n".join(lines), encoding="utf-8")

    errors = ["# Manual test misclassifications", "",
              f"ML score is the model probability of sensitive content. Selected threshold: {threshold:.2f}.", ""]
    for approach, predictions in (("Regex only", regex_preds), ("ML only", ml_preds), ("Hybrid", hybrid_preds)):
        errors += [f"## {approach}", ""]
        count = 0
        for (_, row), prediction, ml_score in zip(manual_frame.iterrows(), predictions, ml_scores):
            actual = int(row.label)
            if int(prediction) != actual:
                count += 1
                message = f"Actual {actual}, predicted {int(prediction)}, ML score {ml_score:.4f}: {row.text}"
                print(f"[{approach}] {message}")
                errors.append(f"- {message}")
        if not count:
            errors.append("No misclassified prompts.")
        errors.append("")
    (ROOT / "tests" / "ml_errors.md").write_text("\n".join(errors), encoding="utf-8")
    print("Saved model, manual-set results, chart, and misclassification report.")


if __name__ == "__main__":
    main()
