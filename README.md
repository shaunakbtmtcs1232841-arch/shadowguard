# Shadowguard

## Detection module

On the Kali gateway, install Scapy if it is not already available, then run the
detector with root privileges so it can capture packets:

```bash
sudo python3 -m pip install scapy
sudo python3 detection/detector.py
```

The detector listens on `eth1` (configured in `config.py`). Put domains to watch
in `data/ai_domains.txt`, one domain per line; subdomains are matched too. For
example, `api.example.ai` matches a configured `example.ai`. Alerts are printed
and recorded in `data/events.db`; repeat alerts for the same client and domain
are suppressed for 10 seconds.
