#!/usr/bin/env bash

set -euo pipefail

CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURDIR/source/dotfiles_options.sh"
parse_dotfiles_options stow "$@"
TARGET="${STOW_TARGET:-$HOME}"
BACKUP_DIR="${STOW_BACKUP_DIR:-$TARGET/.backup_dotfiles/$(date +%Y%m%d%H%M%S)}"
STOW_ARGS=(--no-folding)

if [[ "${EUID:-$(id -u)}" -eq 0 && -z "${STOW_TARGET:-}" ]]; then
  echo "Do not run this script with sudo unless STOW_TARGET is set explicitly." >&2
  exit 1
fi

cd "$CURDIR"

echo "Stowing dotfiles into $TARGET"

function backup_conflicts {
  local folder="$1"
  local path relative target_path backup_path remaining prefix

  while IFS= read -r path; do
    [[ -e "$path" || -L "$path" ]] || continue
    relative="${path#"$folder"/}"
    remaining="$relative"
    prefix=""
    # Back up foreign directory links themselves, never files through those links.
    while [[ "$remaining" == */* ]]; do
      prefix="${prefix:+$prefix/}${remaining%%/*}"
      remaining="${remaining#*/}"
      target_path="$TARGET/$prefix"
      if [[ -L "$target_path" || (-e "$target_path" && ! -d "$target_path") ]]; then
        [[ -L "$target_path" && "$target_path" -ef "$CURDIR/$folder/$prefix" ]] && continue 2
        backup_path="$BACKUP_DIR/$prefix"
        mkdir -p "$(dirname "$backup_path")"
        echo "Backing up existing $target_path -> $backup_path"
        mv "$target_path" "$backup_path"
        continue 2
      fi
    done
    target_path="$TARGET/$relative"

    if [[ -e "$target_path" || -L "$target_path" ]]; then
      # Stow owns only relative links; an absolute link to the same file still conflicts.
      [[ -L "$target_path" && "$target_path" -ef "$CURDIR/$path" && "$(readlink "$target_path")" != /* ]] && continue
      backup_path="$BACKUP_DIR/$relative"
      mkdir -p "$(dirname "$backup_path")"
      echo "Backing up existing $target_path -> $backup_path"
      mv "$target_path" "$backup_path"
    fi
  done < <(git ls-files --cached --others --exclude-standard "$folder")
}

# Back up whatever stow itself still reports as a conflict, such as files the
# checkout ignores or links that stow sees as foreign.
function backup_stow_conflicts {
  local folder="$1" relative backup_path
  { stow "${STOW_ARGS[@]}" -n -R -t "$TARGET" "$folder" 2>&1 || true; } | sed -n -E \
    -e 's/^  \* existing target is (not owned by stow|neither a link nor a directory): (.*)$/\2/p' \
    -e 's/^  \* existing target is stowed to a different package: (.*) => .*$/\1/p' \
    -e 's/^  \* cannot stow .* over existing (non-)?directory target (.*)$/\2/p' \
    -e 's/^  \* cannot stow .* over existing target (.*) since neither a link nor a directory.*$/\1/p' |
    while IFS= read -r relative; do
      [[ -e "$TARGET/$relative" || -L "$TARGET/$relative" ]] || continue
      backup_path="$BACKUP_DIR/$relative"
      mkdir -p "$(dirname "$backup_path")"
      echo "Backing up existing $TARGET/$relative -> $backup_path"
      mv "$TARGET/$relative" "$backup_path"
    done
}

# Older installs linked whole directories into the checkout, so agents wrote
# their own files there. Move those untracked files back to the target.
function move_untracked_out {
  local folder="$1" path relative target_path backup_path
  while IFS= read -r -d '' path; do
    path="${path%/}"
    relative="${path#"$folder"/}"
    target_path="$TARGET/$relative"
    if [[ -e "$target_path" || -L "$target_path" ]]; then
      backup_path="$BACKUP_DIR/$relative"
      mkdir -p "$(dirname "$backup_path")"
      echo "Backing up existing $target_path -> $backup_path"
      mv "$target_path" "$backup_path"
    fi
    mkdir -p "$(dirname "$target_path")"
    echo "Moving untracked $CURDIR/$path -> $target_path"
    mv "$path" "$target_path"
  done < <(git ls-files -z --others --directory "$folder")
}

# Stow must never write through a directory link, such as ~/.config/nvim:
# the files would land in the linked directory instead.
function refuse_linked_dirs {
  local folder="$1" dir prefix
  while IFS= read -r dir; do
    prefix=""
    while [[ -n "$dir" ]]; do
      prefix="${prefix:+$prefix/}${dir%%/*}"
      [[ "$dir" == */* ]] && dir="${dir#*/}" || dir=""
      if [[ -L "$TARGET/$prefix" ]]; then
        echo "Refusing to stow $folder: $TARGET/$prefix is a link, so files would go through it." >&2
        exit 1
      fi
    done
  done < <(git ls-files --cached --others --exclude-standard "$folder" | sed -n "s|^$folder/\(.*\)/[^/]*$|\1|p" | sort -u)
}

# One Lua config, nvim/.config/nvim, read by both editors: ~/.config/nvim and ~/.config/rvim
# are each a link straight to it. Earlier installs stowed it file by file into a ~/.config/nvim
# folder and linked ~/.config/rvim to ~/.config/nvim (or stowed the old Steel config there,
# now on the steel-archive branch). Links into this checkout are dropped; whatever else is
# there is moved to the backup folder, so local-only files are kept.
function link_lua_config {
  local name="$1" config="$TARGET/.config/$1" source="$CURDIR/nvim/.config/nvim"
  [[ -L "$config" && "$(readlink "$config")" == "$source" ]] && return 0
  if [[ -d "$config" && ! -L "$config" ]]; then
    find "$config" -type l \( -lname '*nvim/.config/nvim/*' -o -lname '*rvim/.config/rvim/*' \) -delete
    find "$config" -depth -type d -empty -delete
  fi
  if [[ -e "$config" || -L "$config" ]]; then
    mkdir -p "$BACKUP_DIR/.config"
    echo "Backing up existing $config -> $BACKUP_DIR/.config/$name"
    mv "$config" "$BACKUP_DIR/.config/$name"
  fi
  mkdir -p "$TARGET/.config"
  ln -s "$source" "$config"
  echo "Linked $config -> $source"
}

# Custom local skills live once under <root>/<name>/ and are linked into every agent's skill folder.
function link_skills_from {
  local skills_root="$1"
  [[ -d "$skills_root" ]] || return 0
  local skill_dir name dest_root dest
  for skill_dir in "$skills_root"/*; do
    [[ -d "$skill_dir" && -f "$skill_dir/SKILL.md" ]] || continue
    name="${skill_dir##*/}"
    for dest_root in "$TARGET/.agents/skills" "$TARGET/.claude/skills" "$TARGET/.gemini/config/skills"; do
      dest="$dest_root/$name"
      [[ -L "$dest" && "$(readlink "$dest")" == "$skill_dir" ]] && continue
      if [[ -e "$dest" || -L "$dest" ]]; then
        mkdir -p "$BACKUP_DIR/${dest_root#"$TARGET"/}"
        echo "Backing up existing $dest -> $BACKUP_DIR/${dest#"$TARGET"/}"
        mv "$dest" "$BACKUP_DIR/${dest#"$TARGET"/}"
      fi
      mkdir -p "$dest_root"
      ln -s "$skill_dir" "$dest"
      echo "Linked $dest -> $skill_dir"
    done
  done
}

