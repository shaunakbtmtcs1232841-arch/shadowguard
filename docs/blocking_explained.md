# DNS blocking explained

When a computer opens a website, it first asks DNS for the address associated
with a name such as `example.com`. In this lab, the Ubuntu client sends that
question to the Kali gateway at `192.168.50.1`, where dnsmasq listens.

ShadowGuard's generator creates a dnsmasq rule for each AI domain that is not
approved. A rule looks like this:

```ini
address=/example.ai/0.0.0.0
```

This tells dnsmasq to answer requests for `example.ai` and names below it, such
as `api.example.ai`, with `0.0.0.0`. That address does not lead to the real
website, so the client cannot connect to it using the returned DNS answer.

Approved domains are left out of the generated rules. For other names, dnsmasq
forwards the DNS question to `8.8.8.8` and returns the normal answer to the
client. If a domain list changes, run `python3
blocking/generate_blocklist.py` again and restart dnsmasq to load the new rules.

DNS blocking controls name lookups through this gateway. A device that uses a
different DNS server, a saved address, or a direct IP connection may avoid
these DNS rules, so the lab client must be configured to use the gateway's DNS
service.
