# DNS blocking explained

When a computer opens a website, it asks DNS for the address associated with
the name. In this lab, the Ubuntu client sends that question to the Kali
gateway at `192.168.50.1`, where dnsmasq listens.

ShadowGuard's generator creates a dnsmasq rule for each unapproved AI domain.
For example:

```ini
address=/example.ai/0.0.0.0
address=/example.ai/::
```

These rules apply to the domain and its subdomains. The IPv4 sink address
blocks A lookups, and the IPv6 sink address blocks AAAA lookups. Approved
domains are omitted; other DNS queries are forwarded to `8.8.8.8`.

The supplied dnsmasq settings map `use-application-dns.net`, Firefox's DoH
canary domain, to no address. Firefox uses that signal to avoid enabling
built-in DNS over HTTPS on a network that indicates it should not be used.
This cooperative signal encourages Firefox to use gateway DNS; it does not
block every browser or encrypted DNS client.

Browsers may send HTTPS over QUIC using UDP port 443. ShadowGuard's detector
inspects TCP TLS Client Hello packets, so `blocking/block_quic.sh` drops
forwarded UDP 443 traffic arriving from `eth1`. Browsers then fall back to
TCP/TLS, whose SNI the detector can inspect. Review and apply the firewall
rule on the Kali gateway.

DNS blocking controls lookups through this gateway. A device using another DNS
server, a saved address, or a direct IP connection may avoid these DNS rules,
so configure the lab client to use the gateway's DNS service.
