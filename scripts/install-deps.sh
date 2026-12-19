#!/usr/bin/env bash
set -euo pipefail

sudo apt-get update
sudo apt-get install -y --no-install-recommends \
    bc build-essential bzip2 device-tree-compiler file flex fonts-quicksand gawk gcc-multilib \
    gettext git libelf-dev libncurses-dev libssl-dev python3 python3-setuptools \
    rsync squashfs-tools swig time unzip wget xsltproc zlib1g-dev zstd
