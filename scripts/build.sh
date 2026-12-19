#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
work=${MILKFLINT_WORK_DIR:-"$repo/.work"}
artifacts=${MILKFLINT_ARTIFACTS_DIR:-"$repo/artifacts"}
upstream_url=https://github.com/OddBlueDog/openwrt.git
default_ref=latest

mkdir -p "$work" "$artifacts/reports"
work=$(cd "$work" && pwd)
artifacts=$(cd "$artifacts" && pwd)
source_dir=$work/openwrt
reports=$artifacts/reports

die() {
    echo "$*" >&2
    exit 1
}

checkout() {
    local ref=$1 sha tag
    [[ ! -e $source_dir ]] || die "A source checkout already exists at $source_dir. Choose a fresh MILKFLINT_WORK_DIR."
    if [[ $ref == latest ]]; then
        tag=$(python3 "$repo/scripts/upstream-release.py")
        ref=refs/tags/$tag
        echo "Selected published MilkFlint release $tag"
    fi
    [[ $ref =~ ^[[:xdigit:]]{40}$ || $ref =~ ^(refs/(heads|tags)/)?[a-zA-Z0-9][a-zA-Z0-9._/-]*$ ]] ||
        die "Enter a branch, tag or full commit SHA."
    git init --quiet "$source_dir"
    git -C "$source_dir" remote add origin "$upstream_url"
    git -C "$source_dir" fetch --no-tags --depth=1 origin "$ref"
    sha=$(git -C "$source_dir" rev-parse --verify 'FETCH_HEAD^{commit}')
    git -C "$source_dir" -c advice.detachedHead=false checkout --detach "$sha"
    printf '%s\n' "$sha" > "$reports/upstream-commit.txt"
    printf '%s\n' "$ref" > "$reports/upstream-ref.txt"
    git -C "$repo" rev-parse --verify HEAD > "$reports/build-repo-commit.txt"
    git -C "$repo" status --porcelain --untracked-files=normal > "$reports/build-repo-status.txt"
    if [[ -s $reports/build-repo-status.txt ]]; then
        echo "Build repository has local changes. See build-repo-status.txt."
    fi
}

