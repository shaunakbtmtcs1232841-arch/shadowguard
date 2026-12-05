"""Read-only summaries of data/events.db for the ShadowGuard dashboard.

Only counts, domains, client IPs and the short details text are returned.
Prompt text is never stored in the database, so it can never appear here.
"""
import sqlite3

import config


def _rows(connection, query, params=()):
    """Run a query and return plain dictionaries."""
    connection.row_factory = sqlite3.Row
    return [dict(row) for row in connection.execute(query, params)]


def _detail(details, key):
    """Pull one "key=value" field out of the details text (fields end with ';')."""
    for part in str(details).split(";"):
        part = part.strip()
        if part.startswith(key + "="):
            return part[len(key) + 1:]
    return ""


def _read_list(path):
    """Read a one-domain-per-line file, ignoring blanks and comments."""
    try:
        with open(path, encoding="utf-8") as handle:
            return [line.strip() for line in handle if line.strip() and not line.startswith("#")]
    except OSError:
        return []


def summary(db_path=None, limit=25):
    """Build every number and table the dashboard shows, in one dictionary."""
    db_path = db_path or config.DB_PATH
    result = {
        "network": {"blocked": 0, "allowed": 0},
        "prompts": {"WARN": 0, "BLOCK": 0},
        "prompt_layers": {},
        "top_domains": [],
        "top_clients": [],
        "recent": [],
        "watched_domains": len(_read_list(config.AI_DOMAINS_FILE)),
        "approved_domains": _read_list(config.APPROVED_DOMAINS_FILE),
    }
    try:
        connection = sqlite3.connect("file:{}?mode=ro".format(db_path), uri=True)
    except sqlite3.OperationalError:
        return result  # no events logged yet
    with connection:
        try:
            # 1. Network layer (detector): AI site visits, blocked vs approved.
            for row in _rows(connection, "SELECT action, COUNT(*) AS n FROM events "
                                         "WHERE module='detection' GROUP BY action"):
                result["network"][row["action"]] = row["n"]
            # 2. Prompt guard (gateway API): WARN/BLOCK decisions and which layer decided.
            for row in _rows(connection, "SELECT action, details FROM events WHERE module='prompt_guard'"):
                result["prompts"][row["action"]] = result["prompts"].get(row["action"], 0) + 1
                layer = _detail(row["details"], "layer") or "unknown"
                result["prompt_layers"][layer] = result["prompt_layers"].get(layer, 0) + 1
            # 3. Which AI services are used most, and from which machines.
            result["top_domains"] = _rows(connection,
                "SELECT domain, action, COUNT(*) AS n FROM events WHERE module='detection' "
                "GROUP BY domain, action ORDER BY n DESC LIMIT 10")
            result["top_clients"] = _rows(connection,
                "SELECT client_ip, COUNT(*) AS n, "
                "SUM(CASE WHEN action IN ('blocked','BLOCK') THEN 1 ELSE 0 END) AS blocked "
                "FROM events GROUP BY client_ip ORDER BY n DESC LIMIT 10")
            # 4. Latest events from both modules; prompt hashes are shortened for display.
            recent = _rows(connection,
                "SELECT id, timestamp, client_ip, domain, module, action, details "
                "FROM events ORDER BY id DESC LIMIT ?", (limit,))
            for event in recent:
                if event["module"] == "prompt_guard":
                    event["details"] = "{} – {}".format(
                        _detail(event["details"], "layer"), _detail(event["details"], "reason"))
            result["recent"] = recent
        except sqlite3.OperationalError:
            pass  # table not created yet
    connection.close()
    return result
