# How the prompt classifier works

ShadowGuard keeps its existing JavaScript rules and adds a machine-learning score beside them. The training script compares each approach and evaluates a hybrid that flags when either the rules match or the model score reaches a threshold selected on a generated validation split.

## TF-IDF

TF-IDF turns text into numbers. It gives more weight to text pieces that are useful in one prompt but do not appear in nearly every prompt. The model can then learn which pieces tend to appear in sensitive examples.

## Character n-grams

Character n-grams are short overlapping chunks of letters, such as `pass`, `word`, or `sswo`. This project uses chunks two to five characters long, including chunks at word boundaries. They can help recognize misspellings, spaced or altered spellings, and partial secret formats.

## Logistic regression

Logistic regression learns a weight for each text feature. It combines those weights to estimate the chance that a prompt is sensitive. The classifier uses balanced class weights so mistakes on either label matter during training. A score of 0.5 or above is treated as sensitive.

## Precision, recall, and F1

Precision answers: of the prompts flagged as sensitive, how many really are sensitive in the labeled test data? Recall answers: of the sensitive prompts in that data, how many did the system catch? F1 combines precision and recall into one score, balancing the two. Accuracy is the share of all predictions that are correct. The confusion matrix shows correct and incorrect counts for both classes.

## Shortcut learning and the fix

An early evaluation exposed shortcut learning: the strongest model features included repeated-zero strings such as `0000` and demo markers. Those clues made the synthetic classes easy to separate, but they did not represent sensitive content and did not transfer to hand-written prompts; recall on `data/manual_test.csv` was only 0.58. We detected the problem by inspecting the model's highest positive-weight features and comparing generated-set performance with the separate manual set.

The generator now uses random-looking secret values instead of repeated-zero placeholders. It creates matched pairs with the exact same sentence frame, filler word (including `demo`, `mock`, `fake`, `sample`, `test`, and `example`), name, date, and ordinary number on both labels; only the prompt content changes. It also includes harmless questions about sensitive topics, casual Hinglish phrasing, misspellings, leetspeak, spaced words, unlabelled secrets, and confidential business, medical, and financial content. The training report uses five-fold cross-validation on generated training data, selects its decision threshold using a generated validation split, and reserves the manual set for final evaluation only.

## Why combine rules and ML?

The regex rules are easy to explain and are strong for known formats such as employee IDs and email addresses. The model can learn patterns and wording that were not written as explicit rules. The hybrid flags if either method detects a prompt, favoring coverage while the report makes the extra false positives visible. This is a student-project demonstration trained on synthetic examples; it should not be treated as proof of production accuracy.
