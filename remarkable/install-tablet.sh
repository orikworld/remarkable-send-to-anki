#!/bin/bash
set -euo pipefail
umask 077
xovi=/home/root/xovi
lib=/home/root/.local/lib/send-to-anki
data=/home/root/.local/share/send-to-anki
mods=$xovi/exthome/qt-resource-rebuilder

check_device() {
    [[ $(tr -d '\000' < /sys/firmware/devicetree/base/model) == 'reMarkable Ferrari' ]]
    grep -Fxq 'IMG_VERSION="3.29.1.0"' /etc/os-release || { echo "Requires Paper Pro OS 3.29.1.0" >&2; exit 1; }
    [[ -x /usr/sbin/dropbear && -s /etc/dropbear/dropbear_ed25519_host_key ]]
    grep -q 'scripts/pre-start/' "$xovi/start"
    [[ -d $mods && -d $xovi/scripts/pre-start && -d $xovi/scripts/pre-stock ]]
}

check_pairing() {
    grep -Eq '^ssh-ed25519 [a-zA-Z0-9+/]{68}$' reader.pub
    [[ $(wc -l < reader.pub) == 1 ]]
    auth="no-port-forwarding,no-agent-forwarding,no-X11-forwarding,no-pty $(cat reader.pub)"
    for key_file in "$lib/auth/authorized_keys" /usr/libexec/companion-anki/authorized_keys; do
        if [[ -f $key_file ]] && ! grep -Fq "$(cat reader.pub)" "$key_file"; then
            echo "Different reader already paired. Use the original reader key." >&2
            exit 1
        fi
    done
}

install_files() {
    mkdir -p "$lib/auth" "$data/queue"
    chmod 700 "$lib" "$lib/auth" "$data/queue"
    printf '%s\n' "$auth" > "$lib/auth/authorized_keys"
    cp read-queue.sh reader-service.sh "$lib/"
    chmod 700 "$lib/read-queue.sh" "$lib/reader-service.sh"
    cp anki.png "$data/"
    cp send-to-anki.qmd "$mods/"
}

install_hooks() {
    for phase in pre-start pre-stock; do
        hook=$xovi/scripts/$phase/send-to-anki.sh
        action=start
        if [[ $phase == pre-stock ]]; then action=stop; fi
        printf '#!/bin/sh\n/bin/bash %s/reader-service.sh %s || logger -t send-to-anki "Reader %s failed" || true\n' "$lib" "$action" "$action" > "$hook"
        chmod 700 "$hook"
    done
}

check_device
check_pairing
install_files
install_hooks
"$lib/reader-service.sh"
