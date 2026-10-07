"""Watch DNS and TLS traffic for requests to configured AI domains."""

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

# Add the repository root so this script works when launched from elsewhere.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from config import AI_DOMAINS_FILE, APPROVED_DOMAINS_FILE, CAPTURE_INTERFACES  # noqa: E402
from db import log_event  # noqa: E402

# Suppress Scapy TLS parser warnings for cipher suites it does not recognize.
logging.getLogger("scapy").setLevel(logging.ERROR)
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


def load_approved_domains():
    """Load the approved domain list using the same format as the watch list."""
    domains = set()
    with APPROVED_DOMAINS_FILE.open("r", encoding="utf-8") as domain_file:
        for line in domain_file:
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


def handle_packet(packet, known_domains, approved_domains=None, debug=False):
    """Inspect one packet, alert on a matching name, and store the event."""
    source = None
    queried_name = None

    # DNS queries use UDP port 53; responses are excluded by checking qr == 0.
    if UDP in packet and (packet[UDP].sport == 53 or packet[UDP].dport == 53) and DNS in packet:
        dns = packet[DNS]
        question = packet.getlayer(DNSQR)
        if dns.qr == 0 and question is not None:
            raw_name = question.qname
            # DNS names are bytes on the wire; normalize to lowercase text.
            if isinstance(raw_name, bytes):
                queried_name = raw_name.decode("utf-8", errors="ignore")
            else:
                queried_name = str(raw_name)
            queried_name = queried_name.rstrip(".").lower()
            source = "DNS"
            if debug:
                print(f"[DEBUG] DNS name seen: {queried_name}", flush=True)

    # TLS Client Hello packets sent to HTTPS port 443 can expose their SNI name.
    elif TCP in packet and packet[TCP].dport == 443:
        queried_name = extract_sni(packet)
        if queried_name:
            queried_name = queried_name.lower()
            source = "SNI"
            if debug:
                print(f"[DEBUG] SNI name seen: {queried_name}", flush=True)

    if not queried_name:
        return

    domain = matching_domain(queried_name, known_domains)
    if not domain:
        return

    # A configured approved base domain includes all of its subdomains.
    action = "allowed" if matching_domain(domain, approved_domains or set()) else "blocked"

    client_ip = get_client_ip(packet)
    now = time.time()
    alert_key = (client_ip, domain)
    previous_alert = _last_alert.get(alert_key)
    if previous_alert is not None and now - previous_alert < ALERT_COOLDOWN_SECONDS:
        return
    _last_alert[alert_key] = now

    # Show a readable local time to the gateway operator.
    alert_time = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    print(f"[{action.upper()}] {alert_time} | client={client_ip} | domain={domain} | source={source}", flush=True)
    log_event(
        client_ip,
        domain,
        module="detection",
        action=action,
        details=f"source={source}",
        timestamp=alert_time,
    )


def main():
    """Load the watch list and begin sniffing on the configured interface."""
    parser = argparse.ArgumentParser(description="Detect watched DNS and TLS SNI names.")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="print every DNS question name and TLS SNI name that is seen",
    )
    parser.add_argument(
        "--interface",
        default=CAPTURE_INTERFACES[0],
        help=f"network interface to capture on (default: {CAPTURE_INTERFACES[0]})",
    )
    args = parser.parse_args()

    known_domains = load_ai_domains()
    approved_domains = load_approved_domains()
    print(
        f"Monitoring {args.interface} for "
        f"{len(known_domains)} configured AI domains...",
        flush=True,
    )

    # Capture on one interface to retain the real LAN client IP and avoid seeing
    # the same forwarded request again on the NAT interface.
    sniff(
        iface=args.interface,
        filter="udp port 53 or tcp port 443",
        prn=lambda packet: handle_packet(
            packet, known_domains, approved_domains, debug=args.debug
        ),
        store=False,
    )


if __name__ == "__main__":
    main()
