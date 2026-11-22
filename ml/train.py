"""Train the prompt classifier and write readable evaluation artifacts."""
import struct
import zlib
from pathlib import Path

import joblib
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import accuracy_score, confusion_matrix, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline
from sklearn.linear_model import LogisticRegression

from regex_baseline import predict as regex_predict

ROOT = Path(__file__).resolve().parents[1]


def png_chart(metrics, path):
    """Draw a small bar chart as PNG using only Python's standard library."""
    width, height = 720, 420
    pixels = bytearray([255] * width * height * 3)
    def rect(x1, y1, x2, y2, color):
        for y in range(max(0, y1), min(height, y2)):
            for x in range(max(0, x1), min(width, x2)):
                offset = (y * width + x) * 3
                pixels[offset:offset + 3] = bytes(color)
    colors = [(80, 120, 190), (70, 165, 115), (225, 145, 65)]
    metric_names = ["Precision", "Recall", "F1", "Accuracy"]
    for group, approach in enumerate(("Regex only", "ML only", "Hybrid")):
        base_x = 100 + group * 205
        for index, name in enumerate(metric_names):
            value = metrics[approach][name]
            x = base_x + index * 31
            rect(x, 345 - int(value * 270), x + 20, 345, colors[group])
    rect(65, 345, 670, 347, (45, 45, 45))
    def chunk(kind, data):
        raw = kind + data
        return struct.pack(">I", len(data)) + raw + struct.pack(">I", zlib.crc32(raw) & 0xffffffff)
    raw_pixels = b"".join(b"\0" + bytes(pixels[y * width * 3:(y + 1) * width * 3]) for y in range(height))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw_pixels)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def score(y_true, predicted):
    precision, recall, f1, _ = precision_recall_fscore_support(y_true, predicted, average="binary", zero_division=0)
    matrix = confusion_matrix(y_true, predicted, labels=[0, 1])
    return {"Precision": precision, "Recall": recall, "F1": f1, "Accuracy": accuracy_score(y_true, predicted), "matrix": matrix}


def evaluate_approaches(model, texts, labels):
    """Score all three approaches against one labeled set."""
    ml_predictions = (model.predict_proba(texts)[:, 1] >= 0.5).astype(int)
    regex_predictions = [regex_predict(text) for text in texts]
    hybrid_predictions = [int(rule or ml) for rule, ml in zip(regex_predictions, ml_predictions)]
    return {
        "Regex only": score(labels, regex_predictions),
        "ML only": score(labels, ml_predictions),
        "Hybrid": score(labels, hybrid_predictions),
    }


def append_results_table(lines, results):
    lines.extend(["| Approach | Precision | Recall | F1 | Accuracy | Confusion matrix |", "|---|---:|---:|---:|---:|---|"])
    for name, values in results.items():
        matrix = values["matrix"]
        lines.append(f"| {name} | {values['Precision']:.3f} | {values['Recall']:.3f} | {values['F1']:.3f} | {values['Accuracy']:.3f} | `[[{matrix[0,0]}, {matrix[0,1]}], [{matrix[1,0]}, {matrix[1,1]}]]` |")


def main():
    frame = pd.read_csv(ROOT / "data" / "prompts.csv")
    train_x, test_x, train_y, test_y = train_test_split(frame.text, frame.label, test_size=0.2, random_state=42, stratify=frame.label)
    features = FeatureUnion([
        ("characters", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
        ("words", TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True)),
    ])
    model = Pipeline([("features", features), ("classifier", LogisticRegression(class_weight="balanced", max_iter=1000, random_state=42))])
    model.fit(train_x, train_y)
    results = evaluate_approaches(model, test_x, test_y)
    manual_frame = pd.read_csv(ROOT / "data" / "manual_test.csv")
    if not {"text", "label"}.issubset(manual_frame.columns):
        raise ValueError("data/manual_test.csv must have text,label columns")
    manual_frame = manual_frame.dropna(subset=["text", "label"])
    if not manual_frame.empty and not manual_frame["label"].isin([0, 1]).all():
        raise ValueError("Manual labels must be 0 (normal) or 1 (sensitive)")
    manual_results = evaluate_approaches(model, manual_frame.text, manual_frame.label.astype(int)) if not manual_frame.empty else None
    joblib.dump(model, ROOT / "ml" / "model.joblib")
    png_chart(results, ROOT / "ml" / "results.png")

    lines = ["# ML prompt classifier results", "", f"Dataset: {len(frame)} synthetic prompts; {len(train_x)} train and {len(test_x)} test examples (stratified 80/20 split).", "", "Positive class (1) means sensitive. Confusion matrices use rows=actual [normal, sensitive] and columns=predicted [normal, sensitive].", "", "## Generated test split", ""]
    append_results_table(lines, results)
    lines += ["", "## Manual test set", "", f"Labeled hand-written prompts: {len(manual_frame)}.", ""]
    if manual_results is None:
        lines.append("No manual examples yet. Add rows to `data/manual_test.csv` with labels 0 (normal) or 1 (sensitive), then rerun training.")
    else:
        append_results_table(lines, manual_results)
    lines += ["", "![Bar chart comparing precision, recall, F1, and accuracy for the generated test split](../ml/results.png)", "", "## Top 20 sensitive-driving features", "", "Positive logistic-regression weights push a prediction toward sensitive. Feature names are prefixed with `characters__` or `words__`.", ""]
    lines += ["", "![Bar chart comparing precision, recall, F1, and accuracy for the three approaches](../ml/results.png)", "", "## Top 20 sensitive-driving features", "", "Positive logistic-regression weights push a prediction toward sensitive. Feature names are prefixed with `characters__` or `words__`.", ""]
    fitted = model.named_steps["features"]
    names = fitted.get_feature_names_out()
    weights = model.named_steps["classifier"].coef_[0]
    top = sorted(zip(weights, names), reverse=True)[:20]
    lines.extend(f"- `{name}` — {weight:.4f}" for weight, name in top)
    lines += ["", "These results measure this synthetic teaching dataset and are not a guarantee of real-world detection performance.", ""]
    (ROOT / "tests" / "ml_results.md").write_text("\n".join(lines), encoding="utf-8")
    print("Saved model, results report, and chart.")


if __name__ == "__main__":
    main()
