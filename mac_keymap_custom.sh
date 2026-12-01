#!/bin/sh
# Standalone macOS key remaps via hidutil.
#   Right Command -> F18 (bind F18 to "Select next source in Input menu" for Korean/English)
#   Caps Lock     -> Left Control
# on:  apply now, at every login, and to every keyboard connected later (a per-user LaunchAgent re-applies
#      the remaps within 2 s when a keyboard lacks them: reconnects, sleep, new devices); ^Space off, F18 = next source
# off: remove the LaunchAgent, clear the remaps and restore the macOS default shortcuts
set -eu

mapping='{"UserKeyMapping":[{"HIDKeyboardModifierMappingSrc":0x7000000E7,"HIDKeyboardModifierMappingDst":0x70000006D},{"HIDKeyboardModifierMappingSrc":0x700000039,"HIDKeyboardModifierMappingDst":0x7000000E0}]}'
keyboards='{"PrimaryUsagePage":1,"PrimaryUsage":6}'
label=com.sunwook.keymap
plist="$HOME/Library/LaunchAgents/$label.plist"
domain="gui/$(id -u)"

# Shortcut 60 "Select the previous input source", 61 "Select next source in Input menu".
# Values go in as an XML plist so the parameters are integers: macOS ignores a shortcut whose
# parameters are strings, which is what the old-style "(65535, 79, 8388608)" syntax stores.
hotkey() { # id enabled(true|false) ascii keycode modifiers
  defaults write com.apple.symbolichotkeys AppleSymbolicHotKeys -dict-add "$1" \
    "<dict><key>enabled</key><$2/><key>value</key><dict><key>parameters</key><array><integer>$3</integer><integer>$4</integer><integer>$5</integer></array><key>type</key><string>standard</string></dict></dict>"
}
set_input_shortcuts() { # enabled60 ascii key mods  enabled61 ascii key mods
  hotkey 60 "$1" "$2" "$3" "$4"
  hotkey 61 "$5" "$6" "$7" "$8"
  /System/Library/PrivateFrameworks/SystemAdministration.framework/Resources/activateSettings -u
}

case "${1:-}" in
on)
  mkdir -p "$(dirname "$plist")"
  cat >"$plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key>
  <array><string>/bin/sh</string><string>-c</string><string>while :; do
    m=\$(/usr/bin/hidutil property --matching '$keyboards' --get UserKeyMapping)
    # Every keyboard maps Right Command (0x7000000E7 = 30064771303); one that does not gets the remaps.
    if [ \$(echo "\$m" | /usr/bin/grep -c UserKeyMapping) != \$(echo "\$m" | /usr/bin/grep -c 30064771303) ]; then
      /usr/bin/hidutil property --matching '$keyboards' --set '$mapping' &gt;/dev/null
    fi
    sleep 2
  done</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ProcessType</key><string>Background</string>
</dict>
</plist>
PLIST
  launchctl bootout "$domain/$label" 2>/dev/null || true
  launchctl bootstrap "$domain" "$plist"
  hidutil property --set "$mapping" >/dev/null
  # ^Space off; F18 (key code 79, fn flag) = next source.
  set_input_shortcuts false 32 49 262144 true 65535 79 8388608
  echo "Keymap on"
  ;;
off)
  launchctl bootout "$domain/$label" 2>/dev/null || true
  rm -f "$plist"
  hidutil property --set '{"UserKeyMapping":[]}' >/dev/null
  # macOS defaults: ^Space = previous source, ^⌥Space = next source.
  set_input_shortcuts true 32 49 262144 true 32 49 786432
  echo "Keymap off"
  ;;
*)
  echo "Usage: ${0##*/} on|off" >&2
  exit 1
  ;;
esac
