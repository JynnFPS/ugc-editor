#!/bin/zsh
# One-time install on a Mac: Python env, the Claude Code skill and the slash commands.
# Run it from anywhere: ./setup.sh   Then open Claude Code and type /setup to personalise.
set -e
REPO=${0:A:h}
cd "$REPO"

for tool in ffmpeg uv; do
  if ! command -v $tool >/dev/null && [ ! -x /opt/homebrew/bin/$tool ]; then
    echo "missing: $tool. Install it with:  brew install $tool"; MISSING=1
  fi
done
[ -n "$MISSING" ] && exit 1

echo "Python env (uv sync) ..."
uv sync -q

mkdir -p ~/.claude/skills ~/.claude/commands
link() {  # link <target> <link path>
  if [ -L "$2" ] && [ "$(readlink "$2")" = "$1" ]; then return; fi
  if [ -e "$2" ] || [ -L "$2" ]; then echo "skipped $2: something else is already there"; return; fi
  ln -s "$1" "$2" && echo "linked $2"
}
link "$REPO/ugc-editor" ~/.claude/skills/ugc-editor
for f in "$REPO"/commands/*.md; do link "$f" ~/.claude/commands/${f:t}; done

echo
"$REPO/ugc-editor/bin/ugc" doctor || true
echo
echo "Done. Open Claude Code and type /setup to add your campaigns and preferences."
