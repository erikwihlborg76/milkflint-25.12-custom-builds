#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C

repo=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
work=${MILKFLINT_WORK_DIR:-"$repo/.work"}
artifacts=${MILKFLINT_ARTIFACTS_DIR:-"$repo/artifacts"}
upstream_url=https://github.com/OddBlueDog/openwrt.git
default_ref=latest
role=${MILKFLINT_ROLE:-router}

mkdir -p "$work" "$artifacts/reports"
work=$(cd "$work" && pwd)
artifacts=$(cd "$artifacts" && pwd)
source_dir=$work/openwrt
reports=$artifacts/reports

die() {
    echo "$*" >&2
    exit 1
}

case "$role" in router|ap) ;; *) die "Expected router or ap for MILKFLINT_ROLE." ;; esac

checkout() {
    local ref=$1 sha tag version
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
    version=$(sed -nE 's/^CONFIG_VERSION_NUMBER="([[:alnum:]][[:alnum:]._-]{0,63})"$/\1/p' "$source_dir/milkflint/diffconfig")
    [[ $version =~ ^[[:alnum:]][[:alnum:]._-]{0,63}$ ]] || die "Could not read the MilkFlint version from milkflint/diffconfig."
    printf '%s\n' "$sha" > "$reports/upstream-commit.txt"
    printf '%s\n' "$ref" > "$reports/upstream-ref.txt"
    printf '%s\n' "$version" > "$reports/upstream-version.txt"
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

apply_patches() {
    local patch script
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
    for script in package/milkflint/milkflint-ui/files/uci-defaults.sh \
        package/milkflint/milkflint-ui/files/features/pkg-update/uci-defaults; do
        if grep -Fqx "$script" "$reports/patched-paths.txt"; then
            sh -n "$script"
        fi
    done
}

validate_source() {
    python3 "$repo/scripts/check-ap-interface.py" .
    apply_patches
    python3 "$repo/scripts/check-ap-interface.py" . --patched
    sh -n "$repo/files/ex5601-defaults"
}

prepare() {
    validate_source
    [[ ! -e feeds.conf ]] || die "Unexpected feeds.conf overrides feeds.conf.default."
    ./scripts/feeds update -a
    ./scripts/feeds install -a
    cp feeds.conf.default "$reports/feeds.conf.default"
    python3 "$repo/scripts/record-feeds.py" feeds.conf.default > "$reports/feed-revisions.tsv"
    install -D -m 0755 "$repo/files/ex5601-defaults" files/etc/uci-defaults/98-ex5601-role
    printf '%s\n' "$role" > files/etc/ex5601-role

    python3 "$repo/scripts/configure.py" merge . --role "$role"
    cp .config "$reports/config.requested"
    make defconfig
    cp .config "$reports/config.final"
    ./scripts/diffconfig.sh > "$reports/config.diff"
    python3 "$repo/scripts/configure.py" validate . --role "$role"
    printf 'firmware\n' > "$reports/build-mode.txt"
    printf '%s\n' "$role" > "$reports/role.txt"
}

resources() {
    local free_kib
    df -h .
    free_kib=$(df --output=avail -k . | tail -n 1)
    (( free_kib >= 24 * 1024 * 1024 )) ||
        die "Need at least 24 GiB free for a clean firmware build."
}

compile() {
    local cpus memory_gib jobs status
    [[ -s $reports/build-mode.txt && $(< "$reports/build-mode.txt") == firmware ]] ||
        die "Prepare the firmware configuration first."
    [[ -s $reports/role.txt && $(< "$reports/role.txt") == "$role" ]] ||
        die "Prepare the selected role before compiling."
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
case "$command" in
    checkout) checkout "${2:-$default_ref}"; exit ;;
    all)
        [[ ${3:-firmware} == firmware ]] || die "This repository builds firmware only."
        checkout "${2:-$default_ref}"
        ;;
    prepare|resources|compile)
        [[ ${2:-firmware} == firmware ]] || die "This repository builds firmware only."
        ;;
esac
cd "$source_dir"
case "$command" in
    rust) install_rust ;;
    validate-source) validate_source ;;
    prepare) prepare ;;
    resources) resources ;;
    compile) compile ;;
    all)
        resources
        install_rust
        prepare
        compile
        python3 "$repo/scripts/collect.py" "$source_dir" "$artifacts"
        ;;
    *) die "Usage: $0 checkout [ref] | validate-source | rust | prepare | resources | compile | all [ref]" ;;
esac
