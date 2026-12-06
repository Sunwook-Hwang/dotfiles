#!/usr/bin/env bash

set -euo pipefail

CURDIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$CURDIR/source/dotfiles_options.sh"
parse_dotfiles_options stow "$@"
TARGET="${STOW_TARGET:-$HOME}"
STOW_ARGS=(--no-folding)

if [[ "${EUID:-$(id -u)}" -eq 0 && -z "${STOW_TARGET:-}" ]]; then
  echo "Do not run this script with sudo unless STOW_TARGET is set explicitly." >&2
  exit 1
fi

cd "$CURDIR"

echo "Unlinking dotfiles from $TARGET"

for folder in antigravity claude codex ghostty git herdr rvim zsh tools; do
  [[ -d "$folder" ]] || continue
  echo "Unlinking $folder"
  stow "${STOW_ARGS[@]}" -D -t "$TARGET" "$folder"
done
# install_dotfiles.sh links both editors' config folders to nvim/.config/nvim.
for name in nvim rvim; do
  if [[ -L "$TARGET/.config/$name" && "$(readlink "$TARGET/.config/$name")" == "$CURDIR/nvim/.config/nvim" ]]; then
    rm "$TARGET/.config/$name"
  fi
done
# install_dotfiles.sh links custom skills (and optional sibling private-skills) into each agent's skill folder.
private_skills_dir="${PRIVATE_SKILLS_DIR:-$(dirname "$CURDIR")/private-skills}"
for skills_root in "$CURDIR/skills" "$private_skills_dir/skills"; do
  [[ -d "$skills_root" ]] || continue
  for skill_dir in "$skills_root"/*; do
    [[ -d "$skill_dir" ]] || continue
    name="${skill_dir##*/}"
    for dest_root in "$TARGET/.agents/skills" "$TARGET/.claude/skills" "$TARGET/.gemini/config/skills"; do
      dest="$dest_root/$name"
      if [[ -L "$dest" && "$(readlink "$dest")" == "$skill_dir" ]]; then
        rm "$dest"
      fi
    done
  done
done

echo "Done."
