# Detector code explained

This guide walks through `config.py`, `db.py`, and `detection/detector.py` in
the same order as the code. The detector watches traffic seen by the gateway,
looks for configured domain names, prints alerts, and stores those alerts in
SQLite.

## `config.py`

- `"""Shared paths and settings used by Shadowguard modules."""` describes
  the purpose of this file. The text between triple quotes is a module
  docstring: documentation for the whole file.
- `from pathlib import Path` imports Python's path helper. It builds file paths
  in a way that works across operating systems.
- `BASE_DIR = Path(__file__).resolve().parent` finds the directory containing
  this `config.py` file. `__file__` is the file's own path; `resolve()` makes it
  absolute; `parent` means its containing folder.
- `INTERFACE = "eth1"` tells the detector which network interface to listen on.
  The Kali gateway must have an interface with this name, or this setting must
  be changed to the correct interface.
- `CAPTURE_INTERFACES = [INTERFACE]` keeps the normal capture on the LAN
  interface only. This preserves the real client IP before NAT and avoids
  duplicate observations of forwarded requests on `eth0`.
- `AI_DOMAINS_FILE = BASE_DIR / "data" / "ai_domains.txt"` builds the full path
  to the list of domains the detector should watch.
- `APPROVED_DOMAINS_FILE = BASE_DIR / "data" / "approved_domains.txt"` builds
  the full path to the approved domain list. This setting is available to
  modules that need it; the current detector does not read it.
- `DB_PATH = BASE_DIR / "data" / "events.db"` builds the full path where the
  event database is stored.

Using `BASE_DIR` means these paths do not depend on the directory from which
you launch Python.

## `db.py`

- The first line is a module docstring saying this file handles shared SQLite
  event storage.
- `import sqlite3` loads Python's built-in SQLite database library.
- `from datetime import datetime, timezone` imports tools for making a date and
  time, including a timezone-aware UTC time.
- `from config import DB_PATH` gets the database location from the shared
  configuration.
- `def initialize_db():` defines a function that prepares the database.
- Its docstring explains that it creates the database and table if they are
  missing.
- `DB_PATH.parent.mkdir(parents=True, exist_ok=True)` makes the parent folder
  (the `data` folder). `parents=True` can create missing parent folders, and
  `exist_ok=True` avoids an error if the folder already exists.
- `with sqlite3.connect(DB_PATH) as connection:` opens the database. SQLite
  creates the database file if it is not there yet. The `with` block closes the
  connection cleanly afterward.
- `connection.execute(...)` sends a SQL command to the database.
- `CREATE TABLE IF NOT EXISTS events` creates a table named `events`, but keeps
  an existing table as it is.
- `id INTEGER PRIMARY KEY AUTOINCREMENT` gives each row its own increasing ID.
- `timestamp TEXT NOT NULL` stores when the alert happened; `NOT NULL` means a
  row must have a value.
- `client_ip TEXT NOT NULL` stores the IP address of the device that made the
  request.
- `domain TEXT NOT NULL` stores the matched configured domain.
- `module TEXT NOT NULL` records which Shadowguard component created the event.
- `action TEXT NOT NULL` records what happened, such as `detected`.
- `details TEXT NOT NULL` holds extra information, such as `source=DNS` or
  `source=SNI`.
- `expected_columns` lists the exact shared column order from `AGENTS.md`.
- If an older events table exists, `initialize_db()` renames it, creates the
  current schema, copies the old event values into the new columns, and drops
  the temporary old table. This upgrades the earlier `source` schema while
  retaining saved event rows.
- `def log_event(client_ip, domain, module, action, details, timestamp=None):`
  defines the function other modules call to save an event. The timestamp is
  optional.
- `initialize_db()` makes sure the table exists before trying to insert a row.
- `event_time = timestamp or ...` uses the supplied timestamp when present. If
  it is missing, `datetime.now(timezone.utc)` gets the current UTC time, and
  `isoformat(timespec="seconds")` formats it as readable text to the nearest
  second.
- The next `with sqlite3.connect(DB_PATH)` opens the database for the write.
- The `INSERT INTO events (...) VALUES (?, ?, ?, ?, ?, ?)` statement adds one row.
  The question marks are placeholders for data, not text to be pasted into the
  SQL command.
- `(event_time, client_ip, domain, module, action, details)` supplies the six
  values in the same order. Parameterized values help keep data separate from SQL
  commands.

