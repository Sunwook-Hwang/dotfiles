#!/usr/bin/env bash
# Herdr plugins shared by install_dotfiles.sh and herdr_offline_bundle.sh: "<id> <owner/repo> [ref]".
HERDR_PLUGINS=(
  "persiyanov.reviewr persiyanov/herdr-reviewr"
  "proqi oborchers/proqi"
  # Temporary until Herdr ships pane layout cycling: herdrdev/herdr discussions #1359.
  "herdr-layout-cycle amiramay/herdr-layout-cycle 39f95f30436893697f18e723d57ec2c44c506f62"
)
