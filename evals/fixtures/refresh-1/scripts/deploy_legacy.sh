#!/bin/sh
# Deploy to the old VM fleet (pre-Kubernetes).
set -eu
./bin/old-deploy --fleet payments-vm "$@"
