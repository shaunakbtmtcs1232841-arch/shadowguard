# Dashboard

`http://192.168.50.1:5000/dashboard` – served by the same gateway API (`api/server.py`),
standard library only. The page calls `/api/summary` every 5 seconds.

What it shows (all from `data/events.db`, read-only):
- unapproved AI sites blocked and approved AI visits (detector, module `detection`);
- prompts blocked / warned (gateway, module `prompt_guard`) and which layer decided
  (regex, ml, llm, or gateway = unreachable);
- prompts allowed and average ML / LLM time since the server started (kept in memory,
  because ALLOW decisions are not written to the database);
- most detected AI services, clients, and the 25 latest events.

Access control: only IPs in `config.DASHBOARD_CLIENTS` (the gateway itself by default)
may open it; any other client gets HTTP 403, so employees cannot see monitoring data.
Prompt text is never stored, so it can never appear on the dashboard – only the layer,
reason and a SHA-256 hash (the hash is hidden on the page).

The extension popup has a "Reset counts" button to start a demo from zero.
