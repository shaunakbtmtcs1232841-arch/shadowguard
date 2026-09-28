# Shadowguard

## Detection module

On the Kali gateway, install Scapy if it is not already available, then run the
detector with root privileges so it can capture packets:

```bash
sudo python3 -m pip install scapy
sudo python3 detection/detector.py
```

The detector listens on `eth1` by default (configured in `config.py`) so it
sees the LAN client address before NAT. Put domains to watch in
`data/ai_domains.txt`, one domain per line; subdomains are matched too. For
example, `api.example.ai` matches a configured `example.ai`. Alerts are printed
and recorded in `data/events.db` using the shared `events` columns:
`id, timestamp, client_ip, domain, module, action, details`. Detection events
use `module="detection"`, `action="detected"`, and details such as
`source=DNS` or `source=SNI`. Repeat alerts for the same client and domain are
suppressed for 10 seconds.

To capture a lookup made by the Kali gateway itself, select its NAT interface
explicitly:

```bash
sudo python3 detection/detector.py --interface eth0
```

Use `--debug` to print every captured DNS query name and SNI name. The options
can be combined: `sudo python3 detection/detector.py --interface eth0 --debug`.
