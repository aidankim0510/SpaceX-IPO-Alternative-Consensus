#!/usr/bin/env bash
set -euo pipefail

SRC="/home/ubuntu/github/spaceX_IPO/spacex_wallet_tracker_package"
DST="/home/jykim/spacex_wallet_tracker_package"

mkdir -p "$DST"
rsync -a --delete "$SRC/" "$DST/"
setfacl -R -m u:ubuntu:rwX,u:jykim:rwX "$DST"
setfacl -R -d -m u:ubuntu:rwX,u:jykim:rwX "$DST"

echo "Copied to $DST and granted ubuntu/jykim rwX ACLs."
