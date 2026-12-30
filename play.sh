#!/bin/sh
# Starts the game on macOS and Linux.  The first time, give it your own GBA file:  sh play.sh "/path/to/Sangokushi (Japan).gba"
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd) || exit 1
for python in python3 python3.15 python3.14 python3.13 python3.12 python3.11; do
    if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1; then
        exec "$python" "$here/play.py" "$@"
    fi
done
cat "$here/game/texts/no_python.txt"
exit 2
