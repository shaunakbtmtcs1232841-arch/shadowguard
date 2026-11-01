# ShadowGuard Prompt Guard: viva notes

ShadowGuard Prompt Guard is a Firefox extension that checks text before it is
sent to Claude or an Anthropic page. It works in the browser, so it does not
need to read network traffic or install a proxy certificate.

## How it works

1. `manifest.json` asks Firefox to load the extension on `claude.ai` and
   `anthropic.com`. The browser ID lets Firefox identify this extension.
2. Firefox loads `rules.js` and `content.js` at the start of the page. The
   rules file has the approved site list, sensitive words, and patterns in one
   place. The same file can also be loaded by Node for its tests.
3. The content script listens in the capture phase for Enter, send-button
   clicks, and paste. It reads the editor text or the pasted text and checks it
   with `scanText`.
4. If the check finds a possible secret or personal identifier, the extension
   cancels the browser event before the page handles it. A red warning names
   the finding categories and shows only masked samples. The blocked-attempt
   counter is saved in Firefox local extension storage.
5. The popup displays the protection status, counter, and categories being
   checked. It does not store the prompt contents.

## Detection rules

The checks include password and secret words, credential pairs, token and key
formats, private-key headers, employee IDs, Aadhaar, PAN, Indian mobile
numbers, and email addresses. The employee ID prefix and digit count can be
edited in `extension/rules.js`. These patterns are safeguards: they can miss
unusual formats and can sometimes flag innocent text, so a user should review
the warning and remove sensitive information before trying again.

Paste is checked before the pasted content enters the editor. Enter and send
button checks inspect the current editor contents. Detection happens locally
in the page; full prompt values are not sent to a server or saved by the
extension.

## Bypasses found in testing

### Send button bypass (click landed on an icon inside the button)

Testing showed that clicking Claude's orange send arrow could send a sensitive
prompt. The browser reported the inner icon as the click target, so the first
version did not reliably identify the surrounding button. The content script
now resolves the target to its closest real button and listens during capture
for pointer, mouse, click, touch, and form-submit events. It treats a button as
a send control when its accessible label or title says “send,” it submits a
form, or it shares a composer container with the prompt editor. A debug flag in
`content.js` can be enabled to log the target, resolved button, and decision.

### Misspelt sensitive keywords

Testing also found that an exact keyword check missed typos such as
`passqword`. The rules now lowercase and normalize common separators and
leetspeak, then allow one edit for keywords at least six letters long. For
example, `passqword`, `pasword`, and `passwrd` can match `password`, while
`passport` stays allowed because it is two edits away. A mixed uppercase,
lowercase, digit, and symbol value of at least eight characters is also
flagged, either on its own or near credential wording. Findings identify a
misspelt keyword and show only a masked sample.

These broader checks catch common attempts to disguise a secret, but increase
the chance of a false alarm. Keeping the edit-distance limit at one and
requiring all four character types for standalone password-like values helps
balance that trade-off; users should still review warnings before retrying.
