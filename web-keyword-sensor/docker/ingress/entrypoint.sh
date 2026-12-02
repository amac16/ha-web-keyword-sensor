#!/bin/sh
set -eu

ha_ip="$(getent hosts homeassistant | awk 'NR == 1 { print $1 }')"
if [ -z "$ha_ip" ]; then
  echo "Could not resolve Home Assistant on the isolated Docker network" >&2
  exit 1
fi

ha_interface="$(ip -4 route get "$ha_ip" | awk '{ for (i = 1; i <= NF; i++) if ($i == "dev") { print $(i + 1); exit } }')"
if [ -z "$ha_interface" ]; then
  echo "Could not find the isolated route to Home Assistant" >&2
  exit 1
fi

sed "s/__HOME_ASSISTANT_IP__/$ha_ip/g" \
  /etc/nginx/templates/default.conf.template \
  > /etc/nginx/conf.d/default.conf

# The proxy may answer published localhost requests and talk to Home Assistant,
# but it must not originate any other network connections.
iptables -P OUTPUT DROP
iptables -F OUTPUT
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -o "$ha_interface" -d "$ha_ip" -p tcp --dport 8123 -j ACCEPT

exec setpriv \
  --bounding-set=-all \
  --inh-caps=-all \
  --ambient-caps=-all \
  --reuid=101 \
  --regid=101 \
  --clear-groups \
  "$@"
