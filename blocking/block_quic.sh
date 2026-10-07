#!/bin/sh
# Drop forwarded QUIC/HTTP3 traffic from LAN clients.
# Browsers fall back to TCP/TLS, whose ClientHello SNI ShadowGuard can inspect.
# Run on the Kali gateway after reviewing the interface and firewall policy.
iptables -A FORWARD -i eth1 -p udp --dport 443 -j DROP
