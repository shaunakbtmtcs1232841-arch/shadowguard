"""Watch DNS and TLS traffic for requests to configured AI domains."""

import sys
import time
from datetime import datetime
from pathlib import Path

# Add the repository root so this script works when launched from elsewhere.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from config import AI_DOMAINS_FILE, INTERFACE  # noqa: E402
from db import log_event  # noqa: E402
from scapy.all import DNS, DNSQR, IP, IPv6, TCP, UDP, sniff  # noqa: E402
from scapy.layers.tls.all import TLSClientHello, TLS_Ext_ServerName  # noqa: E402


ALERT_COOLDOWN_SECONDS = 10
_last_alert = {}


def load_ai_domains():
    """Load one domain per line, skipping blanks and comments."""
    domains = set()
    with AI_DOMAINS_FILE.open("r", encoding="utf-8") as domain_file:
        for line in domain_file:
            # A # starts a comment, so domain lists can explain their entries.
            name = line.split("#", 1)[0].strip().lower().strip(".")
            if name:
                domains.add(name)
    return domains


def matching_domain(name, known_domains):
    """Return the configured domain matching a name, including subdomains."""
    candidate = name.lower().rstrip(".")
    for domain in known_domains:
        # The dot boundary prevents unrelated names like notexample.ai matching.
        if candidate == domain or candidate.endswith("." + domain):
            return domain
    return None


def get_client_ip(packet):
    """Read the sender address whether the packet uses IPv4 or IPv6."""
    if IP in packet:
        return packet[IP].src
    if IPv6 in packet:
        return packet[IPv6].src
    return "unknown"


def extract_sni(packet):
    """Find the server name extension inside a TLS Client Hello, if present."""
    if not packet.haslayer(TLSClientHello):
        return None

    hello = packet[TLSClientHello]
    for extension in hello.ext or []:
        if isinstance(extension, TLS_Ext_ServerName):
            for server_name in extension.servernames or []:
                name = getattr(server_name, "servername", None)
                if name:
                    # Scapy represents the SNI hostname as bytes on the wire.
                    return name.decode("utf-8", errors="ignore").rstrip(".")
    return None


def handle_packet(packet, known_domains):
    """Inspect one packet, alert on a matching name, and store the event."""
    source = None
    queried_name = None

    # DNS questions are in UDP packets sent to port 53; skip DNS answers.
    if UDP in packet and packet[UDP].dport == 53 and DNS in packet:
        dns = packet[DNS]
        if dns.qr == 0 and dns.qdcount and isinstance(dns.qd, DNSQR):
            raw_name = dns.qd.qname
            queried_name = raw_name.decode("utf-8", errors="ignore").rstrip(".")
            source = "DNS"

    # TLS Client Hello packets sent to HTTPS port 443 can expose their SNI name.
    elif TCP in packet and packet[TCP].dport == 443:
        queried_name = extract_sni(packet)
        if queried_name:
            source = "SNI"

    if not queried_name:
        return

    domain = matching_domain(queried_name, known_domains)
    if not domain:
        return

    client_ip = get_client_ip(packet)
    now = time.time()
    alert_key = (client_ip, domain)
    previous_alert = _last_alert.get(alert_key)
    if previous_alert is not None and now - previous_alert < ALERT_COOLDOWN_SECONDS:
        return
    _last_alert[alert_key] = now

    # Show a readable local time to the gateway operator.
    alert_time = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    print(f"[ALERT] {alert_time} | client={client_ip} | domain={domain} | source={source}", flush=True)
    log_event(client_ip, domain, source, module="detection", timestamp=alert_time)


def main():
    """Load the watch list and begin sniffing on the configured interface."""
    known_domains = load_ai_domains()
    print(f"Monitoring {INTERFACE} for {len(known_domains)} configured AI domains...", flush=True)

    # A capture filter limits work to DNS questions and outbound HTTPS traffic.
    sniff(
        iface=INTERFACE,
        filter="udp dst port 53 or tcp dst port 443",
        prn=lambda packet: handle_packet(packet, known_domains),
        store=False,
    )


if __name__ == "__main__":
    main()
