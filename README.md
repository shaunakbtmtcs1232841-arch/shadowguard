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
use `module="detection"`, with `action="blocked"` for unapproved domains and
`action="allowed"` for approved domains. Details include the source, such as
`source=DNS` or `source=SNI`. Repeat alerts for the same client and domain are
suppressed for 10 seconds.

To capture a lookup made by the Kali gateway itself, select its NAT interface
explicitly:

```bash
sudo python3 detection/detector.py --interface eth0
```

Use `--debug` to print every captured DNS query name and SNI name. The options
can be combined: `sudo python3 detection/detector.py --interface eth0 --debug`.

## DNS blocking module

The blocklist generator reads `data/ai_domains.txt` and
`data/approved_domains.txt`, then writes dnsmasq rules to
`blocking/shadowguard-blocklist.conf`. A listed approved domain is omitted;
each other AI domain and its subdomains resolve to `0.0.0.0`.

### Configure dnsmasq on the Kali gateway

1. Before installing or starting dnsmasq, check that nothing else is using
   DNS port 53:

   ```bash
   sudo ss -lntup | grep ':53 '
   ```

   If a service is already bound to port 53, identify and resolve that conflict
   before continuing.
2. Install dnsmasq:

   ```bash
   sudo apt update
   sudo apt install dnsmasq
   ```

3. Generate the initial blocklist:

   ```bash
   python3 blocking/generate_blocklist.py
   ```

4. Create `/etc/dnsmasq.d/shadowguard.conf` and add:

   ```ini
   interface=eth1
   listen-address=192.168.50.1
   bind-interfaces
   no-resolv
   server=8.8.8.8
   conf-file=/path/to/shadowguard/blocking/shadowguard-blocklist.conf
   ```

   Replace `/path/to/shadowguard` with the actual absolute project path on Kali.
5. Restart dnsmasq and check its status:

   ```bash
   sudo systemctl restart dnsmasq
   sudo systemctl status dnsmasq
   ```

6. On the Ubuntu client VM, change DNS for the active NetworkManager
   connection from `8.8.8.8` to `192.168.50.1`, then apply the connection
   change so new lookups use the gateway.
7. After editing either domain list, regenerate the blocklist and restart
   dnsmasq to load it:

   ```bash
   python3 blocking/generate_blocklist.py
   sudo systemctl restart dnsmasq
   ```

For a plain language description, see
[`docs/blocking_explained.md`](docs/blocking_explained.md).
