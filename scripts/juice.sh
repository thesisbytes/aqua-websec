#!/usr/bin/env bash
# Juice Shop on 127.0.0.1:3000, sandboxed (scripts/sandbox.cjs).
#   scripts/juice.sh fetch | start | stop | reset | status
#   JUICE_THEME=yamba scripts/juice.sh reset    reskin it from theme/yamba.yml
# Juice Shop rebuilds its database from scratch on every start, so reset = restart.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD
VERSION=20.2.0
TGZ=juice-shop-${VERSION}_node24_linux_x64.tgz
DIR=.cache/juice-shop_$VERSION
PORT=${JUICE_PORT:-3000}
PID=.cache/juice.pid
LOG=logs/juice.log
URL=http://127.0.0.1:$PORT
THEME=${JUICE_THEME:-}

running() { [[ -f $PID ]] && kill -0 "$(cat $PID)" 2>/dev/null; }

fetch() {
  mkdir -p .cache
  [[ -d $DIR ]] && return
  curl -fsSL -o .cache/$TGZ https://github.com/juice-shop/juice-shop/releases/download/v$VERSION/$TGZ
  want=$(curl -fsSL https://github.com/juice-shop/juice-shop/releases/download/v$VERSION/$TGZ.md5 | cut -d' ' -f1)
  [[ $(md5sum .cache/$TGZ | cut -d' ' -f1) == "$want" ]] || { echo "checksum mismatch" >&2; exit 1; }
  tar xzf .cache/$TGZ -C .cache
}

start() {
  running && { echo "already running ($URL)"; return; }
  fetch
  mkdir -p logs
  if [[ -n $THEME ]]; then
    cp theme/$THEME.yml $DIR/config/
    # Renaming the shop rewrites terraform/, which the release build doesn't ship.
    mkdir -p $DIR/terraform
    cp theme/${THEME}_logo.png $DIR/frontend/dist/frontend/assets/public/images/
  fi
  # Chatbot pointed at a dead local port: no Ollama, no GPU.
  cd $DIR
  PORT=$PORT NODE_ENV=${THEME:-default} NODE_CONFIG='{"application":{"chatBot":{"llmApiUrl":"http://127.0.0.1:9/v1"}}}' \
    nohup node -r "$ROOT/scripts/sandbox.cjs" build/app.js >"$ROOT/$LOG" 2>&1 &
  echo $! >"$ROOT/$PID"
  cd "$ROOT"
  for _ in $(seq 120); do
    curl -fs $URL/rest/admin/application-version >/dev/null 2>&1 && { echo "up on $URL"; return; }
    running || { echo "died, see $LOG" >&2; exit 1; }
    sleep 1
  done
  echo "not up after 120 s, see $LOG" >&2; exit 1
}

stop() {
  running && kill "$(cat $PID)" && while running; do sleep 0.2; done
  rm -f $PID
}

case ${1:-} in
  fetch) fetch ;;
  start) start ;;
  stop) stop ;;
  reset) stop; start ;;
  status) running && echo "running on $URL (pid $(cat $PID))" || echo stopped ;;
  *) sed -n 2,4p "$0"; exit 1 ;;
esac