for folder in antigravity claude codex ghostty git herdr zsh tools; do
  [[ -d "$folder" ]] || continue
  echo "Linking $folder"
  backup_conflicts "$folder"
  stow "${STOW_ARGS[@]}" -D -t "$TARGET" "$folder"
  move_untracked_out "$folder"
  backup_stow_conflicts "$folder"
  refuse_linked_dirs "$folder"
  stow "${STOW_ARGS[@]}" -t "$TARGET" "$folder"
done
link_lua_config nvim
link_lua_config rvim
link_skills_from "$CURDIR/skills"
private_skills_dir="${PRIVATE_SKILLS_DIR:-$(dirname "$CURDIR")/private-skills}"
if [[ -d "$private_skills_dir/skills" ]]; then
  echo "Linking private skills from $private_skills_dir/skills"
  link_skills_from "$private_skills_dir/skills"
fi

codex_dir="$TARGET/.codex"
if [[ "$TARGET" == "$HOME" ]]; then codex_dir="${CODEX_HOME:-$codex_dir}"; fi
if [[ -f "$codex_dir/config.local.toml" || -f "$codex_dir/.dotfiles-overlay.json" ]]; then
  python3 "$CURDIR/source/sync_codex_config.py" "$codex_dir"
fi

if [[ ! "$TARGET/.config/nvim/init.lua" -ef "$CURDIR/nvim/.config/nvim/init.lua" || ! "$TARGET/.config/rvim/init.lua" -ef "$CURDIR/nvim/.config/nvim/init.lua" ]]; then
  echo "The Lua config was not linked correctly: $TARGET/.config/nvim and $TARGET/.config/rvim" >&2
  exit 1
fi

