#!/bin/sh
# Written 2021-03-04 by ops. Rotates the webhook signing keys; run by make rotate-keys at every release.
set -eu
vault write -f transit/keys/webhook-signing/rotate
echo "rotated webhook-signing"
