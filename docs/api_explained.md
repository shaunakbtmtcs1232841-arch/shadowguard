# Prompt API flow

The Firefox extension checks locally first. If the local value rules find a
credential or personal value, the extension blocks it immediately. Otherwise
the extension pauses the send and asks the gateway API at
`http://192.168.50.1:5000/check` to evaluate the text. The API checks the
pipeline's value regex, then the existing ML decision function, and only calls
the LLM judge when the ML result is `WARN`. A sensitive judge result becomes
`BLOCK`, a safe result becomes `ALLOW`, and an unknown result stays `WARN`.

## Why the background script

Firefox content scripts run in a restricted page context. `background.js`
owns the gateway fetch and the manifest grants that script the gateway host
permission. This keeps network access out of the page's content script and
allows the extension to use the same API permission in one place.

## Fail-closed behavior

The extension waits up to eight seconds for the gateway. A timeout or network
error becomes `WARN`, which requires the user to choose **Send anyway** or
**Cancel**. It never silently treats an unavailable gateway as approval.

## Stored data

Every API `WARN` and `BLOCK` is recorded in the shared SQLite events table.
The prompt itself is not stored. The event details contain the decision layer,
a short reason, matched categories, and a SHA-256 hash. A hash supports event
correlation without retaining the original prompt, although it should still be
handled as event metadata.

## Run it on Kali

From the project directory, run the API with Python 3:

```bash
python3 api/server.py
```

It binds to `192.168.50.1:5000`; change `API_HOST` or `API_PORT` in
`config.py` for a different gateway configuration. Install and start the local
Ollama model used by `ml/llm_judge.py` for judge decisions. The API itself uses
only Python's standard library for HTTP and JSON; it imports the existing
ShadowGuard pipeline and database modules.

## Cold start

Before the API accepts requests, it calls `llm_judge.classify("hello")` once
and prints how long the warm-up took. This loads the model into Ollama's memory,
so the first real prompt does not have to wait for model loading. After a reboot,
the model starts cold again; the warm-up can take longer than later calls.

To allow LAN clients through the gateway firewall, review and run
`sudo sh blocking/allow_api.sh` on Kali, then save the rules with
`sudo netfilter-persistent save`. The script permits TCP port 5000 on `eth1`
from `192.168.50.0/24`.

Load `extension/manifest.json` as a temporary Firefox add-on. The popup shows
ALLOW, WARN, and BLOCK counts plus whether `/health` can reach the gateway.

## Bug fixes found in live testing

Live testing found that authentication fields and buttons could trigger a
prompt warning, and clicks inside the warning itself could be intercepted.
The guard now skips authentication routes and non-composer controls; its own
UI has a dedicated root excluded from event checks, with working Cancel,
Send anyway, and Escape behavior.

## Live-testing fixes (5 Dec)

Problems found when the extension was first used on claude.ai, and the fixes:

- **Every prompt showed WARN.** The background script swallowed fetch errors, so the
  cause was invisible. The request now uses `Content-Type: text/plain` (a "simple"
  request, so the browser sends no CORS preflight), errors are logged with the prefix
  `[ShadowGuard]`, and the WARN box shows the reason (for example
  "Gateway unreachable (no answer within 8 s)"). The gateway's `OPTIONS` answer is now a
  proper empty 204, and the server prints one line per request.
- **Firefox host permissions are optional in MV3.** After loading the add-on, open
  `about:addons` → ShadowGuard → *Permissions and data* and switch on access to
  `http://192.168.50.1:5000` and claude.ai.
- **Approved prompts sent with Enter were never sent.** After an ALLOW the guard now
  finds the composer's send button and clicks it once (a one-shot bypass flag stops a
  second check).
- **Early pointer events.** `pointerdown`/`mousedown` on the send button are only held
  back; the check runs once, on `click`.
- Login pages and the extension's own WARN box are ignored (fixed earlier).
- `scripts/start_gateway.sh` checks forwarding, NAT, dnsmasq, firewall and Ollama, then
  starts the API. `allow_api.sh` no longer adds duplicate firewall rules.
- **Firefox MV3 upgrades extension requests to HTTPS.** The default extension CSP in
  Firefox MV3 contains `upgrade-insecure-requests`, which silently rewrote
  `http://192.168.50.1:5000` to `https://` (NetworkError). The manifest now sets
  `"content_security_policy": {"extension_pages": "script-src 'self'"}`.
- **Firefox Local Network Access (Firefox 151+).** Requests from a public site's context
  to a private IP can be blocked. In the lab client: `about:config` →
  `network.lna.skip-domains = 192.168.50.1,claude.ai` and `network.lna.blocking = false`.
  In an organisation this is set centrally with the enterprise policy
  `LocalNetworkAccess` (SkipDomains).
- **Keyword-only prompts were blocked locally.** "help me reset my password" was blocked
  only because of the word "password". The browser now blocks locally only exposed
  values; keyword-only prompts go to the gateway (ML, then LLM). Pastes are checked
  locally for values only; everything else is checked once, at send time.
- Temporary add-ons are removed when Firefox restarts: reload it from `about:debugging`
  and switch on the host permissions again.
