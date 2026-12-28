#!/bin/sh
# Genera il pacchetto di NyxCrop senza privilegi di amministratore.
set -eu
umask 022
CDPATH= cd -- "$(dirname -- "$0")"

versione=$(awk '$1 == "Version:" { print $2; exit }' packaging/control)
dpkg --validate-version "$versione"
python3 -B -c 'from pathlib import Path
file = Path("nyxcrop.py")
compile(file.read_bytes(), str(file), "exec")'

tmp=$(mktemp -d /tmp/nyxcrop.XXXXXXXXXX)
trap 'rm -rf -- "${tmp:?}"' EXIT
trap 'exit 1' HUP INT TERM

radice="$tmp/pacchetto"
install -Dm644 packaging/control "$radice/DEBIAN/control"
install -Dm755 nyxcrop.py "$radice/usr/bin/nyxcrop"
install -Dm644 README.md "$radice/usr/share/doc/nyxcrop/README.md"
install -Dm644 packaging/nyxcrop.desktop "$radice/usr/share/applications/nyxcrop.desktop"

destinazione="dist/nyxcrop_${versione}_all.deb"
mkdir -p dist
dpkg-deb --build --root-owner-group "$radice" "$tmp/nyxcrop.deb"
mv -f -- "$tmp/nyxcrop.deb" "$destinazione"
printf 'Pacchetto creato in %s\n' "$destinazione"
