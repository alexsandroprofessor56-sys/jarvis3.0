#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install --upgrade pip
  .venv/bin/pip install -r requirements.txt
fi
command -v pactl >/dev/null && pactl set-source-volume @DEFAULT_SOURCE@ 100% 2>/dev/null || true

keep_awake="${JARVIS_KEEP_AWAKE:-$(grep -E '^JARVIS_KEEP_AWAKE=' .env 2>/dev/null | tail -1 | cut -d= -f2-)}"
if [ "$keep_awake" = "1" ] && command -v systemd-inhibit >/dev/null 2>&1; then
  exec systemd-inhibit --what=sleep --who=Jarvis \
    --why="Assistente de voz ativo" --mode=block \
    .venv/bin/python main.py "$@"
fi

exec .venv/bin/python main.py "$@"
