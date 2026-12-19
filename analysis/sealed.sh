#!/bin/sh
# Run only the routing worker. No host home, network, credentials or writable mounts.
set -eu
NET="$(readlink /proc/self/ns/net)"
exec bwrap --unshare-all --die-with-parent --new-session --clearenv \
  --ro-bind /usr/lib /usr/lib --ro-bind /usr/lib64 /usr/lib64 \
  --ro-bind "$(readlink -f /usr/bin/python3)" /python3 \
  --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --dev /dev --proc /proc --tmpfs /tmp --chdir /tmp \
  --ro-bind "$PWD/lane.py" /worker.py --uid 65534 --gid 65534 --cap-drop ALL \
  /python3 -I -S -B /worker.py "$1" "$NET"
