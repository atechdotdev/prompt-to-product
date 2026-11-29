#!/usr/bin/env bash
#
# test_install.sh — drive install.sh end to end against a stand-in release,
# with a throwaway HOME, on the platform it runs on (macOS or Linux):
#
#   1. a good file + SHA256SUMS installs, and the installed app is the file;
#   2. a file whose sha256 differs from SHA256SUMS is refused, nothing installed;
#   3. a file SHA256SUMS does not list is refused;
#   4. macOS: an app whose signature no longer verifies is refused;
#   5. --uninstall removes what 1 installed, and its note names the real
#      folders (no "<app name>" placeholder; ~/.config/acadagent, R1453);
#   6. macOS: a disk image of 0.1.3 or earlier (the app under its earlier
#      bundle id) installs, and one with a foreign id is refused (R1451).
#      On Linux this runs against simulated macOS tools (hdiutil, codesign,
#      ditto, PlistBuddy, uname), so the selection logic is checked here too;
#      the macOS CI job runs it with the real tools.
#
# The stand-in on macOS is a real disk image holding a tiny ad-hoc-signed
# "Prompt2Product.app" (bundle id dev.atech.Prompt2Product); on Linux a shell script
# named like the AppImage. No network, no Claude Code (--no-claude).
# ATECH_INSTALL_SH=<path> runs the cases against another install.sh (sabotage:
# an older one must fail cases 5b and 6).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL="${ATECH_INSTALL_SH:-$(cd "$HERE/../.." && pwd)/install.sh}"
T="$(mktemp -d "${TMPDIR:-/tmp}/atech-install-test.XXXXXX")"
T="$(cd "$T" && pwd -P)"
trap 'rm -rf "$T"' EXIT
export HOME="$T/home"
mkdir -p "$HOME"
unset XDG_DATA_HOME
fails=0
ok()  { echo "  ok    $*"; }
bad() { echo "  FAIL  $*"; fails=$((fails + 1)); }
sum() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$@"; else shasum -a 256 "$@"; fi; }

make_app() {  # make_app <dir> [marker] [name] [bundle id]
  local app="$1/${3:-Prompt2Product}.app" id="${4:-dev.atech.Prompt2Product}"
  mkdir -p "$app/Contents/MacOS"
  cat > "$app/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>$id</string>
  <key>CFBundleName</key><string>${3:-Prompt2Product}</string>
  <key>CFBundleExecutable</key><string>FreeCAD</string>
  <key>CFBundlePackageType</key><string>APPL</string>
</dict></plist>
PLIST
  printf '#!/bin/sh\necho %s\n' "${2:-stand-in}" > "$app/Contents/MacOS/FreeCAD"
  chmod +x "$app/Contents/MacOS/FreeCAD"
  codesign --force --sign - "$app" 2>/dev/null
}

case "$(uname -s)" in
  Darwin)
    ARCH="$(uname -m)"
    NAME="Prompt2Product-9.9.9-macOS-$ARCH.dmg"
    mkdir -p "$T/stage" "$T/rel"
    make_app "$T/stage"
    hdiutil create -quiet -volname "Prompt2Product" -srcfolder "$T/stage" -fs HFS+ -format UDZO "$T/rel/$NAME"
    # A broken one: a file added after signing.
    mkdir -p "$T/stage2"
    make_app "$T/stage2"
    echo extra > "$T/stage2/Prompt2Product.app/Contents/MacOS/added-after-signing"
    hdiutil create -quiet -volname "Prompt2Product" -srcfolder "$T/stage2" -fs HFS+ -format UDZO "$T/rel/broken-$NAME"
    DEST="$T/Applications"
    INSTALLED="$DEST/Prompt2Product.app"
    ;;
  Linux)
    NAME="Prompt2Product-9.9.9-x86_64.AppImage"
    mkdir -p "$T/rel"
    printf '#!/bin/sh\necho stand-in\n' > "$T/rel/$NAME"
    DEST="$T/apps"
    INSTALLED="$DEST/Prompt2Product.AppImage"
    ;;
esac
( cd "$T/rel" && sum "$NAME" > SHA256SUMS )

echo "install.sh, $(uname -s):"
# 1. good
if out="$(bash "$INSTALL" --file "$T/rel/$NAME" --dir "$DEST" --no-claude 2>&1)"; then
  if [[ -e "$INSTALLED" ]]; then ok "installs a verified file"; else bad "reported success, nothing at $INSTALLED"; fi
else
  bad "a good file was refused: $out"
