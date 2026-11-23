# How the prompt classifier works

ShadowGuard uses regex rules and a text classifier to decide whether to allow, warn about, or block a prompt. Strongly structured secret formats block immediately. Keyword-only matches and prompts without regex hits use thresholds tuned on the generated validation split.

## TF-IDF

TF-IDF turns text into numbers. It gives more weight to text pieces that are useful in one prompt but do not appear in nearly every prompt. The model can then learn which pieces tend to appear in sensitive examples.

## Character n-grams

Character n-grams are short overlapping chunks of letters, such as `pass`, `word`, or `sswo`. This project uses chunks two to five characters long, including chunks at word boundaries. They can help recognize misspellings, spaced or altered spellings, and partial secret formats.

## Logistic regression

Logistic regression learns a weight for each text feature. It combines those weights to estimate the chance that a prompt is sensitive. The classifier uses balanced class weights so mistakes on either label matter during training. The generated validation split selects the ML-only threshold and the three decision thresholds; neither development nor final test data tunes them.

## Precision, recall, and F1

Precision answers: of the prompts flagged as sensitive, how many really are sensitive in the labeled test data? Recall answers: of the sensitive prompts in that data, how many did the system catch? F1 combines precision and recall into one score, balancing the two. Accuracy is the share of all predictions that are correct. The confusion matrix shows correct and incorrect counts for both classes.

## Shortcut learning and the fix

An early evaluation exposed shortcut learning: the strongest model features included repeated-zero strings such as `0000` and demo markers. A later review found that ordinary function words such as `my`, `to`, `the`, and `is` could also separate classes because normal prompts were mostly security questions while sensitive prompts used unrelated everyday wording. We detected these shortcuts by inspecting the model's highest positive-weight features and checking the errors on the reviewed development set.

Normal training prompts now come mostly from the Databricks Dolly 15K instruction dataset, alongside hard-negative questions about passwords, tokens, PAN, Aadhaar, OTP, and PINs. Sensitive examples include realistic fake secrets inserted into Dolly instructions, so everyday wording appears in both labels. Dolly is distributed under the Creative Commons Attribution-ShareAlike 3.0 Unported (CC BY-SA 3.0) license; retain attribution and share adaptations under the same license. The fetch script filters instructions that match the regex baseline. `data/dev_test.csv` contains the reviewed development prompts, and only `data/final_test.csv` is used for final evaluation.

The decision logic returns `BLOCK` for strong formats such as API and AWS keys, JWTs, bearer tokens, private keys, PAN, Aadhaar, card numbers, and connection strings. Keyword-only regex matches block only when their score meets `t_kw`; without a regex hit, scores at or above `t_high` block, scores at or above `t_low` warn, and lower scores allow. All thresholds are chosen on generated validation data.

## Why combine rules and ML?

The regex rules are easy to explain and are strong for known formats such as employee IDs and email addresses. The model can learn patterns and wording that were not written as explicit rules. The hybrid flags if either method detects a prompt, favoring coverage while the report makes the extra false positives visible. This is a student-project demonstration trained on synthetic examples; it should not be treated as proof of production accuracy.
# Local LLM review for uncertain prompts

The local LLM is used only when the fast rules and classifier leave a prompt
uncertain. Clear credential values are handled by regex, while ordinary
classification stays with the existing local classifier. The LLM is a second
opinion for WARN decisions, not the first step for every prompt.

An early one-line prompt to the LLM marked a harmless poem as SENSITIVE. Adding
clear definitions of SENSITIVE and SAFE plus a few-shot set of examples fixed
that behavior in manual checks: the examples distinguish revealing a password
from asking how password hashing works, and include a harmless creative-writing
example.

Prompt injection risk is reduced by using a fixed system instruction, placing
the user text inside delimiters, removing any copies of those delimiters from
the user text before insertion, and asking for a one-word answer. Regex checks
run first so known exposed values do not depend on the model. If the LLM refuses,
times out, returns an unclear response, or otherwise fails to classify, its
result is UNKNOWN; UNKNOWN always becomes WARN and never ALLOW.

## Round 6 error analysis

Two LLM failure patterns guided this update. Refusal-style or misspelled
responses such as `SENITIVE` now fail closed: answers beginning with `SEN` or
containing refusal or sensitive-data terms become SENSITIVE, while other
unrecognized responses remain UNKNOWN. Topic questions were sometimes treated
as disclosures, so the system instruction now emphasizes whether text contains
actual values rather than merely mentioning a topic, with additional SAFE
examples for authentication and identity questions.

The shared Python and extension regex rules now cover AWS access keys, Indian
mobile numbers with optional separators, OTPs near 4–8 digit values, credential
values after `pass`, `pwd`, or `password` without requiring “is”, and signing
secrets introduced by “secret key”. A bare strong-password question is kept
unflagged.
