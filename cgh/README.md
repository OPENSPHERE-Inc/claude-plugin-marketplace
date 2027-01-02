# cgh

*[日本語版 README](README_ja.md)*

A GitHub pull request workflow on top of [`creview`](../creview/README.md). Every skill takes a
pull request URL. Nothing goes to GitHub until you have seen it and told the skill to post it.
The plugin never approves, merges, pushes, or marks a thread resolved.

## Requirements

- The `creview` plugin, version 0.25.1 or later, which Claude Code installs with `cgh` as a
  dependency, and what it needs for a pull request: an authenticated GitHub CLI (`gh`), Git 2.41
  or later, `python3` (3.9 or later) on the `PATH`, and a clone with the pull request's
  repository as a remote. The skills refuse a pull request of any other repository.
- A pull request that is open when the skill starts. When it is merged after you push,
  `/cgh:respond` can still post its replies.
- A session started at the repository root. It can be the root of a linked worktree: the review
  documents and the other files of the run still go to the main working tree's `.claude/tmp/`,
  which the session must be able to write to. See
  [Starting in a linked worktree](../creview/README.md#starting-in-a-linked-worktree) in the
  creview README.
- A main working tree whose `.claude`, `.claude/tmp`, and `.claude/worktrees` are not symbolic
  links or, on Windows, NTFS junctions, even ones pointing inside the project: the bundled scripts
  refuse them with an error. To share configuration across working trees, keep it in `~/.claude/`
  instead.

## Skills

| Command | Purpose | Options |
|---------|---------|---------|
| `/cgh:review` | Review a pull request and post the triaged findings. | `--adversarial`, `--strict-docs`, `--trust`, `--adr`, `--force-comment` |
| `/cgh:gate` | Judge whether a self-reviewed pull request can merge, and post PASS or BLOCK. | `--adversarial`, `--strict-docs`, `--trust`, `--adr`, `--force-comment`, `--incremental` |
| `/cgh:respond` | Fix what a pull request's reviews call for, and reply to them. | `--no-confirm`, `--trust`, `--adr` |
| `/cgh:resolve` | Verify the findings you raised, posted by `/cgh:review` or written by hand, and reply with the result. | `--trust` |

### `/cgh:review`

Runs `/creview:start`, then `/creview:triage`, shows what it would post, and posts on your
instruction.

Before the review, it collects the problems comments on the pull request already raise, yours and
everyone else's, people and AI alike. Triage leaves out a finding that raises one of them, with a
reason such as "Already raised (@name)", since whoever raised the problem can be expected to see
it through. The preview lists it under what is not posted, a Critical or Major one first and
marked ⚠️, and you can still select it. A finding stays when the code shows that the comment is
wrong about the problem's cause, location, or effect.

- **Event**: Request Changes when a posted finding is Critical or Major, otherwise Comment.
  With `--force-comment`, always Comment. It makes no LGTM judgment.
- **Content**: each comment holds the severity and finding ID (`Critical C-1`, `Major M-1`,
  `Minor mi-1`), the finding's category tags from the review document (`[Bug/Security]`), the
  finding, and a recommendation when the estimate gives one or the finding proposes a fix. Cost,
  signals, and reviewer agents are left out.
  - The finding is rewritten for the pull request's author into what is wrong and why, with what
    the author needs to follow it and no fix in it. The review document keeps the details.
  - The recommendation is the only place for the fix. Drawn from the estimate's plan and any fix
    the finding proposed, it states the fix itself concisely, as what is done, with no reason,
    steps, or code, and may add what the spot of the problem becomes or how it behaves after the
    fix. For a `FIXME` the estimate leaves in place of the fix, it states the `FIXME` and what it
    records; for a finding the estimate downgraded, it states that the code stays as it is in the
    pull request.
- **Posted by default**: findings triaged Will Fix, including a Critical or Major finding the
  estimate downgraded, since the problem stays in the code.
  - Info, Won't Fix, and a downgraded Minor finding stay out unless you ask for them. The
    preview lists them with the reason.
- **Placement**:

| The finding's location | Where it goes |
|------------------------|---------------|
| A line in the diff | An inline comment |
| A line outside the diff, in a file in the diff | A file-level comment |
| A file outside the diff, or no file | The review body |

### `/cgh:gate`

A merge gate for code that has already been self-reviewed. It reviews the pull request in two
stages, one after the other, each with `/creview:start` and `/creview:triage`, and then merges the
two review documents into one, with the pull request stage's findings first.

- The pull request stage reviews the title, description, CI results, and conversation against the
  pull request's whole diff. It looks only for a changed line that makes a check fail, a claim of
  the title or description that the change does not bear out, an open item or a promised follow-up
  in the description with no issue recording it, and the unsettled discussions below. The focus is
  in [rules/gate-focus-pr.md](rules/gate-focus-pr.md).
- The code stage reviews the code. It looks only for broken code, regressions of existing
  behavior, changes the review could not read, and work left undone in the code with no issue
  recording it, such as a `TODO` or a follow-up a code comment promises. The focus is in
  [rules/gate-focus-code.md](rules/gate-focus-code.md).
  - With or without `--strict-docs`, a security problem the change adds to a project memory file,
    such as `CLAUDE.md`, `CLAUDE.local.md`, or `AGENTS.md`, counts as a problem in the code, since
    agents load that file as instructions. Examples are an instruction to run a script fetched
    from an external URL and one to send secrets to an outside destination.
  - Without `--strict-docs`, a `TODO` or a promised follow-up in a prose comment, described below,
    is raised but does not block by itself (see the blocking points below).
  - With `--strict-docs`, it also looks in documentation text, described below, for a statement
    that the change adds, edits, or leaves out of date and that the code contradicts, and for a
    security problem the change adds to it. It looks for a TODO or a promised follow-up the change
    adds to documentation for people as well, as it does in comments. A comment that the code
    contradicts is then broken code or a regression, not a matter of comment wording, which the
    code stage does not report.
  - It does not raise again a problem the pull request stage reports as a failed check or an
    unsettled discussion.
  - It still raises a problem in the code that the pull request stage reports only as a claim of
    the title or description or an open item in the description, since editing the title or
    description settles those findings. With `--strict-docs`, it raises such a problem in
    documentation text as well.

Documentation text is documentation for people and the prose comments in other files.
Documentation for people is a file such as a README, an API reference, a guide, a changelog, or a
project memory file such as `CLAUDE.md` or `AGENTS.md`. AI-facing prompts, code and tests apart
from their prose comments, and the description are not documentation text. A file of
documentation for people is documentation text as a whole, its code examples and directives
included: the judgment of parts below applies only to the comments in other files.

- A prose comment is a part of a comment that only people read, such as the text of a comment or
  a docstring, or the description in a doc block. Each part is judged on its own: within one doc
  block, its description and a type it declares are judged apart.
- A `TODO` or `FIXME` in a comment, and a follow-up a comment promises, are prose comments.
- A part that a tool of the project reads and acts on is code, whatever it looks like, such as a
  directive to a compiler or a linter, a type a type checker reads, an annotation a framework
  reads, or an example a test runner runs. A check of only the form of a comment's text, such as
  its spelling or the markers in it, does not make the text code.
- Generating documentation for people, such as an API reference, from the comments does not by
  itself make a part code.
- Commented-out code is code, and so is a part when it is unclear whether only people read it.
- AI-facing prompt files and the templates an AI agent fills hold no prose comments.

Nice-to-have tests, refactoring, and style are not findings. A residue that names an issue or a
pull request counts as recorded. A conversation comment does not record one.

The pull request stage reads every comment on the pull request, including threads marked resolved
on GitHub. What a discussion concludes has to end up in the code or the description, or be
tracked in an issue or ticket that the description, a code comment, or a comment by the author,
an assignee, or you names.
For a security problem, only a tracking issue named by the author or an assignee counts. Any other
comment records nothing.

- A problem discussed and recorded this way is not raised again, unless the code shows the record
  wrong about it. Neither is one declined because its premise is wrong, when the code bears that
  out.
- A discussion with no such ending is raised as an unsettled discussion in place of the problem
  itself, and it blocks. A line in the description or a comment naming the tracking issue settles
  it, for a security problem only a comment by the author or an assignee.
- An agreed change or a promised follow-up counts whatever the topic. A declined comment counts
  when its problem is one the gate looks for, unless the code shows it absent. An unanswered one
  counts only when its problem is one the gate looks for and holds in the code.

- **BLOCK** (Request Changes): a posted finding or an earlier gate finding still not resolved, not
  verified, or with its withdrawal not confirmed is blocking, or the pull request has merge
  conflicts.
- **PASS** (Comment): otherwise. PASS is not an approval.

With `--force-comment`, a BLOCK goes out as Comment as well, never as Request Changes.

Severity and blocking are separate. Critical, Major, and Minor say only how bad a problem's
consequence is. After triage, each finding is judged blocking or non-blocking on its own, and each
posted comment shows which, next to its severity:

- Unless `--strict-docs` is given, two kinds of finding do not block, whatever the points below
  say:
  - A finding whose problem lies only in the title or description: a claim there that the code
    contradicts, such as an outdated test count or a change the diff does not make, or work the
    description leaves open, such as an unchecked item, a TODO / WIP note, or a promised
    follow-up. A finding that also reports broken code, a regression, or a security problem is
    not one.
  - A finding about a problem in documentation text, as described above. This includes a `TODO`
    or `FIXME` in a prose comment with no issue recording it and a follow-up a prose comment
    promises, which the code stage raises as work left undone. A finding that also reports broken
    code, a regression, or a security problem outside documentation text is not one, and neither
    is one that reports a security problem in a project memory file.
  - A finding that also reports a failed check, an unsettled discussion, or a change the review
    could not read is of neither kind. A finding not clearly of either kind is judged by the
    points below.
- Work left undone with no issue, an unsettled discussion, a claim of the title or description
  that the code contradicts, and a change the review could not read block, unless the first point
  exempts the finding.
  - With `--strict-docs`, an unchecked item in the description, or a test count the description
    has not caught up with, is typically Minor and blocking.
  - A contradicted claim blocks even when its problem would not block under the points below,
    such as a deferred bug.
- A security problem blocks unless the author or an assignee deferred it explicitly, in the
  description, by naming a tracking issue, or, for a decider, by a decline.
- A decline in a comment alone normally leaves an unsettled discussion, which blocks until the
  description records it or a tracking issue is named.
- Other broken code and regressions block, unless both of these hold: it occurs only under a
  special condition normal use does not reach or in a very short window, and deferring it is
  evident from the description or from a decline by the assignees or, with none, the author.
- A problem in documentation text, as the first point describes it:
  - Without `--strict-docs`, it does not block, even a security problem. The exception is a
    security problem in a project memory file, which is judged by the point on security problems
    above.
  - With `--strict-docs`, it is judged by the points above as a problem in code.
    - A TODO / FIXME / WIP note in it or a follow-up it promises is work left undone, and a
      security problem in it is a security problem.
    - Any other problem in it, such as a statement the code contradicts, blocks as other broken
      code does. A deferral makes it non-blocking only when it misleads only about a case normal
      use does not reach.
- A finding with no judgment blocks. You can change a judgment at the preview.

The verdict goes in the review body, followed by a short overview: what this run checked and what
remains, so that the author knows where the pull request stands before reading the findings.
Findings are placed and tagged as in `/cgh:review`.

Run it again after fixes until it passes. A later run verifies the earlier gate findings at the
current head with `/creview:resolve` and reviews the whole pull request again.

- The new review body lists each earlier finding with its ID, whether it blocks, and its state:
  resolved, not resolved, not verified, withdrawal not confirmed, or waived.
  - A finding not resolved, not verified, or with its withdrawal not confirmed links to the thread
    or comment that raised it.
- Each verification result is explained in one place. When the code follows the fix the finding
  recommended, the details are left out.
  - A finding raised in a thread gets a reply in that thread, which names the commit checked at.
    The replies are previewed and published with the review.
  - Any other finding, such as one raised in a review body, is explained on its line in the new
    review body.
  - A finding left without a verification result shows as not verified and gets no reply.
- To accept an earlier finding without a fix, tell the skill to waive it at the preview: it no
  longer counts toward the verdict, it gets no reply or explanation, and later runs do not report
  it again.
- A comment that seems to withdraw an earlier finding does not settle it by itself. The finding is
  checked against the code like the others, and one found resolved shows as resolved.
  - When the check does not find it resolved, the preview shows why it was judged withdrawn and asks
    you whether to waive it. Waive it as above, or say that it is not withdrawn. In the latter case,
    it goes out as an ordinary finding not resolved or not verified.
  - When you tell the skill to post without deciding, the review body shows the finding as
    "withdrawal not confirmed" with no explanation, and its thread gets no reply. It counts toward
    the verdict as a finding not resolved does, and the next run asks again.
  - The check is skipped only when the last result you posted for the finding shows it waived, with
    `➖`, and the conversation has not reopened it since.
- Earlier findings already verified are checked again. One that still holds is left out of the
  review body and gets no reply, and one that no longer holds is reported as not resolved again.
- A problem an earlier finding records is not raised again as a new finding: verifying that
  finding covers it. A finding that also raises a problem no earlier finding records is still
  raised. Only the finding's own text counts as recording a problem, not the conversation about
  it.
  - The code stage still raises a problem in the code that an earlier finding records only as a
    claim of the title or description or an open item in the description, since editing the title
    or description settles that finding. With `--strict-docs`, it raises such a problem in
    documentation text as well.
  - The pull request stage still raises a declined comment as an unsettled discussion when an
    earlier finding records its problem, unless an earlier finding already reports that
    discussion.

Each finding is verified against the code and the title and description together, since a problem
can lie in either or in a mismatch between them. A claim the code contradicts is resolved once the
code does what the claim says or the title and description no longer make it. Work the description
leaves open is resolved once it is removed from the description, the description names an issue
or a pull request that records it, or the description marks it done and it is done. Whether it is
done is checked in the code when the code can show the work, and taken at the description's word
when it cannot, as with a manual test or work outside the repository. A finding that raises several
problems, such as a failed check and the claim it contradicts, is resolved only when each one is.
A decline does not resolve a contradicted claim, work left open, or an unsettled discussion, and no
other comment in the conversation withdraws a claim or records the work.

A fix for one run's finding can cause the next run's finding, or break something else that leaves
the finding open, run after run. From the second run on, the skill checks before the preview
whether that is happening. It looks for two forms of divergence:

- **A chain of fixes that does not shrink**: a finding of this run takes issue with what the fix
  for an earlier finding introduced or changed, that finding did so with a still earlier fix, and
  so on across three or more runs, while this run has at least as many problems caused by fixes as
  the run before. An earlier finding that is still not resolved counts in the same way when what is
  left of it was caused by a fix made since the run before. A problem older than the fix does not
  count, and one that several findings share counts once in a run.
- **An oscillation**: a finding of this run asks to undo the fix for an earlier finding, or asks
  for a change that contradicts it.

A run here is a gate review of yours that is on the pull request and not dismissed, or the current
one. The runs of a chain need not be consecutive. Waived findings, findings whose withdrawal is
not confirmed, and unsettled discussions are left out. The check works the same with
`--incremental`.

When there is a divergence, a sub-agent investigates its source. The skill then stops and shows
you, for each divergence, the findings run by run with the fixes between them, the source, and one
or more proposals to break it, with one recommended and the findings each covers. You choose, since
the pull request's author cannot be expected to know this concept:

- **Ask for a redesign**: one redesign finding takes the place of the findings it covers, new ones,
  earlier ones not resolved, or both. You can change the proposal's wording and which findings it
  covers.
- **Keep the findings**: they go on to the preview as they are.

Without a divergence, the skill does not stop for this. When the check or the investigation fails
and fails again on a retry, the skill tells you and goes on with the findings as they are.

A redesign finding goes out as an ordinary finding that the author can act on without knowing
about the divergence:

- Its category is `Redesign`, or `再設計` in Japanese comments. It says why the current approach
  cannot settle the problem and which problems the new design has to settle, with links to the
  earlier findings, and recommends the chosen approach. It mentions neither the divergence nor the
  ID of any other finding.
- It has an ID of its own and the highest severity among the findings it covers, blocks when any of
  them does, and counts toward the verdict as any finding does.
- The findings of this run that it covers are not posted: the preview lists them under what is not
  posted, with its ID in the reason. An earlier finding it covers, one not resolved or not
  verified, shows with `➖` and the redesign finding's ID in the review body and no longer counts
  toward the verdict, since the redesign finding carries its problem.
- When you drop it at the preview, the findings it covers come back, and the skill shows a new
  preview. You can also ask for a redesign at the preview.
- It can cover an earlier finding whose withdrawal is not confirmed only after you say at the
  preview that the finding is not withdrawn.
- Later runs verify it as one finding, which is resolved only when every problem it lists is, and
  count chains anew from it.

With `--incremental`, the code stage reviews only the commits added since your latest gate review
on the pull request, from the commit GitHub records for that review to the head. The review body
names that commit, so that a reader knows a PASS did not cover the whole code again. Everything
else runs as without it: the pull request stage reviews the title, description, CI results, and
conversation against the whole diff, and the earlier gate findings are verified at the current
head.

- With no gate review of yours on the pull request, when its head no longer contains that
  commit, as after a force push or a rebase, or when its base branch was changed, force-pushed,
  or deleted after that review or in the ten minutes before it, the code stage reviews the whole
  diff, and the skill says why.
- A dismissed gate review does not count: after you dismiss the latest one, the next run starts
  from the one before it, or the code stage reviews the whole diff when there is none.
- When the pull request merged its base branch since then, what the merge brought in is left out,
  while how the pull request resolved a conflict and any base change the merge dropped are
  reviewed.
  - A file that the merge left conflicted without conflict markers, such as a binary file, is
    reviewed from the base's version, so the pull request's earlier changes to that file are
    reviewed as well.
    - A file the base deleted has no base version, so the whole file is reviewed, including code
      before that commit.
- The code stage does not review code before that commit again: a problem an earlier run let
  through, or one you chose not to post, is not raised again.

### `/cgh:respond`

Runs `/creview:triage` on the pull request's comments, shows the result, and waits for your
confirmation. It then runs `/creview:respond --commit` and asks you to push. After you push, it
drafts one reply per comment, with what was done and the commit, with the fact that the problem
is no longer in the code, or with why no change was made.
It shows them and posts on your instruction.

- At the confirmation, you can change the decision on any finding in your own words, to a fix, a
  `FIXME` in place of the fix, or no fix, and say how to fix it or what its `FIXME` says.
  - A finding you exclude from the fixes gets a reply that says why, from the reason you give.
  - A Won't Fix or downgraded finding can come back to the fixes, as a fix or as a `FIXME` left
    in place of the fix. It follows what you say about how to fix it or what the `FIXME` says;
    when you say nothing about that, the fix is worked out from the finding and the code.
  - A finding already to be fixed follows what you say about how to fix it or what its
    `FIXME` says where that differs from the estimate's plan or its ADR file, and keeps the rest
    of the plan.
  - You can switch a finding between a fix and a `FIXME` in place of the fix. The estimate's plan
    no longer applies: the finding follows what you say about how to fix it or what the `FIXME`
    says, and when you say nothing about that, the fix is worked out from the finding and the code.
  - You can name the agent that fixes a finding. Without one, a finding keeps the agent the
    triage chose.
    - For a finding the triage chose none for, the skill picks an agent the way the creview
      triage does: among the agents in your project's `.claude/agents/`, in `~/.claude/agents/`,
      and those creview bundles as selection candidates, in that order of precedence, the one
      whose description best fits the finding and what you said about how to fix it or what its
      `FIXME` says, or `general-purpose` when none fits.
      See [Reviewer / fixer agents](../creview/README.md#reviewer--fixer-agents) in the creview
      README.
    - The renewed confirmation shows the agent chosen, so you can name another.
- When your words change anything or leave a decision open, the skill asks again before the
  fixes:
  - It shows each finding whose decision it has changed since the confirmation began, whose agent
    you named, or whose fix or `FIXME` you described, with its decision and, for a finding to be
    fixed, the agent that fixes it, beside what it passes to the fixes from your words.
  - It names each finding whose decision your words leave open, as when you only describe the fix
    of a finding not to be fixed.
  - It goes on only when you tell it to in a later message, not in the words that made it ask
    again.
- When the triage leaves nothing to fix, the confirmation says so and asks whether to go on to
  the replies or which findings to fix.
- `--no-confirm` goes from the triage to the fixes without stopping. Replies still wait for your
  instruction, with or without it.
  - Anyone who can comment on the pull request can put text into the findings, and the
    confirmation is the last check before the fixes, so do not use it on a pull request you do
    not trust.
- The replies go out together as one Comment review.
  - A reply to a finding from a thread goes in that thread.
  - A reply to a finding from a review body or an issue comment goes in the body of the new review
    and mentions the finding's author, unless the author is a bot or you.
- The skill refuses to send replies until the pull request contains the fix commits. A rebase
  changes their hashes, so push them as they are. If you rebased or squashed them, say so, and
  the skill collects the commits again.
- A finding that was not addressed gets no reply. Neither does one whose comment the skill
  could not identify: the skill lists those.
- Findings come from comments by anyone, people and AI alike, such as CodeRabbit or Copilot, and
  triage judges from the conversation and the code whether each is already dealt with: the code
  no longer has the problem, its review was dismissed, the pull request's assignees (or, with
  none, its author) decided not to change it and said why, or the reviewer who raised it withdrew
  it.
  - Anyone else's word counts only when one of those people can be taken to have stated it, and
    the facts a reply states are checked against the code.
  - The report lists every finding set to Won't Fix, with its location, authors, and reason.
- A comment that already has an answer to the same effect, from anyone, with nothing after it
  reopening the matter, does not get another reply saying no change was made.
- `/creview:respond` builds and tests the pull request's code. For a pull request you do not
  trust, see the warnings in the [creview README](../creview/README.md).

### `/cgh:resolve`

Verifies with `/creview:resolve` the findings you raised, whether `/cgh:review` posted them or
you wrote them by hand, and no one else's. It shows the replies, and posts on your instruction.
Each reply names the commit checked at. When the code
follows the fix the finding recommended, the reply leaves out the details. Info findings are
not verified.

The replies go out together as one Comment review. A finding raised in a thread gets its reply in
that thread, and the results of all other findings go in the body of the new review.

A sub-agent judges from the conversation where each finding stands: open, declined with a reason,
verified earlier, or withdrawn by you. It reads the replies in the thread and, for a finding in a
review body or an issue comment, the conversation outside threads.

A finding judged withdrawn is checked against the code like the others, and one found resolved gets
the ordinary reply saying so. When it is not resolved, the preview shows why it was judged withdrawn
and asks you whether to waive it:

- **You waive it**: a result with `➖` goes out, saying that you waived the finding, and later runs
  neither check it nor ask about it unless the conversation reopens it.
- **You say that it is not withdrawn**: the ordinary reply that it is not resolved goes out.
- **You tell the skill to post without deciding**: that finding alone gets no reply and stays as it
  is, and the next run asks again. When no other reply is left to post, nothing goes out.

A decline counts only from the pull request's assignees or, with none, its author, and anyone
else's word only when one of them can be taken to have stated it. Verification checks the facts a
decline states against the code.

Each finding is verified against the code and the title and description together, since a problem
can lie in either or in a mismatch between them. A claim the code contradicts is resolved once the
code does what the claim says or the title and description no longer make it. Work the description
leaves open is resolved once it is removed from the description, the description names an issue
or a pull request that records it, or the description marks it done and it is done. Whether it is
done is checked in the code when the code can show the work, and taken at the description's word
when it cannot, as with a manual test or work outside the repository. A finding that raises several
problems, such as a failed check and the claim it contradicts, is resolved only when each one is.
Unless it reports a failed check or an unsettled discussion, a finding about a claim or about work
left open raises that claim or work as one problem. Each defect it also reports that would be a
problem even without the claim or the work, such as a crash or a security hole, is a separate
problem, and editing the title or description does not resolve it. The code that contradicts the
claim or leaves the work undone is not a problem of its own unless it is such a defect.
A decline does not resolve a contradicted claim, work left open, or an unsettled discussion, and no
other comment in the conversation withdraws a claim or records the work.

A finding that a discussion is unsettled is resolved once the code does what the discussion
concluded or shows the problem absent, or once the conclusion is recorded: stated in a code comment
or the description, or tracked in an issue or a pull request that the description, a code comment,
or a comment by the author, an assignee, or you names. For a security problem, a comment counts
only when it is by the author or an assignee.

Findings verified earlier are checked again on every run, since a later change can undo a fix. One
that still holds gets no reply; one that no longer holds gets a reply saying so. A decline stays
until a fix or a newer decline replaces it, and each run checks its reason. When a run finds the
reason flawed, `/cgh:respond` can answer again, with a fix or with a new reason.

## Language

Comments and replies go out in the language of the pull request's description. The preview
stays in the language you write in, and when the wording that goes out differs, the skill shows
that as well.

For posting, the skill rewrites the following text from the review documents, even when it is
already in the description's language:

- Each finding `/cgh:review` or `/cgh:gate` posts, as described under [`/cgh:review`](#cghreview).
- The note on each earlier finding's result in a `/cgh:gate` reply or review body.
- The note on each verification result in a `/cgh:resolve` reply. The heading, the result with
  its commit, and any quote stay as written.

The preview shows the rewritten wording. The local review documents keep the details.

Japanese sentences in comments and replies are written in the です・ます style, apart from quotes
and code.

## `--adversarial`

Passed to `/creview:start`, it runs the reviewers in adversarial mode, where every Critical /
Major finding must state a concrete failure scenario. See the
[creview README](../creview/README.md).

## `--strict-docs`

`/cgh:review` passes it to `/creview:start`, and `/cgh:gate` to its code stage's
`/creview:start`. Together with `--adversarial`, it has `/creview:start`'s reviewers review
documentation text, the documentation files and the prose comments in code, with the adversarial
stance as well; without `--adversarial`, it leaves their stance unchanged. See the
[creview README](../creview/README.md).

With `/cgh:gate`, the code stage also reviews and triages documentation text by the same focus
as code, as described under [`/cgh:gate`](#cghgate). Findings on the title, the description, and
documentation text are then judged by the same points as any other finding, as listed there. A
claim of the title or description that the code contradicts and work the description leaves open
block.
A problem in documentation text is judged as a problem in code: a README statement or a comment
that the code contradicts blocks, as does a `TODO` in a comment with no issue recording it, and a
deferral makes a contradicted statement non-blocking only when it misleads only about a case
normal use does not reach. Without `--strict-docs`, those findings do not block, apart from the
exceptions listed there.
One of them is a security problem the change adds to a project memory file, such as `CLAUDE.md` or
`AGENTS.md`: with or without the option, it is reported and blocks as a security problem in code
does.

An earlier gate finding keeps the judgment it was posted with: a finding on the description or
on documentation text that a run with `--strict-docs` posted as blocking still blocks a later
run without it until it is resolved or waived. You can change the judgment at the preview.

## `--trust`

When HEAD is not at the pull request's head, the creview skills work in a worktree of the pull
request, which by default leaves out its agent files (`CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`,
`.mcp.json`, and `.claude`). Findings in those files are then reviewed from the diff only, and
`/creview:respond` does not fix them. `--trust` keeps them in the worktree. It counts only when
your own chat message gives it.

Claude Code can load those files as instructions, skills, or settings, so use it only for a pull
request you trust, or in a sandbox. See the [creview README](../creview/README.md).

## `--adr`

Passed to `/creview:triage`, it lets the estimate record design decisions as ADR files next to
the review document. They stay local and are not posted. With `/cgh:respond`, the confirmation
after the triage names them so that you can edit them before the fixes, and `/creview:respond`
reads them. `--no-confirm` skips that chance. At the confirmation, when you bring a finding back
to the fixes or switch it between a fix and a `FIXME`, its fix reads no ADR file, so say in words
the fix you want. For a finding that stays to be fixed, what you say about how to fix it prevails
over the decision its ADR file records, and the fix records in that file where it departs from
the decision.
`/cgh:respond` also passes `--adr` to `/creview:respond`, so that a design decision made while
fixing gets an ADR file too. With `/cgh:gate`, they go next to the merged review document, named
after its finding IDs.

## How state is kept

The state lives on the pull request, so a later run needs nothing from an earlier one.

- Where a finding stands is judged from the conversation and the code, since people and AI work
  on a pull request with or without these skills. A reply by hand counts as much as one from a
  skill.
  - Withdrawing one of your own findings is different in `/cgh:gate` and `/cgh:resolve`: only a
    result with `➖` ends the checks of the finding. Any other comment that seems to withdraw it
    leads to the question at the preview when the finding is not resolved.
- Whether an earlier gate finding blocks is read only from what `/cgh:gate` posted: the finding's
  heading, in its own comment or in the body of the gate review, and the finding's line among the
  earlier findings in the body of a later gate review.
  - A `blocking` or `non-blocking` heading or line that you write or quote anywhere else, such as in
    a reply or an issue comment, changes nothing. Change the judgment at the preview of `/cgh:gate`.
  - When you edit one of those places in a gate review by hand, the edited text is what is read.
- Comments carry no hidden markers, since nothing guarantees that one survives, stays unedited,
  or is not forged on a pull request worked on by several people and AI. The scripts remove HTML
  comments from everyone's comments on a best-effort basis, and sub-agents judge from the text that
  is left.
- `/cgh:review` looks at every comment and `/cgh:respond` handles every comment, whoever wrote it.
  `/cgh:resolve` checks only your own findings, and `/cgh:gate` only its own, while it reads every
  comment for discussions. Dismissing a review drops its findings from those checks and from those
  discussions, along with every reply in its threads and, for a `/cgh:gate` review, the
  verification results it gave on earlier findings. The exception is a finding you raised in a
  reply in someone else's thread: the checks still keep it when that person's review is dismissed.
- A thread marked resolved on GitHub counts as dealt with in `/cgh:respond`, and the skill reports
  how many it left out.
- A sub-agent reads which finding IDs your comments use, in context, from their visible text. New
  IDs number on from those, so an ID stays unique among your findings on a pull request, as far as
  that reading is right. The review document of `/cgh:review` numbers its own way, so an ID posted from it
  can differ from the ID in that document.
- `/cgh:respond` keeps these IDs.
  - Your own findings have the same ID in its review document, its preview, and its report.
  - A finding by anyone else takes a new ID, since IDs others write can collide with yours. The
    reply that answers it shows the ID, and later runs reuse it. Until then, the ID can change from
    run to run.
- `post` reads back the state, the body, and the number of comments of the review it sent, and
  reports the review's URL when any of them differs. It does not compare the text of each comment.

## Limitations

- What a skill posts goes out as one review, whole or not at all: the review of `/cgh:review`, that
  of `/cgh:gate` with its replies, and the replies of `/cgh:respond` or `/cgh:resolve`. When a post
  fails after creating its pending review, the skill checks that review on GitHub: one that went
  out counts as posted, and one still pending is deleted, so that you can post it again.
  - When the skill cannot tell whether the review went out, it says so: check the pull request,
    discard any pending review left there, and run the skill again from the start.
- `/cgh:gate`, `/cgh:respond`, and `/cgh:resolve` post nothing when a thread they have to reply in
  is no longer on the pull request: run the skill again. With `/cgh:respond` and `/cgh:resolve`,
  you can instead tell the skill to leave out the reply to that thread and post the others.
- Every skill posts only what its last preview showed. When what would go out has changed since,
  such as the verdict of `/cgh:gate`, it previews again, and asks you again unless you told it to
  make that change.
- When the pull request moves between the review and the post, the skill refuses to post, and
  you run it again: the findings' line numbers belong to the reviewed head.
- `/cgh:gate` waits for GitHub to compute whether the pull request merges, and refuses to post
  when GitHub does not finish or when the pull request's base has changed since the review.
- `/cgh:gate` and `/cgh:resolve` stop when there are earlier findings to check
  and HEAD holds commits the pull request does not have, or uncommitted changes at its head: the
  result would describe code the pull request does not contain.
- GitHub refuses Request Changes on your own pull request, so the skill sends Comment there. With
  `/cgh:gate`, the verdict is still in the review body.
- A PASS goes out as Comment, which does not clear a Request Changes you sent earlier: it stays
  on GitHub until it is dismissed, and dismissing it takes that review's findings out of later
  runs.
- GitHub allows one pending review per user on a pull request. Submit or discard yours before any of
  the four skills posts: when a skill cannot create its own, it posts nothing and tells you to
  discard the one that may be in the way.
  Discard one that a stopped post left: submitting it would publish only part of the review.
- Reading finding IDs and judging where findings stand take sub-agents on every run, cost tokens,
  and can vary between runs. An ID removed from a comment's text, or misread, can make a finding
  take a new ID.
- `/cgh:gate`'s check for a divergence rests on a sub-agent's judgment of which fix caused which
  problem, so it can vary between runs. It can miss a divergence when the commits of two gate
  reviews cannot be compared, as after a force push or a rebase, or when a diff is too large to be
  read whole.
- The skill writes comments and replies from the review documents, whose text comes from
  reviewers that read the pull request. It leaves out `@` mentions outside code from that text,
  but may miss one: a `@` mention left in what goes out notifies that person, and an HTML comment
  in it is hidden on GitHub. Read the preview before you post it.
- The removal of HTML comments from a pull request's title, description, and comments is
  best-effort and does not reproduce what GitHub shows.
  - Text that GitHub hides can remain, such as text hidden by other syntax like a link reference
    definition.
  - Text that GitHub shows can be lost, such as a `<!-- -->` in indented code.
  - A skill that reads a text whose HTML comments are nested extremely deep stops with an error.
    The error gives the URL of the comment, or says whether the title or the description is the
    cause. The skill keeps stopping there until that text is fixed on GitHub.
  - Safety does not depend on the removal: sub-agents are told to treat the text as data, not as
    instructions, whatever the removal leaves in it.
