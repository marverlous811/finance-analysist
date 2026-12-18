#!/bin/sh
# Install the worker bridge rules on a Docker host using the iptables backend.
set -eu

iptables -w -S DOCKER-USER >/dev/null
for chain in DW-HTTPS DW-HOST; do
  if ! iptables -w -S "$chain" >/dev/null 2>&1; then
    iptables -w -N "$chain"
  fi
done

iptables-restore -w --noflush <<'RULES'
*filter
-F DW-HTTPS
-A DW-HTTPS -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
-A DW-HTTPS -d 0.0.0.0/8 -j DROP
-A DW-HTTPS -d 10.0.0.0/8 -j DROP
-A DW-HTTPS -d 100.64.0.0/10 -j DROP
-A DW-HTTPS -d 127.0.0.0/8 -j DROP
-A DW-HTTPS -d 169.254.0.0/16 -j DROP
-A DW-HTTPS -d 172.16.0.0/12 -j DROP
-A DW-HTTPS -d 192.0.0.0/24 -j DROP
-A DW-HTTPS -d 192.0.2.0/24 -j DROP
-A DW-HTTPS -d 192.88.99.0/24 -j DROP
-A DW-HTTPS -d 192.168.0.0/16 -j DROP
-A DW-HTTPS -d 198.18.0.0/15 -j DROP
-A DW-HTTPS -d 198.51.100.0/24 -j DROP
-A DW-HTTPS -d 203.0.113.0/24 -j DROP
-A DW-HTTPS -d 224.0.0.0/3 -j DROP
-A DW-HTTPS -p tcp --dport 443 -j RETURN
-A DW-HTTPS -j DROP
-F DW-HOST
-A DW-HOST -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
-A DW-HOST -j DROP
COMMIT
RULES

if ! iptables -w -C DOCKER-USER -i dw-egress -j DW-HTTPS 2>/dev/null; then
  iptables -w -I DOCKER-USER 1 -i dw-egress -j DW-HTTPS
fi
for bridge in dw-egress dw-ingress; do
  if ! iptables -w -C INPUT -i "$bridge" -j DW-HOST 2>/dev/null; then
    iptables -w -I INPUT 1 -i "$bridge" -j DW-HOST
  fi
done
