#!/bin/bash
set -euo pipefail
umask 077
x=/home/root/xovi
lib=/home/root/.local/lib/send-to-anki
data=/home/root/.local/share/send-to-anki
mods=$x/exthome/qt-resource-rebuilder
[[ $(tr -d '\000' < /sys/firmware/devicetree/base/model) == 'reMarkable Ferrari' ]]
grep -Fxq 'IMG_VERSION="3.29.1.0"' /etc/os-release || { echo "Requires Paper Pro OS 3.29.1.0" >&2; exit 1; }
[[ -x /usr/sbin/dropbear && -s /etc/dropbear/dropbear_ed25519_host_key ]]
grep -q 'scripts/pre-start/' "$x/start"
[[ -d $mods && -d $x/scripts/pre-start && -d $x/scripts/pre-stock ]]
grep -Eq '^ssh-ed25519 [a-zA-Z0-9+/]{68}$' reader.pub
[[ $(wc -l < reader.pub) == 1 ]]
auth="no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $(cat reader.pub)"
for f in "$lib/auth/authorized_keys" /usr/libexec/companion-anki/authorized_keys; do
    if [[ -f $f ]] && ! grep -Fq "$(cat reader.pub)" "$f"; then
        echo "Different reader already paired. Use the original reader key." >&2
        exit 1
    fi
done
mkdir -p "$lib/auth" "$data/queue"
chmod 700 "$lib" "$lib/auth" "$data/queue"
printf '%s\n' "$auth" > "$lib/auth/authorized_keys"
cp read-queue.sh reader-service.sh "$lib/"
chmod 700 "$lib/read-queue.sh" "$lib/reader-service.sh"
cp anki.png "$data/"
cp send-to-anki.qmd "$mods/"
for phase in pre-start pre-stock; do
    hook=$x/scripts/$phase/send-to-anki.sh
    action=start
    if [[ $phase == pre-stock ]]; then action=stop; fi
    printf '#!/bin/sh\n/bin/bash %s/reader-service.sh %s || logger -t send-to-anki "Reader %s failed" || true\n' "$lib" "$action" "$action" > "$hook"
    chmod 700 "$hook"
done
"$lib/reader-service.sh"