## `detection/detector.py`

### Imports and setup

- The first line is a docstring describing the detector's job.
- `import argparse` loads Python's command-line option helper for `--debug`.
- `import sys` gives access to Python's module search path.
- `import time` provides a clock used by the repeat-alert timer.
- `from datetime import datetime` provides formatting for the printed alert
  time.
- `from pathlib import Path` helps find the repository folder.
- `REPO_ROOT = Path(__file__).resolve().parent.parent` starts at this script's
  folder, goes up one directory, and finds the repository root.
- `if str(REPO_ROOT) not in sys.path:` checks whether that root is already in
  Python's import search list.
- `sys.path.insert(0, str(REPO_ROOT))` adds it at the front if needed. This
  lets the script import `config.py` and `db.py` even when launched from a
  different current directory.
- `from config import AI_DOMAINS_FILE, CAPTURE_INTERFACES` imports the watch-list
  path and capture interface list. `# noqa: E402` tells a style checker that the
  import is intentionally below the path setup.
- `from db import log_event` imports the function that stores alerts.
- `from scapy.all import ...` imports Scapy's packet types for DNS, IP, UDP,
  TCP, and its `sniff` packet-capture function.
- `from scapy.layers.tls.all import TLSClientHello, TLS_Ext_ServerName` imports
  Scapy's types for the TLS Client Hello and its server-name extension.
- `ALERT_COOLDOWN_SECONDS = 10` sets the time during which a repeated alert is
  suppressed.
- `_last_alert = {}` creates an initially empty dictionary. It will remember
  when each client/domain pair last generated an alert. The leading underscore
  marks it as an internal implementation detail by convention.

### `load_ai_domains()`

- `def load_ai_domains():` defines a function for reading the watch list.
- `domains = set()` starts an empty set. A set stores unique values, so duplicate
  lines do not create duplicate entries.
- `with AI_DOMAINS_FILE.open("r", encoding="utf-8") as domain_file:` opens the
  file for reading text as UTF-8.
- `for line in domain_file:` processes the file one line at a time.
- `line.split("#", 1)[0]` discards a comment beginning with `#` and everything
  after it on that line.
- `.strip().lower().strip(".")` removes surrounding whitespace, changes the
  domain to lowercase, and removes dots at its ends. Domain matching should not
  depend on capitalization or a final DNS dot.
- `if name:` skips blank lines and comment-only lines.
- `domains.add(name)` adds the cleaned domain to the set.
- `return domains` gives the completed set back to the caller.

### `matching_domain(name, known_domains)`

- The function definition says it takes the name found in a packet and the
  configured set, and returns the matching configured domain.
- `candidate = name.lower().rstrip(".")` normalizes the found name to lowercase
  and removes its trailing DNS dot.
- `for domain in known_domains:` checks each configured domain.
- `candidate == domain` checks for an exact match. For example,
  `example.ai` matches `example.ai`.
- `candidate.endswith("." + domain)` checks whether the name ends in a dot
  followed by the configured domain. Thus `api.example.ai` matches
  `example.ai`.
- The dot is important: `notexample.ai` does not end with `.example.ai`, so it
  does not match by accident.
- `return domain` reports the configured domain that matched, rather than the
  full subdomain. If none match, `return None` means “no match.”

### `get_client_ip(packet)`

- This function returns the packet sender's IP address.
- `if IP in packet:` checks whether Scapy found an IPv4 layer.
- `return packet[IP].src` returns the source (sender) IPv4 address.
- `if IPv6 in packet:` checks for an IPv6 layer if there was no IPv4 layer.
- `return packet[IPv6].src` returns its source address.
- `return "unknown"` is a fallback for a packet with neither IP layer.

### `extract_sni(packet)`

- This function looks for a server name in a TLS Client Hello.
- `if not packet.haslayer(TLSClientHello): return None` stops early if Scapy
  did not identify a Client Hello in this packet.
- `hello = packet[TLSClientHello]` gets the Client Hello layer from the packet.
- `for extension in hello.ext or []:` visits its extensions. `or []` makes a
  missing extension list behave like an empty list.
- `isinstance(extension, TLS_Ext_ServerName)` keeps the server-name extension.
- `for server_name in extension.servernames or []:` visits names inside that
  extension, if any.
- `getattr(server_name, "servername", None)` reads the `servername` field if it
  exists; otherwise it returns `None` instead of raising an error.
