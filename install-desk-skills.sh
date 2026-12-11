#!/usr/bin/env bash
# Installs the Degen Desk skills from this repo's skills/ folder (12 skills, including btc-gold-setup-calls with the
# course method COURSE_METHOD.md and the desk rules RULES.md) into your skills library. Safe to re-run.
#   curl -fsSL https://raw.githubusercontent.com/sheldonivish/degen-desk/main/install-desk-skills.sh | bash
# Env:
#   SKILLS_DIR   where skills go (default /home/box/agent-data/workflows)
#   DD_REPO / DD_REF / DD_SRC   repo, branch, or a local checkout to install from
#   DD_UPDATE=1  replace skills that already exist (the old folder is backed up as <name>.bak-<timestamp>)
# Without DD_UPDATE an existing skill folder is never touched.
set -euo pipefail
SKILLS_DIR="${SKILLS_DIR:-/home/box/agent-data/workflows}"
DD_REPO="${DD_REPO:-https://github.com/sheldonivish/degen-desk.git}"
DD_REF="${DD_REF:-main}"
DD_SRC="${DD_SRC:-}"
DD_UPDATE="${DD_UPDATE:-0}"
say() { printf '[desk-skills] %s\n' "$*"; }
die() { printf '[desk-skills] ERROR: %s\n' "$*" >&2; exit 1; }

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
if [ -n "$DD_SRC" ]; then
  SRC="$DD_SRC"
else
  if command -v git >/dev/null 2>&1; then
    git clone --quiet --depth 1 --branch "$DD_REF" "$DD_REPO" "$WORK/src" || die "git clone of $DD_REPO failed"
  else
    mkdir -p "$WORK/src"
    curl -fsSL "${DD_REPO%.git}/archive/refs/heads/$DD_REF.tar.gz" | tar -xz -C "$WORK/src" --strip-components 1 \
      || die "download failed"
  fi
  SRC="$WORK/src"
fi
[ -d "$SRC/skills" ] || die "$SRC has no skills/ folder"
mkdir -p "$SKILLS_DIR"
added=0; updated=0; kept=0; ts="$(date +%Y%m%d_%H%M%S)"
for d in "$SRC/skills"/*/; do
  name="$(basename "$d")"
  [ -f "$d/SKILL.md" ] || continue
  head -5 "$d/SKILL.md" | grep -q "^name: $name\$" || die "$name/SKILL.md frontmatter name does not match its folder"
  if [ -e "$SKILLS_DIR/$name" ]; then
    if [ "$DD_UPDATE" = "1" ]; then
      if diff -rq "$d" "$SKILLS_DIR/$name" >/dev/null 2>&1; then kept=$((kept+1)); continue; fi
      mv "$SKILLS_DIR/$name" "$SKILLS_DIR/$name.bak-$ts"
      cp -R "$d" "$SKILLS_DIR/$name"; updated=$((updated+1)); say "updated $name (old copy: $name.bak-$ts)"
    else
      kept=$((kept+1))
    fi
    continue
  fi
  cp -R "$d" "$SKILLS_DIR/.$name.partial" && mv "$SKILLS_DIR/.$name.partial" "$SKILLS_DIR/$name"
  added=$((added+1)); say "added $name"
done
[ -f "$SKILLS_DIR/btc-gold-setup-calls/COURSE_METHOD.md" ] || die "btc-gold-setup-calls/COURSE_METHOD.md missing after install"
say "added $added, updated $updated, kept $kept (existing; DD_UPDATE=1 to replace) in $SKILLS_DIR"
say "OK"
