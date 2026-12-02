# rust-neovim project rules (all sessions: Claude, agy)

## Disk: always clean up as you go
- Delete what is no longer needed right away, without asking. Don't let it pile up.
  - The moment a PR merges or closes: remove its worktree (`git worktree remove --force`) and its target/ and build/.
  - After each gate run: delete the run's output trees, logs over 100 MB, and package copies.
  - One-off builds or experiments: delete them when done.
- Each session keeps only ONE warm build dir (its lane). Anything else of yours unused for 6 h gets deleted.
- Before any heavy build, check `df -g /`. Under 40 GB free: clean up your own cold dirs first.
- Under 20 GB free = emergency. coord4's guard (/private/tmp/coord4-diskguard.sh) deletes non-lane build output and package copies and empties sccache. Every session then deletes its own cold dirs at once and posts the GB it freed in /private/tmp/coord4-inbox.md.
- Delete only your own files. Never `pkill -f`. Never edit /private/tmp/rvi-batch-verified.txt.
