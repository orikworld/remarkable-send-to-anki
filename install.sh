#!/bin/bash
# Run from the computer using a trusted USB connection.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
state=$HOME/.send-to-anki
mkdir -p "$state"
key=${1:-$state/reader}
if [[ $# == 0 && ! -e $key && ! -e $key.pub ]]; then
    ssh-keygen -q -t ed25519 -N '' -C send-to-anki -f "$key"
fi
[[ -f $key ]]
tmp=$(mktemp -d)
trap 'rm -f "$tmp/reader.pub"; rmdir "$tmp"' EXIT
ssh-keygen -y -P '' -f "$key" | awk '{print $1,$2}' > "$tmp/reader.pub"
grep -Eq '^ssh-ed25519 [a-zA-Z0-9+/]{68}$' "$tmp/reader.pub"
export COPYFILE_DISABLE=1
tar -cf - -C remarkable send-to-anki.qmd anki.png read-queue.sh reader-service.sh install-tablet.sh \
    -C "$tmp" reader.pub |
    ssh -T -oStrictHostKeyChecking=yes root@10.11.99.1 '
        set -e
        umask 077
        cd "$(mktemp -d /tmp/anki.XXXXXX)"
        tar -xf -
        bash install-tablet.sh
        rm -f send-to-anki.qmd anki.png read-queue.sh reader-service.sh install-tablet.sh reader.pub
        rmdir "$PWD"
    '
echo "Installed. Close documents and restart mods in reManager."
