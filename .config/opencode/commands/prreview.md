---
description: Review a GitHub PR in a herdr worktree + tuicr, leaving draft comments
agent: build
subagent: false
---

Review the pull request: $ARGUMENTS

Steps (be concise when reporting; sacrifice grammar for concision):

1. Parse the PR number/repo from the argument (URL, `owner/repo#N`, or number). Run `gh pr view <N> --json title,headRefName,baseRefName,files` to get context.
2. Fetch the PR head into the current repo: `git fetch origin pull/<N>/head:pr-<N>`.
3. Create a herdr worktree workspace from it:
   `herdr worktree create --branch pr-<N> --base pr-<N> --label "PR <N>" --focus --trust-repository`
   Note the returned `workspace_id` and worktree path. If the worktree already exists, use `herdr worktree open --branch pr-<N> --focus --trust-repository` instead.
   Then set the upstream so `git pull` in the worktree fetches the latest PR commits (works for forks too):
   `git -C <worktree> config branch.pr-<N>.remote origin && git -C <worktree> config branch.pr-<N>.merge refs/pull/<N>/head`
   If the worktree already existed, run `git -C <worktree> pull --ff-only` to update it.
4. Create a new tab in that workspace and start tuicr there:
   - `herdr tab create --workspace <ws> --cwd <worktree> --label tuicr --focus`
   - `herdr pane run <new pane_id> "tuicr pr <N>"`
   - `herdr tab focus <tab_id>`
5. Review the PR in the worktree: diff against `git merge-base origin/<base> HEAD`. Focus on non-deleted source changes, config/build/CI changes, dangling references to removed things (`git grep`), test coverage loss, flakiness, security, correctness bugs. Read the actual code before claiming issues.
6. Find the tuicr session slug with `tuicr review list` (run inside the worktree; slug like `gh:<owner>/<repo>/pr/<N>`). Add draft comments with
   `tuicr review add --session <slug> --username "<your model name>" [--target-file <path> --line <n> [--side old]] "<comment>"`
   - One review-level summary comment first (overview + key risks).
   - Line comments on the specific spots. Prefix important ones with `PAY ATTENTION:`, minor ones with `Nit:`.
   - Use `--side old` for lines in deleted files.
   Do NOT submit/publish the review to GitHub.
7. Tell the user that tuicr may need reloading to see comments added after it started, then walk them through the PR: setup summary, then numbered "pay attention" items, then minor items, then a short verdict.
