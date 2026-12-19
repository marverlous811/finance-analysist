#!/bin/sh
# Install narrow worker egress rules on a Docker host using the iptables backend.
# Optional arguments are trusted IPv4 resolver addresses, overriding host discovery.
set -eu

read_resolvers() {
  [ -r "$1" ] || return 0
  awk '$1 == "nameserver" && $2 ~ /^[0-9.]+$/ && $2 !~ /^127\./ { print $2 }' "$1"
}

if [ "$#" -eq 0 ]; then
  detected=$(read_resolvers /etc/resolv.conf)
  if [ -z "$detected" ]; then
    detected=$(read_resolvers /run/systemd/resolve/resolv.conf)
  fi
  # shellcheck disable=SC2086 # one validated numeric address per word
  set -- $detected
fi
if [ "$#" -eq 0 ]; then
  echo "No upstream IPv4 DNS resolver found; pass trusted resolver IPs explicitly." >&2
  exit 1
fi

resolvers=
for address in "$@"; do
  resolver=$(printf '%s\n' "$address" | awk -F. '
    NF != 4 || NR != 1 { invalid = 1; exit 1 }
    { for (i=1; i<=4; i++) if ($i !~ /^[0-9]+$/ || length($i) > 3 || $i > 255) { invalid = 1; exit 1 } }
    $1 == 0 || $1 == 127 || $1 >= 224 { invalid = 1; exit 1 }
    { normalized = sprintf("%d.%d.%d.%d", $1,$2,$3,$4) }
    END { if (!invalid && NR == 1) print normalized; else exit 1 }
  ') || {
    echo "Invalid resolver IPv4 address: $address" >&2; exit 1
  }
  resolvers="$resolvers $resolver"
done

dns_rules() {
  for resolver in $resolvers; do
    printf -- '-A %s -d %s/32 -p udp --dport 53 -j %s\n' "$1" "$resolver" "$2"
    printf -- '-A %s -d %s/32 -p tcp --dport 53 -j %s\n' "$1" "$resolver" "$2"
  done
}

iptables -w -S DOCKER-USER >/dev/null
for chain in DW-HTTPS DW-HOST; do
  if ! iptables -w -S "$chain" >/dev/null 2>&1; then
    iptables -w -N "$chain"
  fi
done

{
  cat <<'RULES'
*filter
-F DW-HTTPS
-A DW-HTTPS -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
RULES
  dns_rules DW-HTTPS RETURN
  cat <<'RULES'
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
RULES
  dns_rules DW-HOST ACCEPT
  cat <<'RULES'
-A DW-HOST -j DROP
COMMIT
RULES
} | iptables-restore -w --noflush

if ! iptables -w -C DOCKER-USER -i dw-egress -j DW-HTTPS 2>/dev/null; then
  iptables -w -I DOCKER-USER 1 -i dw-egress -j DW-HTTPS
fi
for bridge in dw-egress dw-ingress; do
  if ! iptables -w -C INPUT -i "$bridge" -j DW-HOST 2>/dev/null; then
    iptables -w -I INPUT 1 -i "$bridge" -j DW-HOST
  fi
done
