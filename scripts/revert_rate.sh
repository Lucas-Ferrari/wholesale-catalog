#!/bin/sh
# Revert rate: revert commits / merged PRs over a time window, from git history only.
#
# Usage: scripts/revert_rate.sh [days] [ref]
#   days  window size, default 30
#   ref   branch to measure, default: origin/main, else main, else HEAD
#
# Merged PRs are first-parent commits of <ref> titled "Merge pull request #N" (merge commit)
# or ending in "(#N)" (squash merge). Rebase merges leave no marker and are not counted.
# Run `git fetch` first if you want origin/main to be current.
set -eu

days=${1:-30}
case $days in
    '' | *[!0-9]*)
        echo "usage: $0 [days] [ref]  (days must be a whole number, got '$days')" >&2
        exit 2
        ;;
esac

ref=${2:-}
if [ -z "$ref" ]; then
    for candidate in origin/main main HEAD; do
        if git rev-parse --verify --quiet "$candidate^{commit}" >/dev/null; then
            ref=$candidate
            break
        fi
    done
fi
git rev-parse --verify --quiet "$ref^{commit}" >/dev/null || {
    echo "unknown ref: '$ref'" >&2
    exit 2
}

since="$days days ago"

merged=$(git log "$ref" --first-parent --since="$since" --format=%s |
    awk '/^Merge pull request #[0-9]+/ || /\(#[0-9]+\)$/ { n++ } END { print n + 0 }')

# Reverts count wherever they are in the history, including inside merged branches.
reverts=$(git log "$ref" --no-merges --since="$since" --format=%s |
    awk '/^Revert "/ || /^revert(\([^)]*\))?!?:/ { n++ } END { print n + 0 }')

if [ "$merged" -eq 0 ]; then
    rate="n/a (no merged PRs)"
else
    rate=$(awk -v r="$reverts" -v m="$merged" 'BEGIN { printf "%.1f%%", 100 * r / m }')
fi

echo "window:      last $days days on $ref"
echo "merged PRs:  $merged"
echo "reverts:     $reverts"
echo "revert rate: $rate"
