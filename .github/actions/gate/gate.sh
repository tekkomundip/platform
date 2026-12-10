#!/usr/bin/env bash
# Promotion rules for a change to deploy/stg.yaml or deploy/prod.yaml (ADR 0014, ADR 0020 in tekkomundip/iac).
# Runs inside the team repo checkout, from the `gate` action of tekkomundip/platform.
#   1. Only image.tag may change.
#   2. The image must exist in GHCR.
#   3. Promotion: the environment below (dev for stg, stg for prod) must serve exactly this sha and be healthy.
#      Rollback: the sha must have run in this environment before (it is in the file's git history).
# Usage: gate.sh <base sha> <head sha>     Needs: git history, yq, jq, curl, docker (logged in to ghcr.io).
set -euo pipefail
base=$1 head=$2
repo=${GITHUB_REPOSITORY:?}
name=${repo#*/}; project=${name#*-}   # repo <year>-<name> is served at /<name>/
image=ghcr.io/${repo,,}

changed=$(git diff --name-only "$base" "$head")
checked=0
for env in stg prod; do
  echo "$changed" | grep -qx "deploy/$env.yaml" || continue
  checked=1
  from=$([ "$env" = stg ] && echo dev || echo stg)
  if ! diff <(git show "$base:deploy/$env.yaml" | yq 'del(.image.tag)') \
            <(git show "$head:deploy/$env.yaml" | yq 'del(.image.tag)'); then
    echo "::error::deploy/$env.yaml: a promotion may only change image.tag"; exit 1
  fi
  tag=$(git show "$head:deploy/$env.yaml" | yq -r '.image.tag')
  [[ $tag =~ ^[0-9a-f]{40}$ ]] || { echo "::error::deploy/$env.yaml: image.tag must be a full git sha"; exit 1; }
  docker manifest inspect "$image:$tag" > /dev/null || { echo "::error::image $image:$tag not found"; exit 1; }

  # Capture first: `git log | grep -q` dies of SIGPIPE when grep exits early, and pipefail turns that into "no match".
  # Diff lines are indented ("+  tag: ..."), hence the [[:space:]]*.
  history=$(git log -p --format= "$base" -- "deploy/$env.yaml")
  if grep -qE "^\+[[:space:]]*tag: \"?$tag\"?$" <<< "$history"; then
    echo "$env <- ${tag::7}: rollback to a version that ran in $env before"
    continue
  fi
  health=$(curl -fsS --max-time 20 "https://$from.labse.ce.undip.ac.id/$project/healthz") \
    || { echo "::error::$from is not healthy, promote to $from first"; exit 1; }
  live=$(echo "$health" | jq -r .version)
  [ "$live" = "$tag" ] || { echo "::error::$from serves ${live::7}, not ${tag::7}. Promote to $from first."; exit 1; }
  echo "$env <- ${tag::7}: $from serves it and is healthy ($health)"
done
[ $checked = 1 ] || echo "no promotion in this change"
echo "gate passed"
