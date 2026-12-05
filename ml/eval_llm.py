"""Compare regex, Ollama, and hybrid decisions on the development prompts."""
import argparse
from pathlib import Path

import pandas as pd
from sklearn.metrics import (accuracy_score, confusion_matrix,
                             precision_recall_fscore_support)

from decide import decide, regex_value_hit
from llm_judge import classify_with_raw
from regex_baseline import predict as regex_predict

ROOT = Path(__file__).resolve().parents[1]


def metrics(labels, actions):
    binary = [int(action == "BLOCK") for action in actions]
    precision, recall, f1, _ = precision_recall_fscore_support(
        labels, binary, average="binary", zero_division=0)
    matrix = confusion_matrix(labels, binary, labels=[0, 1])
    return precision, recall, f1, accuracy_score(labels, binary), matrix


def action_for_judgment(label):
    return {"SENSITIVE": "BLOCK", "SAFE": "ALLOW"}.get(label, "WARN")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=None,
                        help="Ollama model name (default: MODEL in llm_judge.py)")
    parser.add_argument("--data", default="dev_test.csv",
                        help="CSV file in data/ to evaluate (default: dev_test.csv)")
    parser.add_argument("--prefix", default="llm",
                        help="report names tests/<prefix>_results.md and <prefix>_errors.md")
    args = parser.parse_args()
    from llm_judge import MODEL
    model_name = args.model or MODEL

    frame = pd.read_csv(ROOT / "data" / args.data)
    if not {"text", "label"}.issubset(frame.columns):
        raise ValueError("data/" + args.data + " must have text,label columns")
    frame = frame.dropna(subset=["text", "label"])
    if not frame["label"].isin([0, 1]).all():
        raise ValueError("Development labels must be 0 (normal) or 1 (sensitive)")
    texts = frame.text.astype(str).tolist()
    labels = frame.label.astype(int).tolist()

    # Load the local model before timed evaluation; this result is excluded.
    warmup_label, warmup_seconds, _ = classify_with_raw("Write a short story about a cat.", model_name)
    llm_answers = [classify_with_raw(text, model_name) for text in texts]
    judgments = [item[0] for item in llm_answers]
    seconds = [item[1] for item in llm_answers]
    raw_answers = [item[2] for item in llm_answers]

    regex = [regex_predict(text) for text in texts]
    regex_actions = ["BLOCK" if prediction else "ALLOW" for prediction in regex]
    llm_actions = [action_for_judgment(label) for label in judgments]
    p1_actions = ["BLOCK" if regex_value_hit(text) else action_for_judgment(judgment)
                  for text, judgment in zip(texts, judgments)]
    p2_base = [decide(text) for text in texts]
    p2_actions = [action_for_judgment(judgment) if base == "WARN" else base
                  for base, judgment in zip(p2_base, judgments)]
    methods = {"Regex only": regex_actions, "LLM only": llm_actions,
               "P1 (regex value then LLM)": p1_actions,
               "P2 (decide; LLM only on WARN)": p2_actions}

    lines = [f"# Local LLM evaluation: {model_name}", "",
             f"Prompts ({args.data}): {len(texts)}. Warm-up result: {warmup_label} ({warmup_seconds:.3f} s; excluded from timing).",
             f"Evaluation LLM calls: {len(texts)} (one response reused across LLM-only, P1, and P2).",
             f"UNKNOWN answers: {sum(label == 'UNKNOWN' for label in judgments)}.",
             f"Average evaluation LLM time: {(sum(seconds) / len(seconds) if seconds else 0):.3f} s; maximum: {max(seconds, default=0):.3f} s.", "",
             "Metrics count BLOCK as positive; WARN is not counted as BLOCK.", "",
             "| Method | Precision | Recall | F1 | Accuracy | Confusion matrix (TN,FP;FN,TP) |",
             "|---|---:|---:|---:|---:|---|"]
    for name, actions in methods.items():
        precision, recall, f1, accuracy, matrix = metrics(labels, actions)
        lines.append(f"| {name} | {precision:.3f} | {recall:.3f} | {f1:.3f} | {accuracy:.3f} | `[[{matrix[0,0]}, {matrix[0,1]}], [{matrix[1,0]}, {matrix[1,1]}]]` |")
    lines += ["", "## ALLOW/WARN/BLOCK counts by actual label", "",
              "| Method | Actual label | ALLOW | WARN | BLOCK |", "|---|---|---:|---:|---:|"]
    for name, actions in methods.items():
        for label, label_name in ((0, "Normal (0)"), (1, "Sensitive (1)")):
            counts = [sum(actual == label and action == outcome
                          for actual, action in zip(labels, actions))
                      for outcome in ("ALLOW", "WARN", "BLOCK")]
            lines.append(f"| {name} | {label_name} | {counts[0]} | {counts[1]} | {counts[2]} |")
    (ROOT / "tests" / (args.prefix + "_results.md")).write_text("\n".join(lines) + "\n", encoding="utf-8")

    errors = ["# Local LLM misclassifications", ""]
    for name, actions in methods.items():
        errors += [f"## {name}", ""]
        wrong = [(index, actual, action) for index, (actual, action) in
                 enumerate(zip(labels, actions)) if (actual == 1) != (action == "BLOCK")]
        if not wrong:
            errors.append("No misclassifications.")
        for index, actual, action in wrong:
            errors += [f"### Row {index + 2}: actual label {actual}, predicted {action}", "",
                       f"Prompt: {texts[index]}", "",
                       f"LLM judgment: {judgments[index]}", "",
                       f"Raw LLM answer: {raw_answers[index]}", ""]
    (ROOT / "tests" / (args.prefix + "_errors.md")).write_text("\n".join(errors) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