- `if name:` skips an empty name.
- `name.decode("utf-8", errors="ignore").rstrip(".")` changes the bytes from
  the packet into text and removes a possible trailing dot. Invalid UTF-8
  bytes are ignored.
- `return None` means no usable SNI name was found.

### `handle_packet(packet, known_domains)`

- This callback inspects one packet. Scapy calls it for every captured packet.
- `source = None` and `queried_name = None` start with no identified source or
  domain name.
- `if UDP in packet and (packet[UDP].sport == 53 or packet[UDP].dport == 53) and DNS in packet:`
  checks for a UDP packet using DNS port 53 in either direction that Scapy also
  decoded as DNS.
- `dns = packet[DNS]` gets the DNS data.
- `question = packet.getlayer(DNSQR)` asks Scapy directly for the DNS question
  layer, rather than depending on the shape of the `qd` field.
- `dns.qr == 0` means this is a DNS query. Responses have `qr == 1` and are
  skipped. A missing question is skipped too.
- `raw_name = question.qname` reads the question's requested name.
- The `isinstance(raw_name, bytes)` check decodes packet bytes as UTF-8 text;
  the other branch safely converts a value that Scapy already made text.
- `.rstrip(".").lower()` removes the trailing DNS dot and lowercases the name
  before matching. `ChatGPT.COM.` becomes `chatgpt.com`.
- `source = "DNS"` marks this name as having come from a DNS query.
- With `--debug`, the following print shows every DNS query name found, even
  when it is not in the configured watch list.
- `elif TCP in packet and packet[TCP].dport == 443:` handles TCP packets
  addressed to port 443 (the usual HTTPS port) when the DNS condition did not
  apply.
- `queried_name = extract_sni(packet)` asks the helper to look for SNI in a TLS
  Client Hello.
- A found SNI name is lowercased before matching and marked with source `SNI`.
- With `--debug`, the following print shows every SNI name found, including
  names outside the watch list.
- `if not queried_name: return` ignores packets that did not contain a usable
  name.
- `domain = matching_domain(queried_name, known_domains)` compares the name to
  the configured domain list.
- `if not domain: return` ignores names outside the watch list.
- `client_ip = get_client_ip(packet)` finds which client sent the packet.
- `now = time.time()` reads the current clock as seconds, for measuring the
  cooldown interval.
- `alert_key = (client_ip, domain)` creates a pair used as a dictionary key.
  The source (DNS or SNI) is deliberately not part of the key, so seeing the
  same domain by both methods still counts as a repeat from that client.
- `_last_alert.get(alert_key)` looks up the previous alert time. It returns
  `None` when this pair has not alerted before.
- `if previous_alert is not None and now - previous_alert < 10: return` ignores
  the event if fewer than 10 seconds have passed since the last alert for this
  same client and matched domain. On the first query `previous_alert` is
  `None`, so the first alert is not suppressed.
- `_last_alert[alert_key] = now` remembers the time for this alert. A later
  request after the cooldown can alert again.
- `datetime.now().astimezone()` gets the current local time and timezone.
- `.strftime(...)` formats it as year-month-day, clock time, and timezone name.
- The `print(...)` line displays an alert with time, client IP, matched domain,
  and whether the name came from DNS or SNI. `flush=True` makes it appear
  promptly instead of waiting in an output buffer.
- `log_event(..., module="detection", action="detected", details=f"source={source}")`
  saves the event with the shared schema. Its details say whether the match
  came from DNS or SNI.

### `main()` and starting the program

- `def main():` defines the detector's startup function.
- `argparse.ArgumentParser(...)` and `parser.add_argument("--debug", ...)`
  define the optional debug flag. `parse_args()` reads the option supplied by
  the operator.
- `parser.add_argument("--interface", ...)` adds an interface override. By
  default it uses the first (and only) entry in `CAPTURE_INTERFACES`, which is
  `eth1`; passing `--interface eth0` selects the NAT interface for gateway
  self-tests.
- `known_domains = load_ai_domains()` reads the watch list once at startup.
- The `print(...)` line tells the operator which interface is being monitored
  and how many domain entries were loaded.
- `sniff(...)` starts Scapy packet capture and keeps listening until stopped.
- `iface=args.interface` listens on the selected interface. The default `eth1`
  sees client packets before NAT, keeping their real client IP in the alert.
- `filter="udp port 53 or tcp port 443"` captures UDP DNS and TCP HTTPS on
  either side of each connection; UDP port 53 is explicitly included.
