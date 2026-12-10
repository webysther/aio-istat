#!/usr/bin/env bash
# Publish a release of aioistat: a GitHub release whose notes are the version's
# section of CHANGELOG.md. Publishing it runs .github/workflows/release.yml,
# which tests, builds and uploads the package to PyPI.
#
# Usage: ./publish.sh VERSION [--dry-run] | list | next
#
#   ./publish.sh 0.2.0            publish v0.2.0
#   ./publish.sh 0.1.0            v0.1.0 exists: only update its notes
#   ./publish.sh 0.2.0 --dry-run  show the notes and run the checks, change nothing
#   ./publish.sh list             the releases on GitHub, from the newest
#   ./publish.sh next             the next patch, minor and major version
#
# Before publishing, __version__ in src/aioistat/__init__.py must be VERSION and
# CHANGELOG.md must have a "## [VERSION]" section. The bundled data is built
# again (scripts/build_data.py): the territory of today from SITUAS, and the
# latest boundaries from ISTAT, so that each release bundles the territory of
# its day. "Unreleased" in the title of the section is replaced by today's
# date; the changelog and the data are committed together.
set -euo pipefail

readonly CHANGELOG=CHANGELOG.md
readonly VERSION_FILE=src/aioistat/__init__.py
readonly TABLE=src/aioistat/data/territory.json.gz
readonly BOUNDARIES=src/aioistat/data/boundaries.json.gz
readonly BRANCH=main
# How many releases "list" shows
readonly LIST_LIMIT=20

usage() {
  awk 'NR == 1 { next } /^#/ { sub(/^# ?/, ""); print; next } { exit }' "$0"
  exit "${1:-0}"
}
die() {
  echo "error: $*" >&2
  exit 1
}
step() { printf '\n==> %s\n' "$*"; }

# In a dry run, report what would stop the release and go on.
problems=0
check() {
  if $dry_run; then
    echo "[dry-run] would stop: $*" >&2
    problems=$((problems + 1))
  else
    die "$*"
  fi
}
# In a dry run, print the commands that change something instead of running them.
run() {
  if $dry_run; then
    echo "[dry-run] $*"
  else
    "$@"
  fi
}

version=""
dry_run=false
for arg in "$@"; do
  case $arg in
    -n | --dry-run) dry_run=true ;;
    -h | --help) usage ;;
    -*)
      echo "Unknown option: $arg" >&2
      usage 2
      ;;
    *)
      [[ -z $version ]] || usage 2
      version=${arg#v}
      ;;
  esac
done
[[ -n $version ]] || usage 2

# The versions of the tags on GitHub, from the newest.
published_versions() {
  git ls-remote --tags --refs origin 'v*' |
    awk '{ sub(/^refs\/tags\/v/, "", $2); print $2 }' |
    { grep -E '^[0-9]+\.[0-9]+\.[0-9]+$' || true; } |
    sort -t . -k1,1nr -k2,2nr -k3,3nr
}

# The next patch, minor and major version after the latest on GitHub; the
# one that __version__ already holds is marked.
next_versions() {
  local latest major minor patch code_version kind next
  latest=$(published_versions | head -n 1)
  IFS=. read -r major minor patch <<<"${latest:-0.0.0}"
  code_version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$VERSION_FILE")
  for kind in patch minor major; do
    case $kind in
      patch) next=$major.$minor.$((patch + 1)) ;;
      minor) next=$major.$((minor + 1)).0 ;;
      major) next=$((major + 1)).0.0 ;;
    esac
    if [[ $next == "$code_version" ]]; then
      printf '%s %s   (%s)\n' "$kind:" "$next" "$VERSION_FILE"
    else
      printf '%s %s\n' "$kind:" "$next"
    fi
  done
}

cd "$(dirname "$0")"
command -v gh >/dev/null || die "the GitHub CLI (gh) is required"
gh auth status >/dev/null 2>&1 || die "gh is not logged in: run 'gh auth login'"

case $version in
  list | next)
    case $version in
      list) gh release list --limit "$LIST_LIMIT" ;;
      next) next_versions ;;
    esac
    exit 0
    ;;
esac

[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] ||
  die "invalid version '$version', expected X.Y.Z (e.g. 0.2.0)"
