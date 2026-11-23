#!/bin/sh
# Permit only the LAN clients to reach the prompt API on the gateway.
sudo iptables -A INPUT -i eth1 -s 192.168.50.0/24 -p tcp --dport 5000 -j ACCEPT

# Save the rule across reboots (install netfilter-persistent first if needed):
# sudo netfilter-persistent save
