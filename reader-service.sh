#!/bin/bash
# Executed by XOVI at each mod startup. Only volatile systemd files are generated.
set -euo pipefail
base=/home/root/.local/lib/send-to-anki
units=/run/systemd/system
sockets=(send-to-anki-usb.socket send-to-anki-wifi.socket)
if [[ ${1:-} == stop ]]; then
    systemctl stop "${sockets[@]}" || true
    rm -f "$units"/send-to-anki-{usb,wifi}{.socket,@.service}
    systemctl daemon-reload
    exit 0
fi
[[ -s $base/auth/authorized_keys && -x $base/read-queue.sh ]]
[[ -f /home/root/xovi/exthome/qt-resource-rebuilder/send-to-anki.qmd ]]
[[ -x /usr/sbin/dropbear && -s /etc/dropbear/dropbear_ed25519_host_key ]]
# Never share a port with the previous system installation.
if [[ -f /usr/lib/systemd/system/companion-anki.socket ]]; then
    systemctl is-active --quiet companion-anki.socket
    systemctl is-active --quiet companion-anki-wifi.socket
    echo "Existing system reader active. Runtime reader will take over after firmware replacement."
    exit 0
fi
mkdir -p "$units"
tmp=$(mktemp -d /run/send-to-anki.XXXXXX)
trap 'rm -f "$tmp"/*.socket "$tmp"/*.service; rmdir "$tmp"' EXIT
for mode in usb wifi; do
    cat > "$tmp/send-to-anki-$mode@.service" <<UNIT
[Unit]
Description=Read a queued Anki selection
[Service]
ExecStart=/usr/sbin/dropbear -i -s -j -k -G root -D $base/auth -r /etc/dropbear/dropbear_ed25519_host_key -c $base/read-queue.sh
StandardInput=socket
StandardOutput=socket
StandardError=journal
NoNewPrivileges=yes
ProtectSystem=strict
PrivateTmp=yes
RuntimeMaxSec=240
UNIT
    {
        echo '[Socket]'
        if [[ $mode == usb ]]; then
            echo 'ListenStream=10.11.99.1:2226'
            echo 'FreeBind=yes'
        else
            echo 'BindToDevice=wlan0'
            echo 'ListenStream=0.0.0.0:2226'
            echo 'ListenStream=[::]:2226'
            echo 'BindIPv6Only=ipv6-only'
        fi
        echo 'ReusePort=yes'
        echo 'Accept=yes'
        echo 'MaxConnections=3'
    } > "$tmp/send-to-anki-$mode.socket"
done
for file in "$tmp"/*; do
    chmod 644 "$file"
    mv "$file" "$units/"
done
systemctl daemon-reload
systemctl start --no-block "${sockets[@]}"