readonly tag="v$version"
readonly heading="## [$version]"

# The section of the version in the changelog, without its heading.
changelog_notes() {
  awk -v heading="$heading" '
    index($0, heading) == 1 { found = 1; next }
    /^## \[/ || /^\[[0-9]/ { found = 0 }
    found
  ' "$CHANGELOG" | sed '/./,$!d'
}

notes_file=$(mktemp)
trap 'rm -f "$notes_file"' EXIT
changelog_notes >"$notes_file"
[[ -n $(tr -d '[:space:]' <"$notes_file") ]] ||
  die "$CHANGELOG has no notes for $version: add a '$heading - Unreleased' section"

step "Notes of $tag"
cat "$notes_file"

# An existing release only gets its notes updated.
if gh release view "$tag" >/dev/null 2>&1; then
  step "$tag is already published: updating its notes"
  run gh release edit "$tag" --notes-file "$notes_file"
  $dry_run || echo "Done: $(gh release view "$tag" --json url --jq .url)"
  exit 0
fi

step "Checking the repository"
[[ $(git branch --show-current) == "$BRANCH" ]] ||
  check "not on the $BRANCH branch"
[[ -z $(git status --porcelain) ]] ||
  check "uncommitted changes: commit or stash them first"
git fetch --quiet origin "$BRANCH"
git merge-base --is-ancestor "origin/$BRANCH" HEAD ||
  check "$BRANCH is behind origin/$BRANCH: pull first"
code_version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' "$VERSION_FILE")
[[ $code_version == "$version" ]] ||
  check "$VERSION_FILE has version $code_version, not $version"
git ls-remote --exit-code --tags origin "refs/tags/$tag" >/dev/null &&
  check "the tag $tag already exists on GitHub"

bin=""
[[ -x .venv/bin/python ]] && bin=.venv/bin/
# Build a bundled file again; in a dry run, only say whether it would change.
build() {
  local step=$1 file=$2 built
  if $dry_run; then
    built=$(mktemp)
    "${bin}python" scripts/build_data.py "$step" --output "$built"
    cmp -s "$built" "$file" || echo "[dry-run] $file would change and be committed"
    rm -f "$built"
  else
    "${bin}python" scripts/build_data.py "$step"
  fi
}
step "Building the territory of today from SITUAS"
build territory "$TABLE"
step "Building the latest boundaries from ISTAT"
build boundaries "$BOUNDARIES"

step "Running the checks"
"${bin}ruff" format --check .
"${bin}ruff" check .
"${bin}mypy"
"${bin}pytest" -q

if ((problems)); then
  echo >&2
  die "dry run: $problems problem(s) would stop the release"
fi

if grep -qxF "$heading - Unreleased" "$CHANGELOG"; then
  step "Dating the $version section of $CHANGELOG"
  if $dry_run; then
    echo "[dry-run] '$heading - Unreleased' -> '$heading - $(date +%F)'"
  else
    dated=$(mktemp)
    awk -v from="$heading - Unreleased" -v to="$heading - $(date +%F)" \
      '$0 == from { $0 = to } { print }' "$CHANGELOG" >"$dated"
    mv "$dated" "$CHANGELOG"
  fi
fi
if [[ -n $(git status --porcelain -- "$CHANGELOG" "$TABLE" "$BOUNDARIES") ]]; then
  step "Committing the release"
  run git commit --quiet -m "Release $version" -- "$CHANGELOG" "$TABLE" "$BOUNDARIES"
fi

step "Publishing $tag"
run git push --quiet origin "$BRANCH"
run gh release create "$tag" --title "$tag" --notes-file "$notes_file" \
  --target "$(git rev-parse HEAD)"
if $dry_run; then
  echo
  echo "Dry run: nothing was changed."
  exit 0
fi

step "Waiting for the PyPI publication"
run_id=""
for _ in {1..20}; do
  run_id=$(gh run list --workflow release.yml --branch "$tag" --limit 1 \
    --json databaseId --jq '.[0].databaseId // empty')
  [[ -n $run_id ]] && break
  sleep 3
done
[[ -n $run_id ]] || die "the Release workflow did not start: check GitHub Actions"
gh run watch "$run_id" --exit-status
echo
echo "Published: https://pypi.org/project/aioistat/$version/"