# Start rvim once so its first real launch with the linked config is warm.
# Any failure or a run past 10 s is ignored; the install has already succeeded.
function warm_rvim {
  local rvim_bin=${RVIM_BIN:-} pid i c
  # Not `command -v rvim`: Homebrew Vim also ships an rvim (restricted Vim). rvi is the old name.
  for c in "$TARGET/.local/bin/rvim" "$TARGET/.local/bin/rvi" \
           $(ls -t "$TARGET"/.local/opt/*/*/rvim "$TARGET"/.local/opt/*/*/rvi 2>/dev/null); do
    [[ -n "$rvim_bin" ]] && break
    [[ -x "$c" ]] && rvim_bin=$c
  done
  [[ -n "$rvim_bin" && -x "$rvim_bin" ]] || return 0
  # With the Lua config there is no Steel image to warm.
  [[ ! -e "${XDG_CONFIG_HOME:-$TARGET/.config}/rvim/init.lua" ]] || return 0
  # rvim --build-cache (rust-neovim #1220) compiles the config into the cache and exits.
  if "$rvim_bin" --help 2>/dev/null | grep -q -- --build-cache; then
    echo "Building the rvim cache: $rvim_bin"
    (unset VIMRUNTIME; "$rvim_bin" --build-cache) </dev/null >/dev/null 2>&1 || true
    return 0
  fi
  echo "Warming rvim: $rvim_bin"
  "$rvim_bin" --headless -i NONE '+qa!' </dev/null >/dev/null 2>&1 &
  pid=$!
  for ((i = 0; i < 100; i++)); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.1
  done
  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null || true
    sleep 1
    kill -KILL "$pid" 2>/dev/null || true
  fi
  wait "$pid" 2>/dev/null || true
}
[[ "$TARGET" != "$HOME" ]] || warm_rvim

# Herdr has no declarative plugin list: install missing plugins, then update all.
# `herdr plugin update` keeps the --ref recorded at install, so pinned plugins stay put.
source "$CURDIR/source/herdr_plugins.sh"
function install_herdr_plugins {
  export PATH="$TARGET/.local/bin:$PATH"
  if ! command -v herdr >/dev/null 2>&1; then
    # The official installer puts herdr in ~/.local/bin, where `herdr update` can replace it.
    echo "Installing Herdr"
    if ! curl -fsSL https://herdr.dev/install.sh | sh; then
      echo "Warning: Herdr failed to install; skipping its plugins." >&2
      return 0
    fi
  fi
  local installed entry id repo ref linked output attempt herdr_updated=false
  installed="$(herdr plugin list 2>/dev/null || true)"
  for entry in "${HERDR_PLUGINS[@]}"; do
    read -r id repo ref <<<"$entry"
    # The offline installer links plugins to its folder; once that folder is gone, install from GitHub.
    linked=$(sed -n "s/^- $id .*\[local:\([^];]*\).*/\1/p" <<<"$installed")
    if [[ -n "$linked" && ! -d "$linked" ]]; then
      herdr plugin uninstall "$id" >/dev/null 2>&1 || herdr plugin unlink "$id" >/dev/null 2>&1 || true
    elif [[ "$installed" == *"- $id "* ]]; then
      continue
    fi
    # A broken link here, also from the offline installer, makes Proqi's build step stop.
    if [[ -L "$TARGET/.local/bin/$id" && ! -e "$TARGET/.local/bin/$id" ]]; then rm "$TARGET/.local/bin/$id"; fi
    echo "Installing Herdr plugin: $repo${ref:+ @ $ref}"
    for attempt in 1 2; do
      if output=$(herdr plugin install --yes "$repo" ${ref:+--ref "$ref"} 2>&1); then
        printf '%s\n' "$output"
        break
      fi
      printf '%s\n' "$output" >&2
      # Plugins need a recent Herdr (reviewr 0.9.3+; before 0.8 even --yes is unknown): update once and retry.
      if [[ "$attempt" == 1 ]] && ! "$herdr_updated"; then
        herdr_updated=true
        echo "Updating Herdr and retrying $repo"
        herdr update && continue
      fi
      echo "Warning: Herdr plugin $repo failed to install; continuing without it." >&2
      break
    done
  done
  echo "Updating Herdr plugins"
  herdr plugin update --yes ||
    echo "Warning: Herdr plugin update failed; continuing." >&2
}
[[ "$TARGET" != "$HOME" ]] || install_herdr_plugins

# Juhas (review commits, branches and uncommitted work; comment lines; send to the agent)
# for the Herdr app. Its mod is many JS modules, which stow's per-file links break,
# so its own installer copies it in.
function install_juhas {
  [[ -x "$TARGET/.local/bin/herdr-app" && ! -d "$TARGET/.config/herdr-app/mods/juhas" ]] || return 0
  command -v node >/dev/null 2>&1 || { echo "Warning: Juhas needs Node.js 22+ to install; skipped." >&2; return 0; }
  echo "Installing Juhas into the Herdr app"
  local src
  src="$(mktemp -d)"
  if git clone -q --depth 1 https://github.com/rgonek/Juhas "$src/juhas"; then
    PATH="$TARGET/.local/bin:$PATH" node "$src/juhas/scripts/install.mjs" ||
      echo "Warning: Juhas failed to install; continuing without it." >&2
  else
    echo "Warning: could not download Juhas; continuing without it." >&2
  fi
  rm -rf "$src"
}
[[ "$TARGET" != "$HOME" ]] || install_juhas

echo "Done."