install_rust() {
    local options=()
    mapfile -t options < <(python3 - milkflint/rust/rust-toolchain.toml <<'PY'
import sys
import tomllib

with open(sys.argv[1], "rb") as file:
    config = tomllib.load(file)["toolchain"]
print(config["channel"], "--profile", config.get("profile", "minimal"), sep="\n")
for key, flag in (("targets", "--target"), ("components", "--component")):
    for value in config.get(key, []):
        print(flag, value, sep="\n")
PY
    )
    [[ ${#options[@]} -gt 0 ]] || die "Could not read the upstream Rust toolchain."
    rustup toolchain install "${options[@]}"
    (cd milkflint/rust && rustc -Vv && cargo -V)
}

prepare() {
    local mode=$1 patch script
    [[ ! -e feeds.conf ]] || die "Unexpected feeds.conf overrides feeds.conf.default."
    ./scripts/feeds update -a
    ./scripts/feeds install -a
    cp feeds.conf.default "$reports/feeds.conf.default"
    python3 "$repo/scripts/record-feeds.py" feeds.conf.default > "$reports/feed-revisions.tsv"

    : > "$reports/applied-patches.sha256"
    : > "$reports/patched-paths.txt"
    shopt -s nullglob
    local patches=("$repo"/patches/*.patch)
    for patch in "${patches[@]}"; do
        git apply --check --index "$patch"
        git apply --index "$patch"
        (cd "$repo" && sha256sum "patches/${patch##*/}") >> "$reports/applied-patches.sha256"
    done
    git diff --cached --name-only > "$reports/patched-paths.txt"
    git diff --cached --check
    for script in package/base-files/files/sbin/sysupgrade \
        package/milkflint/milkflint-ui/files/uci-defaults.sh \
        package/milkflint/milkflint-ui/files/features/pkg-update/uci-defaults; do
        if grep -Fqx "$script" "$reports/patched-paths.txt"; then
            sh -n "$script"
        fi
    done

    python3 "$repo/scripts/configure.py" merge . "$mode"
    cp .config "$reports/config.requested"
    make defconfig
    cp .config "$reports/config.final"
    ./scripts/diffconfig.sh > "$reports/config.diff"
    python3 "$repo/scripts/configure.py" validate . "$mode"
    bash "$repo/scripts/check-ports.sh" .
    printf '%s\n' "$mode" > "$reports/build-mode.txt"
}

check_changes() {
    local step=$1
    if [[ $step == ui ]] && grep -q '^milkflint/ui/' "$reports/patched-paths.txt"; then
        cd milkflint/ui
        node --version
        corepack pnpm --version
        corepack pnpm install --frozen-lockfile
        corepack pnpm exec playwright install --with-deps chromium
        corepack pnpm package
    fi
    if [[ $step == rust ]] && grep -q '^milkflint/rust/' "$reports/patched-paths.txt"; then
        cd milkflint/rust
        cargo install --locked cargo-deny cargo-audit cargo-nextest cargo-machete
        ./check.sh
    fi
}

resources() {
    local mode=$1 min_gib=24 free_kib
    [[ $mode == firmware ]] || min_gib=35
    df -h .
    free_kib=$(df --output=avail -k . | tail -n 1)
    (( free_kib >= min_gib * 1024 * 1024 )) ||
        die "Need at least ${min_gib} GiB free for a clean $mode build."
}

compile() {
    local mode=$1 cpus memory_gib jobs status
    [[ $(< "$reports/build-mode.txt") == "$mode" ]] || die "Configure the requested build mode first."
    [[ ! -e bin/targets/mediatek/filogic ]] || die "Use a clean checkout for each build."
    cpus=$(nproc)
    memory_gib=$(awk '/^MemAvailable:/ { print int($2 / 1048576) }' /proc/meminfo)
    jobs=$((memory_gib / 2))
    (( jobs > 0 )) || jobs=1
    (( jobs <= cpus )) || jobs=$cpus
    jobs=${MILKFLINT_JOBS:-$jobs}
    [[ $jobs =~ ^[1-9][0-9]*$ ]] || die "MILKFLINT_JOBS must be a positive integer."
    echo "Compiling with $jobs jobs"
    make -j"$jobs" download
    make -j"$jobs" || {
        status=$?
        echo "Parallel build failed ($status). Running a verbose diagnostic for up to 10 minutes." >&2
        timeout --kill-after=30s 10m make -j1 V=s || echo "Diagnostic exit status: $?" >&2
        exit "$status"
    }
}

command=${1:-}
mode=${2:-firmware}
case "$command" in
    checkout) checkout "${2:-$default_ref}"; exit ;;
    all) mode=${3:-firmware}; checkout "${2:-$default_ref}" ;;
esac
cd "$source_dir"
case "$command" in
    rust) install_rust ;;
    check-ui) check_changes ui ;;
    check-rust) check_changes rust ;;
    prepare|resources|compile|all)
        [[ $mode == firmware || $mode == full ]] || die "Mode must be firmware or full."
        case "$command" in
            prepare) prepare "$mode" ;;
            resources) resources "$mode" ;;
            compile) compile "$mode" ;;
            all)
                resources "$mode"
                install_rust
                prepare "$mode"
                check_changes rust
                (check_changes ui)
                compile "$mode"
                python3 "$repo/scripts/collect.py" "$source_dir" "$artifacts" "$mode"
                ;;
        esac
        ;;
    *) die "Usage: $0 checkout [ref] | rust | prepare [mode] | check-ui | check-rust | resources [mode] | compile [mode] | all [ref] [mode]" ;;
esac
