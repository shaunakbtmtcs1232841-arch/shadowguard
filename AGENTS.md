# ShadowGuard – Project Context for Codex

## About
ShadowGuard is a student minor project (network security) that detects and
controls "Shadow AI": use of unapproved AI websites on a network.

## Lab environment (VMware)
- Gateway VM: Kali Linux, acts as a router for the client.
  - eth0 = NAT (internet), eth1 = LAN segment "shadownet" 192.168.50.1/24
  - Networking is managed by NetworkManager (nmcli), not netplan.
- Client VM: Ubuntu Desktop, 192.168.50.10, all traffic goes via the gateway.
- All code runs on the Kali gateway with Python 3.

## Folder structure
- detection/  : Scapy script that detects AI websites (DNS + TLS SNI)
- blocking/   : scripts to block unapproved AI domains
- datacheck/  : mitmproxy addon that finds sensitive data in AI requests
- dashboard/  : Flask web dashboard
- data/ai_domains.txt       : one AI domain per line
- data/approved_domains.txt : allowed AI domains
- data/events.db            : shared SQLite database for all modules
- tests/      : pytest tests and test results

## Shared database
All modules write to data/events.db, table `events`:
id, timestamp, client_ip, domain, module, action, details

## Coding rules
- Python 3 only. Allowed libraries: scapy, mitmproxy, flask, sqlite3, pytest,
  scikit-learn, pandas, joblib.
- Keep code simple and readable; this is a student project that must be
  explained in a viva. Add clear comments explaining each step.
- Settings (interface name, file paths) go in a config.py, not hard-coded.
- Never store full sensitive values in the database; store masked values.
- Do not run sudo, iptables or network-changing commands. Write them in
  README instructions instead.