fi
if [[ "$(uname -s)" == Darwin ]]; then
  codesign --verify --deep --strict "$INSTALLED" 2>/dev/null && ok "installed app verifies" || bad "installed app does not verify"
  left=("$DEST"/* "$DEST"/.[!.]*)
  left=("${left[@]/#$DEST\/\*/}"); left=("${left[@]/#$DEST\/.\[\!.\]\*/}")
  [[ "$(printf '%s' "${left[@]}")" == "$INSTALLED" ]] && ok "no staging leftovers" || bad "leftovers in $DEST: ${left[*]}"
else
  grep -q "Exec=" "$HOME/.local/share/applications/dev.atech.Prompt2Product.desktop" && ok "desktop entry written" || bad "no desktop entry"
  [[ -x "$HOME/.local/bin/prompt2product" ]] && ok "launcher command written" || bad "no ~/.local/bin/prompt2product"
fi

# 1b. the app under its previous name and id (Atech Atelier) is replaced
if [[ "$(uname -s)" == Darwin ]]; then
  make_app "$T/dest1b" old "Atech Atelier" dev.atech.Atelier
  if bash "$INSTALL" --file "$T/rel/$NAME" --dir "$T/dest1b" --no-claude >/dev/null 2>&1 \
     && [[ -e "$T/dest1b/Prompt2Product.app" && ! -e "$T/dest1b/Atech Atelier.app" ]]; then
    ok "replaces the app under its previous name"
  else
    bad "the previous name's app was not replaced: $(ls "$T/dest1b")"
  fi
else
  mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.local/share/atech-atelier"
  touch "$HOME/.local/bin/atech-atelier" "$HOME/.local/share/applications/dev.atech.Atelier.desktop" \
        "$HOME/.local/share/atech-atelier/AtechAtelier.AppImage"
  bash "$INSTALL" --file "$T/rel/$NAME" --dir "$DEST" --no-claude >/dev/null 2>&1
  [[ ! -e "$HOME/.local/bin/atech-atelier" && ! -e "$HOME/.local/share/applications/dev.atech.Atelier.desktop" \
     && ! -e "$HOME/.local/share/atech-atelier" ]] \
    && ok "removes the previous name's launcher, menu entry and image" || bad "previous name's files left behind"
fi

# 2. tampered
cp "$T/rel/$NAME" "$T/tampered-$NAME"
printf 'x' >> "$T/tampered-$NAME"
mkdir -p "$T/t2"; mv "$T/tampered-$NAME" "$T/t2/$NAME"; cp "$T/rel/SHA256SUMS" "$T/t2/"
if out="$(bash "$INSTALL" --file "$T/t2/$NAME" --dir "$T/dest2" --no-claude 2>&1)"; then
  bad "a tampered file was installed"
else
  grep -q "checksum mismatch" <<<"$out" && [[ ! -e "$T/dest2" || -z "$(ls -A "$T/dest2")" ]] \
    && ok "refuses a tampered file" || bad "tampered: wrong refusal: $out"
fi

# 3. not listed
mkdir -p "$T/t3"; cp "$T/rel/$NAME" "$T/t3/other-$NAME"; cp "$T/rel/SHA256SUMS" "$T/t3/"
if out="$(bash "$INSTALL" --file "$T/t3/other-$NAME" --dir "$T/dest3" --no-claude 2>&1)"; then
  bad "an unlisted file was installed"
else
  grep -q "does not list" <<<"$out" && ok "refuses a file SHA256SUMS does not list" || bad "unlisted: wrong refusal: $out"
fi

# 4. broken signature (macOS)
if [[ "$(uname -s)" == Darwin ]]; then
  mkdir -p "$T/t4"; cp "$T/rel/broken-$NAME" "$T/t4/$NAME"; ( cd "$T/t4" && sum "$NAME" > SHA256SUMS )
  if out="$(bash "$INSTALL" --file "$T/t4/$NAME" --dir "$T/dest4" --no-claude 2>&1)"; then
    bad "an app with a broken signature was installed"
  else
    grep -q "signature does not verify" <<<"$out" && [[ ! -e "$T/dest4/Prompt2Product.app" ]] \
      && ok "refuses an app whose signature does not verify" || bad "broken signature: wrong refusal: $out"
  fi
fi

# 5. uninstall
if out="$(bash "$INSTALL" --uninstall --dir "$DEST" --yes 2>&1)" && [[ ! -e "$INSTALLED" ]]; then
  ok "uninstalls"
else
  bad "uninstall left $INSTALLED"
fi
# 5b. the note names the real folders (R1453). The patterns leave out the
# leading "~": a quoted word that starts with "~/" is shellcheck SC2088, a
# warning, and CI runs shellcheck -S warning on this file and on install.sh.
uninstall_note_ok() {  # <uninstall output> <the data folder it must name>
  if grep -qF "<app name>" <<<"$1"; then
    bad "the uninstall note still has a placeholder: $1"
  elif grep -qF "/.config/acadagent" <<<"$1" && grep -qF "$2" <<<"$1"; then
    ok "the uninstall note names the data folder and ~/.config/acadagent"
  else
    bad "the uninstall note does not name $2 and ~/.config/acadagent: $1"
  fi
}
if [[ "$(uname -s)" == Darwin ]]; then
  uninstall_note_ok "$out" "/Library/Application Support/Prompt2Product"
else
  uninstall_note_ok "$out" "$HOME/.local/share/Prompt2Product"
fi

# 6. macOS: the disk image of an earlier release (its app has the earlier
# bundle id) installs; a foreign id is refused (R1451).
mac_id_cases() {  # <installer> <command that makes a disk image: <stage dir> <out file>>
  local inst="$1" mkimg="$2" old="AtechAtelier-0.1.3-macOS-arm64.dmg" o
  mkdir -p "$T/m6/old" "$T/m6/foreign" "$T/m6/rel"
  make_app "$T/m6/old" old "Atech Atelier" dev.atech.Atelier
  make_app "$T/m6/foreign" foreign "Prompt2Product" com.example.other
  "$mkimg" "$T/m6/old" "$T/m6/rel/$old"
  "$mkimg" "$T/m6/foreign" "$T/m6/rel/foreign-$old"
  ( cd "$T/m6/rel" && sum "$old" "foreign-$old" > SHA256SUMS )
  if o="$(bash "$inst" --file "$T/m6/rel/$old" --dir "$T/m6/dest" --no-claude 2>&1)" \
     && [[ -e "$T/m6/dest/Atech Atelier.app" ]]; then
    ok "installs a 0.1.3 disk image (earlier bundle id)"
  else
    bad "a 0.1.3 disk image was refused: $o"
  fi
  if o="$(bash "$inst" --file "$T/m6/rel/foreign-$old" --dir "$T/m6/dest-f" --no-claude 2>&1)"; then
    bad "an app with a foreign bundle id was installed"
  else
    grep -q "holds no" <<<"$o" && [[ ! -e "$T/m6/dest-f/Prompt2Product.app" ]] \
      && ok "refuses a disk image whose app has a foreign bundle id" || bad "foreign id: wrong refusal: $o"
  fi
}
if [[ "$(uname -s)" == Darwin ]]; then
  mk_dmg() { hdiutil create -quiet -volname "Prompt2Product" -srcfolder "$1" -fs HFS+ -format UDZO "$2"; }
  if [[ "$(uname -m)" == arm64 ]]; then
    mac_id_cases "$INSTALL" mk_dmg
  else
    echo "  skip  case 6 uses an arm64 file name; this Mac is $(uname -m)"
  fi
else
  # Simulated macOS: a "disk image" is a tar of the stage folder, and the
  # small scripts below stand in for the macOS tools. bundle_id() calls
  # PlistBuddy by its absolute path, so the run uses a copy of the installer
  # with only that path changed.
  S="$T/simbin"; mkdir -p "$S"
  printf '%s\n' '#!/bin/sh' 'case "$1" in -m) echo arm64 ;; *) echo Darwin ;; esac' > "$S/uname"
  printf '%s\n' '#!/bin/sh' '[ "$1" = attach ] || exit 0' \
    'while [ $# -gt 1 ]; do [ "$1" = -mountpoint ] && mnt="$2"; shift; done' \
    'tar -xf "$1" -C "$mnt"' > "$S/hdiutil"
  printf '%s\n' '#!/bin/sh' 'exit 0' > "$S/codesign"
  printf '%s\n' '#!/bin/sh' 'cp -R "$1" "$2"' > "$S/ditto"
  printf '%s\n' '#!/bin/sh' \
    "tr -d '\\n' < \"\$3\" | sed -n 's|.*<key>CFBundleIdentifier</key>[[:space:]]*<string>\\([^<]*\\)</string>.*|\\1|p'" \
    > "$S/PlistBuddy"
  chmod +x "$S"/*
  sed "s|/usr/libexec/PlistBuddy|$S/PlistBuddy|" "$INSTALL" > "$T/install-sim.sh"
  mk_tar() { tar -C "$1" -cf "$2" .; }
  echo "simulated macOS:"
  PATH="$S:$PATH" mac_id_cases "$T/install-sim.sh" mk_tar
fi

if [[ "$fails" -eq 0 ]]; then echo "INSTALL_TESTS_OK"; else echo "INSTALL_TESTS_FAILED ($fails)"; exit 1; fi
