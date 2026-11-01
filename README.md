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
each other AI domain and its subdomains resolve to `0.0.0.0` for IPv4 and `::`
for IPv6, blocking A and AAAA lookups.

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

4. Copy `blocking/dnsmasq-shadowguard.conf` to
   `/etc/dnsmasq.d/shadowguard.conf`. Set its commented `conf-file` value to
   the absolute project path to load the generated blocklist:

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

The supplied settings include Firefox's `use-application-dns.net` DoH canary,
which signals Firefox not to enable built-in DoH and encourages it to use the
gateway resolver. This is a cooperative signal, not a universal encrypted DNS
block. See [`docs/blocking_explained.md`](docs/blocking_explained.md).

### Block QUIC

QUIC uses UDP port 443, where this detector cannot inspect TCP TLS SNI. Review
and run `blocking/block_quic.sh` on the Kali gateway to drop forwarded UDP 443
traffic arriving from `eth1`. Browsers then fall back to TCP/TLS, whose SNI the
detector can inspect. The Ubuntu static network setup is documented in
[`docs/client_network_setup.md`](docs/client_network_setup.md).

## Firefox Prompt Guard extension

The `extension/` folder contains the ShadowGuard Prompt Guard Firefox
extension. It checks prompts on Claude and Anthropic pages for sensitive
keywords and common credential or personal-data patterns, then blocks matching
Enter, send-button, and paste actions. The extension keeps a local count of
blocked attempts. See [`docs/extension_explained.md`](docs/extension_explained.md)
for a simple explanation of its operation and limits.

To load it in Firefox for testing:

1. Open `about:debugging` in Firefox.
2. Select **This Firefox**, then **Load Temporary Add-on…**.
3. Choose `extension/manifest.json` from this project.
4. Open `claude.ai` or an `anthropic.com` page. Click the extension icon to
   see its status, blocked-prompt count, and checked categories.

Temporary add-ons are removed when Firefox restarts; load the manifest again
to continue testing. The approved-site list is in `extension/rules.js`.
