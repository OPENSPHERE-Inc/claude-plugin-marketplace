# Scratch root

Goal: a session that starts in a linked worktree puts its run files (working directories, design and review documents, results) in the main working tree's `.claude/tmp/`, and takes the sources from the tree it started in.

## Values

Fix both once, before the run creates a worktree, and do not compute them again: in a bare repository, `{scratch_root}` would come out differently inside the worktree.

- `{start_root}`: the output of `git rev-parse --show-toplevel`. It is the tree the session returns to.
- `{scratch_root}`: the output of `python3 {{plugin_root}}/scripts/lib/scratch-guard.py --main-root`, which prints the main working tree's root, or `{start_root}` when the repository has no main working tree git can name. On a non-zero exit, show its error and terminate the skill.

## When the two differ

Do the following before creating a branch, a worktree, or a run file to keep:

1. Call `ExitWorktree` with `action: "keep"`: a session isolated by `EnterWorktree` can write neither to `{scratch_root}` nor to another worktree. A `No-op` error means there was no isolation; go on after any other error too, since items 2 and 3 decide. When the call lifted the isolation, state on the console that the worktree remains and that this session is no longer isolated.
2. Run `cd '{start_root}'`, and confirm in a separate Bash call that `git rev-parse --show-toplevel` prints `{start_root}`.
3. Confirm that Write can create a file under `{scratch_root}/.claude/tmp/`, once `{{plugin_root}}/scripts/del-tmp.sh --dry` accepts the file's path, which it refuses under a symlinked `.claude`. In a run that can create a worktree, also confirm that a `cd '{scratch_root}'` lasts until the next Bash call, then return to `{start_root}`. Leave no trial file behind.

When `{start_root}` cannot be returned to or a confirmation of item 3 fails, show the error and terminate the skill: never put the run files under `{start_root}` instead. When the cause is that `{scratch_root}` is outside the session's working directories, tell the user to add it with `/add-dir` or to start the session there.

## Paths

- Resolve a default path under `.claude/tmp/` and a relative output path the user gave against `{scratch_root}`.
- Resolve a relative input file against `{start_root}` when it exists there, otherwise against `{scratch_root}`.
- Hold each as an absolute path, and quote it in Bash and in the arguments of a skill: it can contain spaces.
