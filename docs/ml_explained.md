# How the prompt classifier works

ShadowGuard keeps its existing JavaScript rules and adds a machine-learning score beside them. The training script compares each approach and also evaluates a hybrid that blocks when either the rules match or the model's sensitive score reaches 0.5.

## TF-IDF

TF-IDF turns text into numbers. It gives more weight to text pieces that are useful in one prompt but do not appear in nearly every prompt. The model can then learn which pieces tend to appear in sensitive examples.

## Character n-grams

Character n-grams are short overlapping chunks of letters, such as `pass`, `word`, or `sswo`. This project uses chunks two to five characters long, including chunks at word boundaries. They can help recognize misspellings, spaced or altered spellings, and partial secret formats.

## Logistic regression

Logistic regression learns a weight for each text feature. It combines those weights to estimate the chance that a prompt is sensitive. The classifier uses balanced class weights so mistakes on either label matter during training. A score of 0.5 or above is treated as sensitive.

## Precision, recall, and F1

Precision answers: of the prompts flagged as sensitive, how many really are sensitive in the labeled test data? Recall answers: of the sensitive prompts in that data, how many did the system catch? F1 combines precision and recall into one score, balancing the two. Accuracy is the share of all predictions that are correct. The confusion matrix shows correct and incorrect counts for both classes.

## Why combine rules and ML?

The regex rules are easy to explain and are strong for known formats such as employee IDs and email addresses. The model can learn patterns and wording that were not written as explicit rules. The hybrid blocks if either method flags a prompt, favoring coverage while the report makes the extra false positives visible. This is a student-project demonstration trained on fake examples; it should not be treated as proof of production accuracy.