- `prn=lambda ...` tells Scapy to call `handle_packet` for each packet, passing
  the loaded domain set and whether debug output was requested.
- `store=False` tells Scapy not to keep every packet in memory; the callback
  handles packets as they arrive.
- `if __name__ == "__main__":` checks whether this file was run as a program,
  rather than imported by another Python file.
- `main()` starts the capture only when the file is run directly.

## How the packet capture works

Scapy's `sniff()` asks the operating system's packet-capture support to listen
on the selected interface, `eth1` by default. The capture filter narrows
traffic to DNS queries and HTTPS TCP traffic. Each matching packet is decoded into layers (such as IP, UDP, DNS, or
TLS), then passed to the callback in `prn`. Packet capture needs suitable
permissions, which is why the README runs the program with `sudo` on the Kali
gateway. The gateway can only see traffic that actually crosses the interface
it is monitoring.

## How SNI is read from TLS Client Hello

When a client begins a TLS connection, it sends a Client Hello to start the
handshake. A Client Hello may include a Server Name Indication (SNI) extension
that names the host the client wants to reach. Scapy decodes that message into
`TLSClientHello`; the detector finds the `TLS_Ext_ServerName` extension, reads
its `servername` bytes, and decodes them into text. The resulting name goes
through the same domain matching used for DNS. SNI may not be available in
every connection, for example when the client uses encrypted Client Hello
(ECH), or when Scapy cannot decode the Client Hello from the captured packet.
With `--debug`, each decoded SNI name is printed before checking the watch
list.

## How subdomain matching works

Suppose `example.ai` is in `data/ai_domains.txt`. The code first checks exact
equality, then checks whether a requested name ends with `.example.ai`:

| Requested name | Matches `example.ai`? | Reason |
| --- | --- | --- |
| `example.ai` | Yes | Exact match |
| `api.example.ai` | Yes | Ends with `.example.ai` |
| `deep.api.example.ai` | Yes | Also ends with `.example.ai` |
| `notexample.ai` | No | There is no dot boundary before `example.ai` |

The returned domain is the configured base domain (`example.ai`), so alerts for
its subdomains share the same repeat-alert timer.

## Why repeats are ignored for 10 seconds

One visit to a website can cause many DNS requests and TLS connections. Without
a cooldown, the console and database could fill with nearly identical alerts.
The detector remembers the last alert time for each `(client IP, matched
domain)` pair. If the same pair appears again before 10 seconds have passed, it
returns without printing or saving another event. A different client or domain
has its own timer, and the same pair can alert again after 10 seconds.

## DNS troubleshooting and the fix

The normal capture listens only on `eth1`, the LAN side of the gateway. This
shows the real client IP before traffic is translated by NAT and avoids seeing
the same forwarded request twice. A DNS lookup run directly on Kali normally
leaves through `eth0`, so use `sudo python3 detection/detector.py --interface
eth0` when testing a lookup generated by the gateway itself. The command-line
override does not change the default used for client monitoring.

The capture filter is `udp port 53 or tcp port 443`, so it includes UDP DNS
traffic (in either direction) as well as TCP HTTPS traffic. For DNS, the code
gets the question layer with `packet.getlayer(DNSQR)`, accepts only queries
where `dns.qr == 0`, and decodes the question name. It removes the trailing dot
and lowercases the result before domain matching. For example,
`ChatGPT.COM.` becomes `chatgpt.com`, which can match the entry in
`data/ai_domains.txt`.

The duplicate-alert check does not suppress the first event: there is no prior
timestamp for a new `(client IP, domain)` key, so `previous_alert` is `None` and
the cooldown condition is false. Later repeats for that same pair within ten
seconds are skipped.

Start with `sudo python3 detection/detector.py --debug` to troubleshoot client
traffic, or `sudo python3 detection/detector.py --interface eth0 --debug` to
troubleshoot the gateway's own traffic. Debug
mode prints each DNS query name and SNI name that the capture sees, before
checking whether the name appears in the configured AI domain list. If the
debug line does not appear, the packet was not captured; if it appears without
an alert, check the watch list and domain match.

Detection rows follow the shared schema exactly: `id`, `timestamp`,
`client_ip`, `domain`, `module`, `action`, and `details`. For an alert,
`module` is `detection`, `action` is `detected`, and `details` contains either
`source=DNS` or `source=SNI`.
