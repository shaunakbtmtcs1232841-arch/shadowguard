#!/bin/bash
# Start the ShadowGuard gateway: check the lab setup, then run the prompt API.
# Usage (on Kali, from anywhere):  sudo bash ~/shadowguard/scripts/start_gateway.sh
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY="/home/kali/sg-venv/bin/python"
ok()   { echo "  [ OK ] $1"; }
fail() { echo "  [FAIL] $1"; FAILED=1; }

echo "ShadowGuard gateway checks"
[ "$(sysctl -n net.ipv4.ip_forward)" = "1" ] && ok "IP forwarding on" || fail "IP forwarding off (sysctl -w net.ipv4.ip_forward=1)"
ip -4 addr show eth1 | grep -q "192.168.50.1/" && ok "eth1 has 192.168.50.1" || fail "eth1 has no 192.168.50.1"
iptables -t nat -S POSTROUTING | grep -q MASQUERADE && ok "NAT masquerade rule present" || fail "NAT rule missing (iptables -t nat -A POSTROUTING -o eth0 -j MASQUERADE)"
systemctl is-active --quiet dnsmasq && ok "dnsmasq running (AI sinkhole)" || fail "dnsmasq not running (systemctl restart dnsmasq)"
sh "$REPO/blocking/allow_api.sh" && ok "firewall allows API port 5000 from 192.168.50.0/24"
systemctl is-active --quiet ollama && ok "ollama running" || fail "ollama not running (systemctl start ollama)"
[ -x "$PY" ] && ok "Python venv found" || fail "venv missing at $PY"

if [ -n "$FAILED" ]; then
  echo "Some checks failed - fix them above, then run this script again."
  exit 1
fi
echo "Starting API (warm-up takes up to ~20 s on the first run after boot)..."
cd "$REPO" && exec "$PY" api/server.py
