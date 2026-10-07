# Ubuntu client static network setup

The Ubuntu client uses a static address so it stays on the lab LAN and sends
traffic through the Kali gateway. This is an example Netplan file named
`01-shadowguard.yaml`. Confirm the interface name with `ip link` and replace
`ens33` if the VM uses another name.

```yaml
network:
  version: 2
  ethernets:
    ens33:
      dhcp4: false
      addresses:
        - 192.168.50.10/24
      routes:
        - to: default
          via: 192.168.50.1
      nameservers:
        addresses:
          - 192.168.50.1
```

Place it at `/etc/netplan/01-shadowguard.yaml` and apply on the Ubuntu client
with `sudo netplan apply`. The static address and route put it on
`192.168.50.0/24` and send internet traffic through Kali. The DNS address
`192.168.50.1` sends queries to the gateway's dnsmasq service.

The installer's DHCP configuration can disconnect the client because this
isolated lab LAN may not have a DHCP service to assign the expected address,
gateway, and DNS server. If DHCP supplies settings from another network, its
gateway or DNS server may be unreachable on `shadownet`. Static settings avoid
depending on a DHCP lease.
