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
