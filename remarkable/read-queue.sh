#!/bin/bash
# Forced SSH command for a dedicated, read-only Paper Pro key.
set -euo pipefail
export PATH=/usr/bin:/bin LC_ALL=C
queue=/home/root/.local/share/send-to-anki/queue
library=/home/root/.local/share/remarkable/xochitl
request=${SSH_ORIGINAL_COMMAND:-${1:-}}
request=${request#"/bin/bash /home/root/.local/lib/send-to-anki/read-queue.sh "}
cd "$queue"
[[ $(pwd -P) == "$queue" ]]
if [[ $request == list ]]; then
    for name in *.json; do
        if [[ $name =~ ^[0-9]+-[0-9]+\.json$ && -f $name && ! -L $name ]]; then printf '%s\n' "$name"; fi
    done
    exit 0
fi
[[ $request =~ ^(entry|pdf|content):([0-9]+-[0-9]+\.json)$ ]] || exit 64
part=${BASH_REMATCH[1]}
name=${BASH_REMATCH[2]}
[[ -f $name && ! -L $name ]]
if [[ $part == entry ]]; then exec cat "$name"; fi
# JSON.stringify emits version, serial or text kind, and doc first. Never accept a path from the client.
IFS= read -r -n 128 prefix < "$name" || [[ -n $prefix ]]
pattern='^\{"version":1,("serial":[0-9]+|"kind":"text"),"doc":"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",'
[[ $prefix =~ $pattern ]] || exit 65
file="$library/${BASH_REMATCH[2]}.$part"
[[ -f $file && ! -L $file && $(readlink -f "$file") == "$file" ]]
exec cat "$file"
