#!/bin/sh
# Permit only the LAN clients to reach the prompt API on the gateway.
# Safe to run many times: the rule is added only if it is missing.
RULE="INPUT -i eth1 -s 192.168.50.0/24 -p tcp --dport 5000 -j ACCEPT"
sudo iptables -C $RULE 2>/dev/null || sudo iptables -I $RULE

# Save the rule across reboots (install netfilter-persistent first if needed):
# sudo netfilter-persistent save
