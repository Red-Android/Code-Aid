#!/bin/bash
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
arch="$(uname -m)"
case "$arch" in
  x86_64) deb_arch="amd64" ;;
  aarch64|arm64) deb_arch="arm64" ;;
  *) deb_arch="$arch" ;;
esac

version="$(sed -n 's/^version = "\(.*\)"/\1/p' "$root/pyproject.toml" | head -n1)"
version="${version:-0.1.0}"
tar_name="codeaid-${version}-linux-${arch}"
deb_name="codeaid_${version}_${deb_arch}.deb"
bundle_name="codeaid-${version}-linux-${arch}-bundle"
dist_dir="$root/dist"
tar_stage="$dist_dir/$tar_name"
deb_stage="$dist_dir/.deb-stage-${deb_arch}"
bundle_stage="$dist_dir/$bundle_name"

if [[ "${SKIP_TESTS:-0}" != "1" ]]; then
  "$root/bin/test"
else
  "$root/bin/build"
fi

rm -rf "$tar_stage" "$deb_stage" "$bundle_stage"
mkdir -p "$tar_stage/share/applications" "$tar_stage/share/icons/hicolor/scalable/apps"

cp "$root/build/codeaid" "$tar_stage/codeaid"
chmod 755 "$tar_stage/codeaid"
cp "$root/share/codeaid.desktop" "$tar_stage/share/applications/codeaid.desktop"
cp "$root/share/codeaid.svg" "$tar_stage/share/icons/hicolor/scalable/apps/codeaid.svg"
cp "$root/README.md" "$tar_stage/README.md"
cp "$root/LICENSE" "$tar_stage/LICENSE"

cat >"$tar_stage/install.sh" <<'EOF'
#!/bin/bash
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
prefix="${1:-$HOME/.local}"

install -Dm755 "$here/codeaid" "$prefix/bin/codeaid"
install -Dm644 "$here/share/applications/codeaid.desktop" "$prefix/share/applications/codeaid.desktop"
install -Dm644 "$here/share/icons/hicolor/scalable/apps/codeaid.svg" "$prefix/share/icons/hicolor/scalable/apps/codeaid.svg"
install -Dm644 "$here/LICENSE" "$prefix/share/licenses/codeaid/LICENSE"

echo "Installed CodeAid to $prefix/bin/codeaid"
EOF
chmod 755 "$tar_stage/install.sh"

# Standalone binary + .tar.gz archive
cp "$tar_stage/codeaid" "$dist_dir/codeaid-linux-${arch}"
tar --sort=name --owner=0 --group=0 --numeric-owner -C "$dist_dir" -czf "$dist_dir/${tar_name}.tar.gz" "$tar_name"

# Build .deb package (via dpkg-deb when available, otherwise standard ar + tar)
mkdir -p "$deb_stage/DEBIAN" \
  "$deb_stage/usr/bin" \
  "$deb_stage/usr/share/applications" \
  "$deb_stage/usr/share/icons/hicolor/scalable/apps" \
  "$deb_stage/usr/share/licenses/codeaid"

install -m755 "$root/build/codeaid" "$deb_stage/usr/bin/codeaid"
install -m644 "$root/share/codeaid.desktop" "$deb_stage/usr/share/applications/codeaid.desktop"
install -m644 "$root/share/codeaid.svg" "$deb_stage/usr/share/icons/hicolor/scalable/apps/codeaid.svg"
install -m644 "$root/LICENSE" "$deb_stage/usr/share/licenses/codeaid/LICENSE"

installed_kb="$(du -sk "$deb_stage/usr" | awk '{print $1}')"
cat >"$deb_stage/DEBIAN/control" <<EOF
Package: codeaid
Version: ${version}
Section: devel
Priority: optional
Architecture: ${deb_arch}
Maintainer: Red-Android <animeshrrt@gmail.com>
Installed-Size: ${installed_kb}
Depends: libc6, libstdc++6, libqt6core6t64 | libqt6core6, libqt6gui6, libqt6network6, libqt6qml6, libqt6quick6, libqt6quickcontrols2-6, libqt6dbus6, libqt6svg6, qml6-module-qtquick, qml6-module-qtquick-controls, qml6-module-qtquick-layouts, qml6-module-qtquick-templates, python3 (>= 3.11), xdg-desktop-portal
Description: Zero-token AST segmenter, AI slop detector, and surgical Python debugger
 CodeAid splits Python repositories into atomic AST segments locally using zero
 LLM tokens, scores AI slop and bug risk, optionally boosts failing test lines,
 and packs minimal surgical debug prompts for offline or Nebius diagnosis.
EOF

if command -v dpkg-deb >/dev/null 2>&1; then
  dpkg-deb --build --root-owner-group "$deb_stage" "$dist_dir/$deb_name"
else
  deb_work="$dist_dir/.deb-ar-${deb_arch}"
  rm -rf "$deb_work"
  mkdir -p "$deb_work"
  printf '2.0\n' >"$deb_work/debian-binary"
  tar --sort=name --owner=0 --group=0 --numeric-owner -C "$deb_stage/DEBIAN" -czf "$deb_work/control.tar.gz" .
  tar --sort=name --owner=0 --group=0 --numeric-owner -C "$deb_stage" -czf "$deb_work/data.tar.gz" ./usr
  rm -f "$dist_dir/$deb_name"
  ar rcD "$dist_dir/$deb_name" "$deb_work/debian-binary" "$deb_work/control.tar.gz" "$deb_work/data.tar.gz"
  rm -rf "$deb_work"
fi
rm -rf "$deb_stage"

# Combined published bundle containing both .deb and .tar.gz versions + standalone binary
mkdir -p "$bundle_stage"
cp "$dist_dir/$deb_name" "$bundle_stage/$deb_name"
cp "$dist_dir/${tar_name}.tar.gz" "$bundle_stage/${tar_name}.tar.gz"
cp "$dist_dir/codeaid-linux-${arch}" "$bundle_stage/codeaid-linux-${arch}"
cp "$root/README.md" "$bundle_stage/README.md"
cp "$root/LICENSE" "$bundle_stage/LICENSE"
(
  cd "$bundle_stage"
  sha256sum "$deb_name" "${tar_name}.tar.gz" "codeaid-linux-${arch}" > SHA256SUMS
)
tar --sort=name --owner=0 --group=0 --numeric-owner -C "$dist_dir" -czf "$dist_dir/${bundle_name}.tar.gz" "$bundle_name"

(
  cd "$dist_dir"
  sha256sum "$deb_name" "${tar_name}.tar.gz" "${bundle_name}.tar.gz" "codeaid-linux-${arch}" > "${bundle_name}.sha256"
)

echo "Built Linux release artifacts in $dist_dir:"
ls -lh "$dist_dir/$deb_name" "$dist_dir/${tar_name}.tar.gz" "$dist_dir/${bundle_name}.tar.gz" "$dist_dir/codeaid-linux-${arch}"
