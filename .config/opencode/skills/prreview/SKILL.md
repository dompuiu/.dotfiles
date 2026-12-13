---
name: prreview
description: Review a GitHub PR or the current branch/worktree in herdr + tuicr, leaving draft tuicr comments (never published). Use when asked to review a PR, review your own branch before opening a PR, or when told to run /prreview.
---

# PR review

Target: a PR (URL, `owner/repo#N`, number) or nothing (current branch).

Be concise when reporting; sacrifice grammar for concision.

Two modes:

- **Mode A** — the target is empty: review the current branch/worktree
  (committed + uncommitted changes) against the primary branch.
- **Mode B** — the target is a PR (URL, `owner/repo#N`, or number): review
  that PR in a new herdr worktree.

tuicr always reviews a local git range (`-r`), never `tuicr pr`, so GitHub's
file-count limit on large PRs doesn't matter.

## Mode A: no argument

1. Find the primary branch. If the caller supplied a base branch, use it.
   Otherwise: `git symbolic-ref --short refs/remotes/origin/HEAD` (strip
   `origin/`); fall back to `main`, then `master`. Run
   `git fetch origin <primary>`.
2. If the current branch is the primary branch, stop and tell the user there is
   nothing to review.
3. `MB=$(git merge-base origin/<primary> HEAD)` (if the fetch failed because
   the branch is local-only, use `<primary>` instead of `origin/<primary>`).
   Repo root: `git rev-parse --show-toplevel`.
4. Open tuicr in a new tab of the current herdr workspace
   (`$HERDR_WORKSPACE_ID`, or the focused pane's workspace from
   `herdr pane list`). Herdr focus is global: `tab focus` and
   `tab create --focus` move every attached client, even across
   worktrees. Focus the tab only when the human is already in `<ws>`;
   otherwise select it inside `<ws>` and put their workspace back, so
   switching there later lands on tuicr:

   ```bash
   view=$(herdr workspace list | jq -r '.result.workspaces[] | select(.focused) | .workspace_id' | head -n1)
   created=$(herdr tab create --workspace <ws> --cwd <root> --label tuicr --focus)
   tab=$(printf '%s' "$created" | jq -r '.result.tab.tab_id')
   pane=$(printf '%s' "$created" | jq -r '.result.root_pane.pane_id')
   if [ -n "$view" ] && [ "$view" != "<ws>" ]; then
     herdr workspace focus "$view"
   else
     herdr tab focus "$tab"
   fi
   herdr pane run "$pane" "tuicr -r <MB>..HEAD -w"
   ```
5. Review the diff `git diff <MB>` (includes uncommitted changes) plus untracked
   files from `git status --porcelain`. Then follow **Review and comments**.

## Mode B: PR

1. Parse the PR number/repo. Run
   `gh pr view <N> --json title,headRefName,baseRefName` (do NOT request
   `files`; it fails on large PRs). Get the file list from git later.
2. Fetch the PR head: `git fetch origin pull/<N>/head:pr-<N>`.
3. Create a herdr worktree workspace:

   ```bash
   herdr worktree create --branch pr-<N> --base pr-<N> --label "PR <N>" \
     --no-focus --trust-repository
   ```

   Do not focus the new workspace: setup must not yank the human out of
   whatever worktree they are in. It appears in the sidebar; the tuicr
   tab is preselected there (step 6), so opening it later lands on tuicr.

   Note the returned `workspace_id` and worktree path. If the worktree already
   exists, use `herdr worktree open --branch pr-<N> --no-focus --trust-repository`
   instead. Set the upstream so `git pull` in the worktree fetches the latest PR
   commits (works for forks too):

   ```bash
   git -C <worktree> config branch.pr-<N>.remote origin
   git -C <worktree> config branch.pr-<N>.merge refs/pull/<N>/head
   ```

   If the worktree already existed, run `git -C <worktree> pull --ff-only` to
   update it.

4. In the worktree: `git fetch origin <base>` and
   `MB=$(git merge-base origin/<base> HEAD)`.
5. Start opencode (empty, no prompt) in the workspace's first-tab terminal pane:
   find it with `herdr pane list` (pane in workspace `<ws>`), then
   `herdr pane run <pane_id> "opencode"`. Skip if that pane already runs
   opencode.
6. Open tuicr in a second tab, using the same focus policy as Mode A
   step 4 (the new workspace is not the human's current one, so this
   preselects tuicr without moving them):

   ```bash
   view=$(herdr workspace list | jq -r '.result.workspaces[] | select(.focused) | .workspace_id' | head -n1)
   created=$(herdr tab create --workspace <ws> --cwd <worktree> --label tuicr --focus)
   tab=$(printf '%s' "$created" | jq -r '.result.tab.tab_id')
   pane=$(printf '%s' "$created" | jq -r '.result.root_pane.pane_id')
   if [ -n "$view" ] && [ "$view" != "<ws>" ]; then
     herdr workspace focus "$view"
   else
     herdr tab focus "$tab"
   fi
   herdr pane run "$pane" "tuicr -r <MB>..HEAD"
   ```
7. Review the diff `git diff <MB>..HEAD` in the worktree. Then follow **Review
   and comments**.

## Review and comments

1. Get changed files with `git diff --stat` / `--name-status` for the range
   above. Focus on non-deleted source changes, config/build/CI changes, dangling
   references to removed things (`git grep`), test coverage loss, flakiness,
   security, correctness bugs. Read the actual code before claiming issues.
2. Find the tuicr session slug with `tuicr review list` (run inside the
   repo/worktree; pick the newest session matching the range just opened; never reuse a
   slug from an earlier run). tuicr may
   not have created it yet: if missing, `sleep 2` and retry, up to ~30s.
3. Add draft comments with

   ```bash
   tuicr review add --session <slug> --username "<your model name>" \
     [--target-file <path> --line <n> [--side old]] "<comment>"
   ```

   - One review-level summary comment first: what the change does, how the
     pieces fit together, key risks.
   - Walkthrough: one comment per file/module/logical section (on its first
     changed line) explaining what happens there and why, so the reader
     understands the code. Group small related files where sensible.
   - Line comments on specific spots. Prefix important ones with
     `PAY ATTENTION:`, minor ones with `Nit:`.
   - Use `--side old` for lines in deleted files. Do NOT submit/publish the
     review to GitHub.

4. Tell the user tuicr may need reloading to see comments added after it
   started, then walk them through: setup summary, overview, per-module
   walkthrough, numbered "pay attention" items, minor items, short verdict.
