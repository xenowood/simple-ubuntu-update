#!/bin/sh
# Builds build/simple-ubuntu-update_<version>_all.deb. Needs only dpkg-deb.
set -eu
cd "$(dirname "$0")"
name=simple-ubuntu-update
version=$(sed -n 's/^Version: //p' packaging/control)
code=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/simple_ubuntu_update_core.py)
[ "$version" = "$code" ] || { echo "Version mismatch: control $version, code $code" >&2; exit 1; }
root=build/root
rm -rf build
umask 022
install -Dm644 packaging/control "$root/DEBIAN/control"
install -Dm755 bin/$name "$root/usr/bin/$name"
install -Dm644 -t "$root/usr/share/$name" src/*.py
install -Dm644 -t "$root/usr/share/applications" data/*.desktop
install -Dm644 -t "$root/usr/share/icons/hicolor/scalable/apps" data/$name.svg
install -Dm644 packaging/copyright "$root/usr/share/doc/$name/copyright"
dpkg-deb --root-owner-group --build "$root" "build/${name}_${version}_all.deb"
