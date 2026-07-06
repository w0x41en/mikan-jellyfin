#!/bin/sh
# qBittorrent "Run external program on torrent completion" hook.
#
# Notifies the backend to import the just-finished torrent immediately, instead
# of waiting for the periodic polling cycle. Copy this into the qBittorrent
# config volume as /data/on-complete.sh, then set (Tools > Options > Downloads,
# or via the WebUI API):
#   autorun_enabled = true
#   autorun_program = /bin/sh /data/on-complete.sh "%I"
#
# %I is the torrent infohash (v1). QB_WEBHOOK_TOKEN must match the backend's
# QB_WEBHOOK_TOKEN (both come from .env via docker-compose).
HASH="$1"
TOKEN="${QB_WEBHOOK_TOKEN:-change-this-webhook-token}"
curl -s -X POST "http://backend:8000/api/auto-download/complete?hash=${HASH}&token=${TOKEN}" >/dev/null 2>&1
