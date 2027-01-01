# creview

*[日本語版 README](README_ja.md)*

A multi-agent parallel code review workflow for Claude Code.

## Skills

| Command | Maps from | Purpose |
|---------|-----------|---------|
| `/creview:start` | `parallel-review` | Run a parallel code review of local changes or a GitHub pull request; produce a review document with metadata markers. |
| `/creview:triage` | `review-respond` (triage + estimate) | Triage and estimate the findings of a review document or of a GitHub pull request's comments; persist `triage` / `estimate` into the document. |
| `/creview:respond` | `review-respond` (fix) | Fix Will-Fix / Maintain / Alternative findings, the code first and then the documentation; review the AI-facing prompt files the fixes create or change; verify the build and test how those prompt files are interpreted; persist `status`. |
| `/creview:resolve` | `review-resolve` | Verify the resolutions of a review document's findings or of a GitHub pull request's comments against the source; persist `verification`. |
| `/creview:rounds` | `review-rounds` | Automatically iterate start → triage → respond → resolve across rounds. |

Every command requires a session started at the repository root, with or
without `--worktree`; started from a subdirectory of the repository, it stops
with an error. The root of a linked worktree works as well; see
[Starting in a linked worktree](#starting-in-a-linked-worktree).

`.claude`, `.claude/tmp`, and `.claude/worktrees` in the main working tree must not be symbolic
links or, on Windows, NTFS junctions, even ones pointing inside the project: the bundled scripts
refuse them with an error. To share configuration across working trees, keep it in `~/.claude/`
instead.

`review-respond` was split into two skills. Run `/creview:triage <doc>`
first; review the persisted decisions in the document; then run
`/creview:respond <doc>`. There is no confirmation prompt inside either skill —
the split itself is the review gate. `/creview:respond` keeps the `--commit`
option.

The review document records the branch the review ran on in a
`- **Branch:** {branch}` header bullet, for a review of local changes as well.
Run on their own while that branch is not checked out, `/creview:triage`,
`/creview:respond`, and `/creview:resolve` work in a temporary worktree on it,
where `/creview:respond` commits its fixes to that branch. The worktree has
only the branch's commits, so for a review that covered uncommitted changes,
commit them first, or run the skills with that branch checked out and the
changes still in the working tree. The header bullets are described in full
after the pull request review below.

`/creview:start` takes an `--adversarial` option (default OFF) that runs the
reviewers in adversarial mode, where every Critical / Major finding must state
a concrete failure scenario; `/creview:rounds` accepts the same flag and passes
it through to `/creview:start`. By default, adversarial mode reviews
documentation text, the documentation files and the prose comments defined with
the documentation stage of `/creview:respond` below, by the usual review rules,
without the adversarial stance; it stays in the review. Every change to a
documentation file is a change to documentation text. In any other file, each
changed part is judged on its own: within one source file, a change to a prose
comment gets the usual rules and a change to the code the adversarial stance.
The `--strict-docs` option (default OFF) of `/creview:start` applies the
adversarial stance to documentation text as well. Without `--adversarial`, it
changes nothing. `/creview:rounds` passes `--strict-docs` through to `/creview:start`
and also applies it to its round loop, as described below.

`/creview:triage` is adversarial
unconditionally: the triage sub-agent proposes a verdict, the findings are
split into batches of up to eight and three challenge sub-agents per batch
independently argue the opposite where they can, and an adjudication sub-agent
decides the final verdict. A proposed verdict is overturned only when at least
two of its own batch's three challenges call for it and the adjudicator
confirms the facts they cite.

`/creview:start` also bounds how much diff a single reviewer owns. When the
change exceeds 800 changed lines or 20 changed files, the scope-analysis
sub-agent partitions the changed files into at most eight cohesive review
scopes of up to 400 changed lines / 10 files each and picks reviewers per
scope, so a large change is reviewed slice by slice rather than sampled by
reviewers that stop exploring once they have produced a few findings. A
smaller change stays a single scope.

Every changed file is assigned to reviewers, including a change with no added
or removed lines, such as a binary file, a mode change, or an empty file added
or deleted. A change that touches no file launches no reviewer and yields a
review document with only its header and no severity sections. For a binary
file the diff states only that it changed. The scope-analysis sub-agent picks the
reviewers for such a file from what uses the file in the source as well as
from its extension, and each reviewer judges from that context and its own
perspective whether the file needs review, for example whether an updated
image changes a web page's layout or lacks the resolution its target DPI
needs, and reads the file when it needs review. A reviewer can view an image,
but judges other binary formats, such as fonts or archives, from their uses
only.

Git also treats as binary a text file with a NUL byte in its first 8,000 bytes
and a path that `.gitattributes` marks `binary` or `-diff`, so the diff does
not show its content. A reviewer reads such a text file in full and reviews it
as text, whatever uses it; for a modified one, whose changed lines the diff
does not show, it also reports as a finding that the change could not be
located. It reports the same finding when it cannot view such a file in full,
whether the file is added or modified.

In a review of a pull request, described below, the diff also has a separate
section with the changes of text that git treats as binary for a NUL byte. In
it, control characters other than tabs and line breaks, and bytes that are not
UTF-8, are written as `\xNN`. The reviewers review the changed lines of a file
shown there like any other change, and do not report that its change could not
be located. Finding such text is a best effort. The section leaves out, among
others:

- a file with a version, before or after the change, that is larger than 1 MiB
  or starts with a UTF-16 byte order mark;
- a file with a version in which, NUL bytes aside, such control characters and
  bytes make up more than 5% of the characters;
- a file that the merge base's `.gitattributes` marks `binary` or `-diff`.

A text file left out is read in full and reported as described above.

`/creview:start` also takes a GitHub pull request URL
(`https://{host}/{owner}/{repo}/pull/{number}`) as its review target and then
reviews that pull request: the diff from its merge base to its head commit.
The pull request must be open, its repository on its host must be a remote of
the current clone, and the GitHub CLI (`gh`) must be authenticated for that
host. Reviewing a pull request requires Git 2.41 or later; with an older Git
the run stops with an error. `--base` and `--range` cannot be combined with a
pull request URL.
The diff is taken without rename detection, with the `.gitattributes` of the
merge base, and with every change of the commit a submodule points to, so
neither an exact rename nor the pull request's `.gitmodules` or `.gitattributes`
can hide a change from the reviewers. For a submodule, the diff shows only its
old and new commits, not the changes to the files inside it. A reviewer reads
a text file whose changes the diff shows only as binary from the checked-out
pull request.

`--since {commit}` narrows a pull request review to the changes since that
commit, given as its full SHA, which the pull request's head must contain.
When the pull request merged its base branch since then, the diff starts from
that commit with the base's changes merged in, so that it leaves out what the
merge brought in and keeps how the pull request resolved a conflict and any
base change the merge dropped. A file that the merge left conflicted without
conflict markers, such as a binary file or one the base deleted, has its diff
start from the base's version, or from no file when the base deleted it, so the
diff also shows the pull request's earlier changes to that file. A file the
base deleted thus shows as added in full. When the range changes no file, the
description and CI reviewer described below still runs, unless `--code-only` is
given.

`--code-only` runs only the code reviewers, and `--pr-only` runs only the
description and CI reviewer described below. With `--pr-only`, that reviewer
reviews the pull request's whole diff, and `--since` cannot be given. Given
together, the two options count as neither.

- When HEAD is the pull request's head commit, the working tree is reviewed
  in place; uncommitted changes to tracked files stop the run with an error.
- Otherwise the head commit is checked out, detached, in a temporary worktree
  under the main working tree's `.claude/worktrees/`, with git hooks and the
  filter drivers of your git configuration disabled, Git LFS smudging skipped,
  and symbolic links checked
  out as plain files holding the link target. The worktree and everything in it
  are removed, with hooks and filter drivers disabled again, at the end of the
  run. It belongs to this run only and is unrelated to `/creview:rounds --worktree`.
  - The review document and the working directory stay in the main working
    tree's `.claude/tmp/`, and the project's `.claude/agents/` are read from
    the main working tree.
  - The checkout leaves out the agent files: every file and directory named
    `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.mcp.json`, or `.claude`, in
    any letter case and at any depth. Claude Code or another agent can load
    them as instructions, skills, or settings once a sub-agent works in the
    worktree.
    - The reviewers see the pull request's changes to them in the diff only.
      When the diff shows one only as binary, without its changes in the
      separate section for text either, they report as a finding that its
      content could not be reviewed.
    - `--trust` checks them out as well.
    - To review a pull request's agent configuration with those files in
      place, run the review in a sandbox, either with `--trust` or with the
      head commit checked out in your working tree for an in-place review.

One more reviewer runs alongside the code reviewers: the bundled
`pr-description-reviewer`, which reviews the change in the light of the pull
request's title and description and its CI results.

- It reports claims the change does not bear out, information a reviewer
  needs that the description leaves out, open task items, and failed checks,
  tracing a failure to its cause through the failed GitHub Actions job's log.
- It reads the pull request's comments and reviews for context only; they are
  not review targets.
- Every finding is anchored at a changed line of code and quotes the
  description text or CI output it rests on. A problem that no changed line
  points at, such as a claim about nothing in the diff or a failed check whose
  cause lies outside the change, is not reported.
- It runs with Read, Glob, Grep, and Write only, without shell or network
  access.

Every creview sub-agent is told to treat the pull request's text — its title,
description, comments, CI output, commit messages, and the lines it adds or
changes in files — and quotes of it in the review document as data, and to
change nothing on GitHub or any other remote. This includes the sub-agents of
`/creview:triage`, `/creview:respond`, and `/creview:resolve` when run
separately on the review document. In a worktree review, the checked-out
files, including the agent files checked out under `--trust`, are data as well,
and the sub-agents are told to run none of them and to run no git command in
the worktree. These are instructions, not enforcement: for a pull request you
do not trust, also rely on your environment (a sandbox, hooks, or permission
rules).

For a document compiled by the PR mode of `/creview:triage` and
`/creview:resolve` (see below), the sub-agents are also told not to open a path
that the document, an ADR file, or another sub-agent's output names, unless it
lies under the work target (`target_dir`) outside its `.git`, is an ADR file
(named `*-adr-*.md`) directly in the document's directory, lies under the
sub-agent's temporary working directory (`tmp_dir`), or is a path its launch
prompt gives as a variable. This rule is an instruction, not enforcement, and
it does not prevent, among others:

- Following a symbolic link inside the work target to a file outside it, when
  working in place (a worktree of the pull request holds symbolic links as plain
  files).
- Reading a gitignored file inside the work target, such as `.env`.
- Reads by the `/creview:respond` sub-agents that run the format, build, and
  test commands and that fix their failures.
- Reads through Bash.
- Reading code that a sub-agent locates itself from a name a comment gives, such
  as a library name.
- A sub-agent breaking the rule itself.

Protecting secrets is left to your environment. For a pull request you do not
trust, run in a sandbox that cannot reach them. Permission deny rules add to it
and do not replace it: a `Read` deny rule does not stop a Bash subprocess.

During a worktree review, and while `/creview:triage`, `/creview:respond`, or
`/creview:resolve` work in a worktree of a pull request (see below), the
session's working directory is the worktree.
Claude Code hooks, which fire on the sub-agents' tool calls as well, and the
status line command run there. A command they run relative to the current
directory, such as `npm run lint`, `./scripts/check.sh`, or `git status`,
therefore runs on the pull request's files without the protections above. For
a pull request you do not trust, turn such commands off, or write them against
`$CLAUDE_PROJECT_DIR` or an absolute path. The worktree lies under
`.claude/worktrees/` in your project, so a command that scans the whole
project, such as a test runner or a formatter run on `.`, must also leave that
directory out.

The review document records the pull request in a header bullet of the form
`- **PR:** {url} (head {head_sha}, base {merge_base})`, and the branch the
review ran on in a `- **Branch:** {branch}` bullet. A worktree review runs on a
detached HEAD and records no branch. Nor does a review of a commit range, or
of a branch named as the review target, that ends at a commit other than HEAD.
A branch whose name has a character other
than a letter, a digit, `_`, `.`, `/`, `+`, `@`, or `-` is never recorded.
A `- **Trust:** on` or `off` bullet
records whether the reviewed tree had the agent files: `on` for an in-place
review or a worktree review with `--trust`, `off` for a worktree review without
it. Run on their own, `/creview:triage`, `/creview:respond`, and
`/creview:resolve` locate the document's code from the PR and Branch bullets:

- With a Branch bullet, they work in place when that branch is checked out,
  and otherwise in a temporary worktree on that local branch under the main
  working tree's `.claude/worktrees/`.
  - Without a local branch of that name, for example after the branch was
    deleted or for a review run in another clone, they stop with an error;
    create the branch again, such as from its remote branch, and rerun the
    skill.
- With a PR bullet only, they work in place when HEAD contains the head
  commit, and otherwise in a temporary worktree at the head commit.
  - For that worktree, the pull request must still be open with that head
    commit, which they check with `gh`; review an updated pull request again.
- With neither, as for a review on a detached HEAD or of a commit range or
  branch that ends at a commit other than HEAD, they work on the current
  working tree: check out the reviewed code before running them.

A worktree for a document with a PR bullet holds the pull request's code and
is checked out like a worktree review: git hooks and filter drivers disabled,
Git LFS smudging skipped, symbolic links as plain files, and the agent files
left out unless the Trust bullet is `on`. Run on a document, the three skills
take no `--trust`: following the Trust bullet, they work with the files the review had, and a
document without one counts as `off`. To work with the agent files, review the
pull request again with `--trust`. Their sub-agents are told what a worktree
review's sub-agents are told, except that `/creview:respond`, which fixes,
builds, and tests the code, is not told to leave the files unrun and git
unused. It runs the pull request's code as it does in place, in the git and
build ways listed below other than the checkout itself: its own git commands,
such as `git status` and `git commit`, run the hooks, filter drivers, and
`core.fsmonitor` listed there, and its build and tests run the pull request's
build scripts and tests. It takes the format, build, and test commands from the
main working tree's `build-format.md`, `CLAUDE.md`, or `README.md`, not from
the pull request's files. What `CLAUDE.md` requires of each finding's fix, such
as the documentation to update along with it, likewise comes from the main
working tree's `CLAUDE.md` and the files it points to there.

In a worktree, `/creview:respond` turns `--commit` on. For a document with a
PR bullet only, it commits to a local branch `creview-pr-{number}`, which it
creates at the head commit or uses when the branch already points there, and
it records that branch in a Branch bullet, so later runs work on the fixes.
Pushing the branch to the pull request is left to you. Run in place on a
branch for such a document, it records that branch the same way. With Trust
`off`, a finding whose fix needs a left-out agent file stays unfixed, and the
summary lists it with the reason. Whether a fix needs one is judged from the
finding before the fixes start. An edit to a left-out file that comes up only
during a fix is not made, and the finding's `Status:` names it, as described
below for the two fix stages of `/creview:respond`. To handle such findings as
well, review the pull request again with `--trust`.

At the end the worktree is removed and its branch kept; a worktree with
uncommitted changes is kept and its path reported. A worktree for a document
with a PR bullet is kept by `/creview:respond` only: `/creview:triage` and
`/creview:resolve`, which do not change the code, remove it and everything in
it without checking for changes. When `/creview:respond` removes such a
worktree, a change to a file that is a symbolic link in the pull request, which
the worktree holds as a plain file, counts as an uncommitted change although
`git status` does not show it, and such a file it cannot examine (on Windows,
one whose path is not UTF-8 or is past MAX_PATH) keeps the worktree as well;
the error names those files. Like the
`/creview:rounds --worktree` worktree described below, the worktree is a fresh
checkout without gitignored dependencies, virtual environments, build
directories, `.env`, or the contents of submodules, so `/creview:respond`'s
build and tests must pass without them. Git also refuses to remove a
worktree in which submodules were initialized, so such a worktree is kept and
reported as well; as its error says, check that neither the worktree nor its
submodules hold changes or commits to keep, then remove it with
`git worktree remove --force -- <path>`. The review document, the
working directory, and the project's `.claude/agents/` and `.claude/rules/`
stay in the main working tree. A branch checked out in another worktree, such
as one that `/creview:rounds --worktree` kept, cannot be checked out again:
start a session at that worktree's root and run the skill there. A worktree
under `.claude/worktrees/` that one of the three skills kept for its
uncommitted changes or initialized submodules is the exception: commit or
discard its changes, remove it with the `gh-pr.py remove` command the error
names (following that command's error when it refuses), and run the skill
again. Neither recovery above applies to a worktree for a document with a PR
bullet: it holds the pull request's code, and git run in it can run the pull
request's hooks and filters. Whatever kept such a worktree, run no git in it;
copy out what to keep, then remove it by running
`git worktree remove --force -- <path>` in the main working tree.
Run on their own, the three skills stop with an error in a session started in a
pull request worktree that creview added. Run by `/creview:rounds`, they create
no worktree and work where the round works.

A checkout in your working tree has none of a worktree review's protections,
and the pull request's code can run, for example in these ways:

- Git runs hooks and filter drivers, starting with the checkout itself.
  - With a relative `core.hooksPath` (such as `.husky/_` or `.githooks`), the
    hooks come from the pull request's tree: the checkout runs its
    `post-checkout` hook, and `/creview:respond --commit` its `pre-commit`
    hook.
  - A hook manager installed in `.git/hooks/`, such as pre-commit, lefthook, or
    Husky v4, reads its configuration from the pull request's tree
    (such as `.pre-commit-config.yaml`, `lefthook.yml`, or `package.json`), so its hooks
    run the commands the pull request writes there, even without a
    `core.hooksPath`.
  - With a relative `core.fsmonitor`, git commands such as the checkout and
    `git status` run the pull request's version of that script.
  - The pull request's `.gitattributes` chooses which filters run.
- Claude Code can load the pull request's `CLAUDE.md`, `CLAUDE.local.md`,
  `AGENTS.md`, `.mcp.json`, and `.claude/**` as instructions, skills, or
  settings, along with the files they import through `@` references.
- `/creview:respond` runs the format, build, and test commands, and with them
  the pull request's build scripts and tests.
  - Without a `build-format.md`, it takes those commands from the checkout's
    `CLAUDE.md` or `README.md`.

creview assumes that, before you run it, you have checked the repository and
the pull request and trust them. The ways listed above and a worktree review's
protections only support that decision: they do not cover every way the pull
request's code or instructions can take effect, and they cannot guarantee that
a repository or pull request fetched from the network is safe. Keep the agent
safe through your environment, such as a sandbox and permission rules, and
check out a pull request you do not trust, and run `/creview:respond` on it,
only in a sandbox.

`/creview:triage` and `/creview:resolve` also take a GitHub pull request URL
in place of a review document. They first compile a review document from the
pull request's comments, then run on that document as usual. The requirements
are an open pull request whose repository is a remote of the current clone, an
authenticated `gh`, and no uncommitted changes to tracked files when HEAD is its
head commit. Git 2.41 or later is required only by `/creview:resolve` working in
a worktree of the pull request; with an older Git it stops with an error after
compiling the comments. `--base` cannot be combined with the URL. The document's
Trust bullet records `on` when `--trust` is given or when the skill runs in place
with HEAD at the head commit, and `off` otherwise. A worktree a skill makes for
the document has the agent files only when it is `on`.

- The bundled `pr-comment-compiler` turns inline review comments, review bodies,
  and conversation comments that point out a problem in the code or ask for a
  change into findings.
  - It leaves out approvals, questions that state no problem, CI and bot status
    reports, and passages of a review body or conversation comment that only
    report the state of a finding raised in another comment.
  - It restates each finding in your chat language, with a severity from the
    consequence the comment describes.
  - A reply claiming that a problem is fixed stays in the finding as an
    unverified claim.
  - It runs with Read and Write only, without shell or network access.
- `/creview:triage` leaves out threads marked resolved on GitHub before the
  compilers read them, and reports how many.
  - The pull request's author can mark a thread resolved too; `/creview:resolve`
    with the same URL verifies those threads against the code.
- `/creview:resolve` includes those threads and verifies every finding against
  the code, with no triage or fix before it.
  - A finding is `✅ Verified` when the code does not have the problem and
    `💬 Feedback` when it still does, or when the code the finding describes cannot
    be located or the finding does not show whether the problem exists.
  - Run `/creview:triage` on the document to take the `💬 Feedback` findings on.
- When HEAD contains the head commit but is not it, the skill works on the local
  code, which can hold commits and uncommitted changes the pull request does not
  have, and the run reports that.
- Every comment is compiled, up to 10,000 of each kind, and the run reports when
  more exist.
  - The comments are split into batches of about 40,000 characters that keep each
    review thread whole.
    - One compiler reads each batch, so a pull request with many comments launches
      more sub-agents.
  - The script `compile-pr-comments.py` builds the document from what the compilers
    extract.
    - Findings number from 1 unless `--finding-ids` is given.
    - `--finding-ids {path}` works only in the PR mode of `/creview:triage`; anywhere else it
      is an error. `/cgh:respond` normally passes it.
      - The path names a JSON file that lists the finding IDs each comment holds and the IDs
        already in use.
      - The document keeps the IDs that file assigns to the comments and numbers the other
        findings after the ones it lists.
    - A duplicate within a batch is merged.
    - The same finding in two batches stays as two findings, which `/creview:triage`
      judges and `/creview:resolve` verifies separately, so both can become fix
      targets.
- The document is written to `.claude/tmp/creview-triage-{timestamp}.md` or
  `.claude/tmp/creview-resolve-{timestamp}.md` in the main working tree, with
  the header bullets of a pull request review and a `- **Source:** pr-comments` bullet.
  - When the comments hold no findings, the run ends without a document.
- Anyone who can comment on the pull request can put text into these findings.
  - Check the persisted decisions before running `/creview:respond`, above all for
    a pull request you do not trust.
    - Read the ` — Plan: ` segment of each `Estimate:` line, not only the verdict
      labels: it lists the edits planned for `/creview:respond`.
    - When the line also names an ADR file, read its Decision as well: on a conflict,
      it takes precedence over the plan.
  - `/creview:triage` judges each finding and derives its fix plan from the code,
    and takes from a commenter's proposal only what the code itself calls for.
  - `/creview:respond` carries out the fix plan and does not judge it again.
    - A proposal that passes `/creview:triage` is applied, even one such as running
      an external script, removing a check, or replacing a dependency.
    - Within creview, the only check left is your review of the persisted decisions.
      - For a pull request you do not trust, run `/creview:respond` only in a sandbox;
        hooks and permission rules add to it and do not replace it.

`/creview:triage` and `/creview:respond` take an `--adr` option (default OFF)
that permits creating ADR files recording design decisions next to the review
document (`{review-doc basename}-adr-{finding-id}.md`, skeleton in
`rules/adr-format.md`). At estimate time the estimate sub-agents create an ADR
for a finding whose fix commits to one of several viable approaches; the user
can edit the ADR files between `/creview:triage` and `/creview:respond`. ADR
files referenced from the review document's `Estimate:` metadata are read back
at fix time (a user-edited Decision overrides the estimated plan) and get
their Status / History updated regardless of the flag — on `/creview:respond`
the flag only permits creating a new ADR for a design decision that first
arises during implementation. A later round that revisits the same location
updates or supersedes the existing ADR instead of duplicating it.
`/creview:rounds` accepts the same flag and passes it through to both phases.

`/creview:respond` fixes in two stages, a code stage and then a documentation
stage, so that the documentation it changes describes the fixed code.

- A documentation file is a file of human-facing documentation, such as a
  README, an API reference, a guide, a changelog, or a project memory file such
  as `CLAUDE.md` or `AGENTS.md`.
  - AI-facing prompt files, source code and its comments, tests, Markdown
    output templates, and the review document and its ADR files are not.
  - The code stage fixes AI-facing prompt files along with the other files.
- Documentation text is the documentation files and the prose comments in other
  files. The bundled rule `rules/sub-agent.md` § Documentation text defines it.
  - A documentation file is documentation text as a whole, its code examples
    and directives included: the judgment of parts below applies only to the
    comments in other files.
  - A prose comment is a part of a comment that only people read, such as the
    text of a comment or a docstring, or the description in a doc block.
  - Each part is judged on its own, by what reads it in the project.
    - A part that a tool of the project reads and acts on is code, such as a
      directive to a compiler or a linter, a type a type checker reads, or an
      example a test runner runs.
    - Neither generating an API reference from the comments nor a check of
      only the text's form, such as a spell check, makes a part code.
  - A `TODO` or `FIXME` in a comment, and a follow-up a comment promises, are
    prose comments. Commented-out code is not.
  - AI-facing prompt files, and templates an AI agent fills, hold no prose
    comment.
  - A part that cannot be told to be for people counts as code.
  - The stages still divide the work by documentation files: the code stage
    fixes prose comments along with the code around them.
  - Without `--strict-docs`, adversarial mode and `/creview:rounds` treat
    documentation text leniently, as described with each.
- A finding's fix requirements are the changes that its fix plan, the Decision
  of its ADR, its last verification when that is `💬 Feedback`, and a fix
  policy given to `/creview:rounds` ask of its fix.
  - When the fix plan is empty, the approach derived from the finding takes its
    place.
  - Where they conflict, the fix policy prevails over the others, the ADR's
    Decision over the plan and the `💬 Feedback` verification, and that
    verification over the plan.
- Before fixing, the skill decides from each finding's fix requirements whether
  its fix edits documentation files, other files, or both.
  - It judges only from what they state and the paths they name, without
    reading the source or `CLAUDE.md`, and does not look ahead for
    documentation that the fixes will leave out of date.
  - An edit of a file whose kind that judgment leaves unclear counts as an edit
    of both kinds.
    - Both stages then fix the finding, and each stage edits the file when it
      is of that stage's kind.
  - A finding whose fix requirements show neither counts as editing other
    files.
- The code stage edits the files other than documentation files, with the fixes
  of different triage assignees in parallel.
  - It is skipped when only documentation fixes are planned.
- The documentation stage runs after the whole code stage has finished, and
  only when documentation fixes are planned or the code stage has left a
  documentation edit of a fix unmade.
  - Such an edit is one that a fix planned to edit other files only needs,
    such as a README update that `CLAUDE.md` requires along with a code change.
  - The documentation stage then fixes that finding as well.
  - The same triage assignees fix the documentation, one assignee at a time.
  - They read the fixed code in the working tree.
    - A diff of the working tree against HEAD shows them where the code
      changed; when the diff cannot be made, they go on without it, and no
      warning is given.
  - Within each finding's scope, they make the edits that fall on documentation
    files, among those its fix requirements call for and those that `CLAUDE.md`
    requires along with them.
    - What `CLAUDE.md` requires includes updating a translation, and updating a
      README to match a code change.
    - They look for no other documentation to edit.
  - Under `▶️ Maintain`, where an edit states what the code does, it states
    what the fixed code does.
    - Where the fix requirements ask for a different statement, the fix follows
      the code and records the difference in the finding's `Status:`.
  - Under `🚧 Alternative`, the fix only adds a FIXME and leaves the existing
    text as it is.
- A finding's ADR is updated, or created under `--adr`, by the code stage.
  - When the finding's fix is planned to edit documentation files only, the
    documentation stage does it instead.
- An edit of a fix that its stage cannot make, and that no other stage makes for
  that finding, is not made; the finding's `Status:` names the file and the
  change it needs.
- A finding fixed in both stages gets one `Status:` line that describes both
  fixes.
- With `--commit`, a finding's documentation files go into the commit of its
  triage assignee's fixes, as its other files do.
  - A file that another assignee's fixes also changed goes into the final
    commit.

Documentation that the code fixes leave out of date, but that neither a fix
requirement nor what `CLAUDE.md` requires along with a fix asks to change,
stays as it is in that run.

- A fix that notices such documentation names it in the finding's `Status:`.
- When `/creview:resolve` sends the finding back with `💬 Feedback`, the change
  that verification asks for becomes part of the re-fix's fix requirements, and
  a documentation change it asks for is made in the documentation stage.

No step of `/creview:respond` reviews the documentation against the code.

- The comment review and the prompt review that follow the fixes do not check
  the documentation against the code.
- When a build, test, or interpretation-test fix changes the code after the
  documentation stage, that stage does not run again.
- `/creview:resolve` verifies each finding's fix only, and does not check other
  documentation against the code.
- Under `/creview:rounds`, the next round's review covers the documentation
  along with the other changes.
  - Without `--strict-docs`, a round whose fixes changed only documentation
    text is the last, so no later round reviews those fixes.

When the fixes of `/creview:respond` create or change an AI-facing prompt file,
two more checks examine that file; otherwise the skill runs without them. An
AI-facing prompt file is an agent definition, a SKILL.md, a slash command, a
rule, or a prompt template a skill has an agent read. `CLAUDE.md`, `AGENTS.md`,
Markdown output templates, prompt strings embedded in source code, and READMEs
are not. These checks start only when the fixes change at least one `.md`
file, so a fix that changes only prompt templates in other formats gets neither
of them. Once started, they check every AI-facing prompt file the fixes created
or changed, whatever its format.

- After the bundled `comment-sensei` reviews the comments the fixes added or
  changed, the bundled `prompt-sensei` checks the parts of those files that the
  fixes created or changed against the bundled rule
  `rules/prompt.md`, fixes the violations it finds, and compresses the text.
  - It keeps what each prompt asks an agent to do and what each fix established,
    including a FIXME an Alternative fix inserted.
  - The only file it may add is a skill's Markdown output template that it moves
    out of the SKILL.md into the skill's `templates/`.
- Alongside the format, build, and test verification, an interpretation test runs
  on each of those files. The bundled `prompt-tester`, which has Read, Glob, and
  Grep only and no context of the run, answers a checklist about the file from
  the prompt alone.
  - An item it cannot answer fails the test. A sub-agent then edits the file so
    that the prompt answers the item, in the same loop that fixes build and test
    failures.
  - The loop makes at most five attempts, shared by the build, the tests, and the
    interpretation test. After the first attempt, only the files that did not pass
    or were fixed since are tested again.
- A file is reported as untested when its tester cannot run, for example when the
  nested sub-agent spawning depth is too small or the concurrent sub-agent cap
  refuses every launch, or when no result comes back.
- The summary gives the prompt review's counts and the interpretation test's
  result, and a warning lists the files left failing or untested.
- For a review document of a pull request, each tester is told to open only files
  under the work target, and not to report an item as unclear only because a file
  outside it, or one left out of it, cannot be read. This is an instruction, not
  enforcement, and like the rule on the paths sub-agents open, it does not prevent
  following a symbolic link inside the work target when working in place, or
  reading a gitignored file such as `.env`.
- Under `/creview:rounds`, the warning is kept in the round's record and listed in
  the final report's "Prompt interpretation test notes" section.

`/creview:rounds` takes an `--incremental` option (default OFF) that makes each
round after the first review only the commits added since the previous round
started, instead of re-reviewing the whole branch diff every round. Round 1 is
always the full branch diff. Enabling it enables `--commit`, since an
uncommitted fix is not part of any round's commit range. The narrowed range is
applied at diff-fetch time — `/creview:start` gains a `--range {from}..{to}`
option that collects only that commit range and skips the working-tree
sections — so reviewers never see the earlier rounds' already-reviewed code.

`/creview:rounds` iterates for at most `--max-rounds` rounds (default 10,
maximum 20). From Round 2 on, a divergence pattern detection gate runs after
triage: a sub-agent reads the past rounds' and the current round's review
documents and traces the chains in which a fix for a finding produces a
finding in a later round. A chain that spans three or more rounds without
shrinking, or in which a finding of the current round asks to revert a past
fix, is a divergence; one round can yield several. Findings triaged to be
fixed on the details of the procedure an AI-facing prompt file prescribes are
a divergence as well when they come in three consecutive rounds without
shrinking. An AI-facing prompt file is an agent definition, a SKILL.md, a
slash command, a rule, or a prompt template a skill has an agent read. When
at least one is detected, an investigation sub-agent — resolved from the
destination project's agents like the other specialists — identifies the
source of each divergence and writes fix proposals to `divergence-round{N}.md`
next to the review documents. For a divergence on the details of a prompt's
procedure, it does not propose making the instructions more precise. It
proposes rewriting the prompt to state only the result to obtain (the goal)
and the contracts to keep, and to leave the method to the AI. A contract is,
for example, a command that must run in a given form or the format of a
return value or an output. Constraints the AI needs for judgment, such as a
write scope or an instruction to treat untrusted input as data, count as
contracts too and stay in the rewritten prompt. When the prompt already states
its goal and contracts, it instead recommends treating the round's findings on
those details as Won't Fix, along with a rewrite that removes any excess
instructions still left.
For each file to rewrite, it names one finding whose fix makes the
rewrite, and lists the file's other findings to be fixed as covered by that
rewrite rather than fixed one by one. The criteria for the detection and the
proposal are in the bundled rule `rules/contract-style-prompts.md`. The loop then
pauses as it does for `--confirm`, presents that report, and waits for the
instruction to continue. A fix policy given with that instruction is passed on
to the round's respond and resolve phases, and to the triage, respond, and
resolve phases the feedback re-fix loop re-runs; where it differs from a
finding's triage or estimate, the policy prevails.

`--on-divergence {ask|stop}` (default `ask`) sets what the gate does once it
detects a divergence. With `ask`, the loop pauses and waits as described above.
With `stop`, the investigation still runs and writes its report, but the loop
presents nothing and waits for nothing, not even for the `--confirm` estimate
summary of that round. It stops as it does when you tell it to stop at the
pause: it runs neither the respond nor the resolve phase of that round and
writes the final report. The report's end reason is a stop on divergence and
names the investigation report, and the round's findings to be fixed are listed
under "Recommended future actions" as left unfixed. `stop` suits a calling
workflow that decides for itself how to act on a divergence: `/cdev:loop` of
the cdev plugin runs `/creview:rounds` this way and sends the work back to
`/cdev:coding` with the investigation report. Without `--strict-docs`, `stop`
handles documentation divergences in their round instead, as described next.

Without `--strict-docs`, fixes of documentation text do not keep the round loop
going, and documentation divergences do not stop it under
`--on-divergence stop`:

- A round whose fixes changed only documentation text ends the loop, as a
  round whose fixes changed no source code does.
  - A run of `/creview:respond` counts as changing only documentation text
    when it fixed at least one finding and every fix target of the run is a
    fix of documentation text alone.
    - A fix target planned for the documentation stage alone is one.
    - A fix target planned for the code stage is one only when two judgments
      both find that it edits documentation text alone. A judgment that cannot
      tell finds that it does not.
      - Before fixing, the skill judges from the fix requirements whether every
        edit they call for is to documentation text.
      - After fixing, the fix reports whether every edit it made was.
  - A `🚧 Alternative` fix only adds a FIXME comment unless its fix
    requirements call for another change. A round whose fixes only add FIXME
    comments, in files other than AI-facing prompt files and templates an AI
    agent fills, can therefore end the loop as well.
  - Edits that the comment review or the prompt review makes after the fixes
    do not count as fixes here, and a run that tried to fix a build or test
    failure does not count as changing only documentation text.
- A documentation divergence is one in which the problem of every finding lies
  only in documentation text. The investigation report marks each divergence
  as one or not.
- Under `--on-divergence stop`, a round with documentation divergences fixes
  them in the round.
  - The round's respond and resolve phases, and the phases the feedback re-fix
    loop re-runs, get a fix policy: for each documentation divergence, apply the
    report's recommended fix proposal through the findings of the round that the
    proposal names to carry it, and leave the divergence's other findings of the
    round unfixed.
  - At the `--confirm` estimate summary, the round counts as a round without a
    divergence. A fix policy you give there prevails over that one.
  - When every divergence of the round is a documentation divergence, the round
    goes on as usual, and the loop then continues or ends by the usual
    conditions. When the investigation returns no report, the round goes on
    without the fix policy.
  - When the round also has other divergences, its respond phase fixes only the
    findings that carry the documentation divergences' fix proposals and leaves
    its other findings to be fixed unfixed. Its resolve phase runs, the feedback
    re-fix loop does not, and the loop then stops on divergence. When the
    investigation returns no report, the round stops before its fixes, as with
    `--strict-docs`.
  - The completion report names each such round with its investigation report,
    or says that none was returned.
- With `--on-divergence ask`, a documentation divergence pauses the loop as any
  other divergence does.

With `--strict-docs`, the round loop treats documentation text as it treats
code.

When a phase stops on an error, `/creview:rounds` stops there and writes no
final report. Such an error is, for example, a script that fails or a sub-agent
that returns the wrong `template_id` twice in a row. The run reports the error,
the round and phase that stopped, the review document each round's review
produced, and the workflow and interpretation test warnings kept in each
round's record. The review documents keep only what was completed: the stopped
phase leaves no metadata on the findings it did not finish. The respond phase
verifies its fixes in a loop of the format, build, and test verification and
the interpretation test of the AI-facing prompt files the fixes changed. A fix
counts as completed once that loop has ended, whatever its result. Such a fix
gets its Status even when the phase stops after that, for example at the
commit, unless writing the Status itself fails, which the reported error then
says. When the respond phase stops before its verification loop has ended,
the edits it made so far stay uncommitted and their findings get no new
Status. They remain in the working tree the run started in without
`--worktree`, and with it in the worktree, which is then kept and its path reported. Running
`/creview:respond` on that review document selects those findings again, so
check or discard those edits first. The working tree can also hold changes
made before the run and, without `--commit`, the fixes of earlier phases, which
can lie on the same lines as those edits. The run does not record which of the
uncommitted changes the stopped phase made, so check the content of each change
before discarding it. With `--commit`, which `--worktree` and `--incremental`
enable, the earlier phases' fixes are committed and stay out of the uncommitted
changes. A phase that finishes with a warning, such as a workflow warning, does
not stop the run.

`--result {path}` has the run write a JSON file at its end. The file holds the
end reason, the number of rounds, the commit each round started from, the paths
of the final report, of the latest divergence investigation report, and of each
round's review document, the workflow and interpretation test warnings, the
error, and the worktree left behind, if any. Under `--on-divergence stop`, the
divergence investigation report's path is null when the latest investigation
returned no report. The paths in the file are absolute. The output base path is
the run's positional argument, the main working tree's `.claude/tmp/` by
default, and the run writes its review documents and reports under it. A
relative output base path or `--result` path resolves against the main working
tree's root, with or without `--worktree`.

The run writes the file whenever it gets past its checks that the session
started at the repository root, that a session in a linked worktree can work
with the main working tree (see
[Starting in a linked worktree](#starting-in-a-linked-worktree)), and that
`.claude` and `.claude/tmp` are not symbolic links or NTFS junctions, including when a phase
stops on an error and when the run fails during initialization, such as when
the worktree cannot be created, unless writing the file itself fails, which the
completion report then states. A run
that ends before those checks, or is interrupted before its end, writes no
file. In none of these cases does the run remove a file already at the path, so
pass a path where no file exists, or delete the file before the run, and treat
a missing file as an error. The end reason is one of:

- `converged` — a round's fixes changed no source code, which includes a round
  with no findings, or, under `--incremental`, the previous round left no new
  commit to review.
  - Without `--strict-docs`, a round whose fixes changed only documentation
    text converges as well; the final report then gives the end reason as
    converged with only documentation text fixes.
  - A round in which `--on-divergence stop` stops the loop on a divergence
    ends as `divergence` instead, even when its fixes changed no source code
    or only documentation text.
- `max-rounds` — the last round still changed source code when the run reached
  `--max-rounds`. Without `--strict-docs`, fixes that changed only
  documentation text do not count.
- `divergence` — `--on-divergence stop` stopped the loop on a divergence, either
  before the round's fixes or, in a round that also had documentation
  divergences, after fixing those.
- `user-stop` — you told the loop to stop while it waited for you: at the
  divergence gate's pause, at the `--confirm` estimate summary before a round's
  fixes, or at the `--confirm-round` wait before the next round starts.
- `error` — the run stopped on an error, in a phase as described above, in the
  divergence gate or the final report's compilation, or during initialization,
  or, under `--worktree`, because the session was no longer in the worktree
  when it resumed after a break and could not return to it.
  The run then writes no final report.

`/creview:rounds` takes a `--worktree[=branch]` option (default OFF) that runs
every round in a separate git worktree under the main working tree's
`.claude/worktrees/`, so the fixes never touch the sources of the working tree
you start in. The worktree checks out
`branch` — an existing local branch as is, or a new one created from the
`HEAD` of the working tree you start in; without `=branch`, a new branch
`creview-rounds-{timestamp}` is created. A branch checked out in any working
tree of the repository, the one you start in included, cannot be used,
because git does not check out one branch in two worktrees. Enabling it
enables `--commit`. The review documents, the final report, and every phase's
working directory stay in the main working tree's `.claude/tmp/`, and the
destination project's `.claude/agents/` and `.claude/rules/` are read from
the main working tree.
Every sub-agent receives the worktree as its work target (`target_dir`) and
writes only under it, to its working directory, and to the output paths it is
given; any other path, the main working tree included, is read-only.
The worktree starts from committed state — that `HEAD` for a new branch,
the tip of an existing one — so uncommitted changes in the working tree you
start in are not part of the run. Gitignored dependencies, virtual environments, build
directories, and `.env` are absent from the worktree as well, and so are the
contents of submodules, which `git worktree add` does not initialize; the build
and tests must therefore pass in a fresh checkout. Dependency installation and
similar setup can go in the configure command of `build-format.md`, but
configure runs only at the start of the build stage — after the format
command, and not at all when the build is skipped or none is declared — so the
format command and tests that run without a build cannot rely on it. A build
or test failure caused by such a missing prerequisite is not fixed in the
source: respond stops its build-fix loop and records the failure as the
round's workflow warning, which the final report lists. Each round's review
document records the worktree's branch, so `/creview:triage`,
`/creview:respond`, and `/creview:resolve` run on it later work in a worktree
on that branch. At the
end the worktree is removed and the branch is kept; a worktree that still has
uncommitted changes is kept and its path is reported. Git also refuses to
remove a worktree in which submodules were initialized (for example by the
configure command), so such a worktree is kept and reported as well; check its
contents and remove it with `git worktree remove --force <path>`, since a rerun
on the same `--worktree=branch` fails while it remains.

Nested sub-agent spawning is required
(`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH`; the default is 3):

- `/creview:rounds` — 3 or more. Each phase runs in a phase leader
  sub-agent, which spawns that phase's own sub-agents, and the triage
  sub-agent spawns the challenge sub-agents and the adjudication
  sub-agent. In the respond phase, the interpretation-test sub-agent
  spawns the testers.
- `/creview:triage` on its own — 2 or more. The triage sub-agent spawns
  the challenge sub-agents and the adjudication sub-agent.
- `/creview:respond` on its own — 2 or more when its fixes change an
  AI-facing prompt file. The interpretation-test sub-agent spawns the
  testers; with a smaller depth, those files are reported as untested.

A long run also launches many sub-agents: the challenge sub-agents alone
number three per batch of eight findings, and a split review runs one reviewer
per (scope, reviewer) pair. Claude Code before v2.1.224 caps the total number
of sub-agents launched in a session with
`CLAUDE_CODE_MAX_SUBAGENTS_PER_SESSION` (default 200); on such a version,
raise it when using a high `--max-rounds`. From v2.1.224 on, there is no such
cap.

Claude Code v2.1.217 or later also caps the sub-agents running at once with
`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` (default 20), refusing a launch past it
with `Concurrent subagent limit reached`. The cap counts every sub-agent
running in the session, including those running outside the skill and those
above the launcher: when the triage sub-agent launches the challenge
sub-agents, the triage sub-agent itself, and under `/creview:rounds` its phase
leader, count as well. Sub-agents that run in parallel are launched at most 20
at a time, and a launch the cap refuses is made again after an earlier one
finishes. When none of the launches made at once starts and none that the
launcher made is still running, the refused launches count as failed launches:
`/creview:start`, for example, stops with the error, and the triage sub-agent
goes on without the challenges it could not launch. In that case, wait for
other agents to finish, or raise the cap, and run again.

## Starting in a linked worktree

Every command can start in the main working tree or in a linked git worktree of
the repository. The working tree the session is in at the start is the
**starting tree**. When it is a linked worktree, the files of the run still go
to the main working tree, while the sources come from the starting tree. One
kind of linked worktree is an exception: run on their own, `/creview:triage`,
`/creview:respond`, and `/creview:resolve` stop with an error in a pull request
worktree that creview added. Start the session in the main working tree for them.

- **Files of the run** — by default, the review documents, the reports, and the
  working directories are under the main working tree's `.claude/tmp/`. The
  worktrees a run creates are under its `.claude/worktrees/`, not nested in the
  starting tree.
- **Relative paths** — a relative output path, such as the output base path of
  `/creview:rounds`, resolves against the main working tree's root. The
  relative path of a review document given to a command resolves against the
  starting tree when the file exists there, otherwise against the main working
  tree's root.
- **Sources** — without a worktree of its own, a run reviews and fixes the
  sources of the starting tree. The session is in the starting tree again at the
  end.
- **No main working tree** — the starting tree takes the main working tree's
  place when git names none: in a bare repository, and in a linked worktree of a
  submodule or of a repository with a separate git directory.
- **Isolated sessions** — a session that entered its worktree with the
  `EnterWorktree` tool, or was started with `claude --worktree`, is isolated and
  cannot write to the main working tree. When the starting tree is a linked
  worktree, the command always calls `ExitWorktree`:
  - In either kind of session, the call lifts the isolation and keeps the
    worktree and its branch. The command says so on the console, and the session
    stays without the isolation after the run.
  - In a session without isolation, the call changes nothing, and the run goes
    on.
- **Access to the main working tree** — the command checks at the start that it
  can write to the main working tree's `.claude/tmp/`, and stops with an error
  when it cannot, rather than put the files in the starting tree. When the main
  working tree is outside the session's working directories, add it with
  `/add-dir`, or start the session there.

`rules/scratch-root.md` holds these rules.

## Reviewer / fixer agents

Apart from the bundled agents listed at the end of this section, this plugin
does not bundle specialist agents. The triage / scope-analysis /
analysis / format-build-verify / divergence-detection sub-agents enumerate agents recursively
(`**/*.md`, including subdirectories) from the **destination project**
(`.claude/agents/`) → **user** (`~/.claude/agents/`) → **plugin bundle**, read
each agent's frontmatter `name` / `description`, and pick the best match per
finding (scope-analysis instead picks every agent relevant to each review
scope, and adds `general-purpose` to a scope whose picks all cover a narrower
concern than the code's behavior, such as comments alone). With no match, they
fall back to `general-purpose`. The
bundled agents are `review-helper` (mechanical aggregation / verification),
`comment-sensei` (comment-discipline review), `prompt-sensei`
(prompt-discipline review, and the prompt review and interpretation test of
`/creview:respond`), `review-leader` (the `/creview:rounds` phase leader),
`pr-description-reviewer` (the pull request description and CI reviewer of
`/creview:start`'s PR mode), `pr-comment-compiler` (the extractor of findings
from a pull request's comments in `/creview:triage`'s and `/creview:resolve`'s
PR mode), and `prompt-tester` (the interpretation tester `prompt-sensei`
launches), the last three bundled so that their tools stay restricted.
The skills launch five of them by name. The other two, `comment-sensei` and
`prompt-sensei`, are selection candidates as well as the specialists
`/creview:respond` runs in fixed roles. As a candidate, the bundled
`prompt-sensei` can be picked as a reviewer by `/creview:start` for a change that
includes AI-facing prompt files, unless the destination project or user scope
has an agent of the same name, which takes precedence.

When a sub-agent that picks agents returns a bundled agent by its bare name,
such as `comment-sensei`, and no agent of that name is available, the skill
launches `creview:{name}` before any fallback to `general-purpose`. An agent
of that name in the destination project or user scope is available, so the
skill launches it as is. `/creview:start` lists each reviewer it relaunched
this way in its final report.

## Bundled support files

- `rules/` — `comment.md`, `document.md`, `review.md`, `wontfix.md`, `sub-agent.md`,
  `adr-format.md`, `doc-worktree.md`, `pr-comment-doc.md`, `contract-style-prompts.md`,
  `prompt.md`, `scratch-root.md` (only the rules the skills reference).
- `scripts/` — `fetch-diff.sh`, `render-review.py`, `del-tmp.sh`,
  `check-jsonl.py` (sub-agents check with it that each line of a `.jsonl` they
  wrote is one JSON object),
  `lib/scratch-guard.py` (the shared `.claude/tmp/` containment check used by
  `fetch-diff.sh` / `del-tmp.sh`; from a linked worktree it also accepts the
  `.claude/tmp/` of another working tree of the same repository. With
  `--main-root`, it finds the main working tree's root, for the skills,
  `worktree.sh`, and `gh-pr.py`),
  `lib/text-as-binary.py` (finds the text that git shows as binary in a pull
  request's diff and prints its changes, for `fetch-diff.sh`),
  `worktree.sh` (creates the `--worktree` worktree under the main working
  tree's `.claude/worktrees/`, and removes it),
  `compile-pr-comments.py` (builds a review document from the findings extracted
  from a pull request's comments), and `gh-pr.py`
  (resolves a pull request and checks its head commit out in a worktree, finds
  from a review document's header where its code is and checks it out in a
  worktree when it is not checked out, and removes those worktrees). The
  scripts require
  `python3` (3.9 or later) on the `PATH`; `gh-pr.py` also requires an
  authenticated GitHub CLI (`gh`), and `fetch-diff.sh --pr` requires Git 2.41
  or later. Skills invoke them via `${CLAUDE_PLUGIN_ROOT}/scripts/...`;
  sub-agent templates receive the resolved path through the `{{plugin_root}}`
  launch variable.
- `skills/{triage,respond,resolve}/scripts/compile-review.py` — the per-skill
  compile step (leader-run): aggregates intermediate JSON into `events.jsonl`
  and calls `render-review.py`.

## Japanese master (repository-root `src/creview/`)

The Japanese master lives at the repository root under `src/creview/`,
mirroring this plugin's tree one-to-one (`src/creview/skills/start/SKILL.md`
↔ `creview/skills/start/SKILL.md`, etc.) with the same plugin skill names.
The active English files here are produced by translating and transforming
that master. To update: edit the Japanese master under `src/creview/`, then
re-translate and re-apply the transformations (rename, path rewrites, the
`review-respond` → `triage` + `respond` split, agent-dispatch generalization)
to the active files.
