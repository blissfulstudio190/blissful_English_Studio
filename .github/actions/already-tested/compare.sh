#!/usr/bin/env bash
# A merge repeats tested code only if the pull request head already contained main
# (so its own test merge changed nothing) and the merge produced the same tree.
set -uo pipefail

tested() {
  local base head extra tree head_tree ahead file run passed unfinished
  read -r base head extra < <(gh api "repos/$REPO/commits/$SHA" --jq '[.parents[].sha]|join(" ")') || return 1
  [[ -n "$base" && -n "$head" && -z "$extra" ]] || return 1
  tree=$(gh api "repos/$REPO/commits/$SHA" --jq .commit.tree.sha) || return 1
  head_tree=$(gh api "repos/$REPO/commits/$head" --jq .commit.tree.sha) || return 1
  [[ -n "$tree" && "$tree" == "$head_tree" ]] || return 1
  ahead=$(gh api "repos/$REPO/compare/$base...$head" --jq .status) || return 1
  [[ "$ahead" == ahead ]] || return 1
  file=${WORKFLOW_REF%@*}; file=${file##*/}
  # The latest pull request run for that head must have passed, with no job skipped as a draft.
  read -r run passed < <(gh api "repos/$REPO/actions/workflows/$file/runs?event=pull_request&head_sha=$head&per_page=1" \
    --jq '.workflow_runs[0]|"\(.id) \(.conclusion)"') || return 1
  [[ "$run" =~ ^[0-9]+$ && "$passed" == success ]] || return 1
  unfinished=$(gh api "repos/$REPO/actions/runs/$run/jobs?per_page=100" \
    --jq '[.jobs[]|select(.conclusion!="success")]|if length==0 then "none" else map(.name)|join(",") end') || return 1
  [[ "$unfinished" == none ]] || return 1
  echo "Same files as $head, which passed $file on its pull request."
}

if tested; then skip=true; else skip=false; echo 'Not proven identical; tests will run.'; fi
echo "skip=$skip" >> "$GITHUB_OUTPUT"
