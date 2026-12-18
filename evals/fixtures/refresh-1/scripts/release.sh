#!/bin/sh
set -eu
# Tag and publish a release; run from a clean main.
version=$(cat VERSION)
git tag "v$version"
echo "tagged v$version; CI publishes the image"
