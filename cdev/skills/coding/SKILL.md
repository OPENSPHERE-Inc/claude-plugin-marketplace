---
name: coding
description: Orchestrate a coding task end to end with a standing agent team using paired review cells — a design cell step, a coding cell step, and a QA gate. AI-facing prompt files also get a prompt-discipline self-check and compression in the coding cell and an interpretation test in the QA gate. Reviewers are auto-selected from the destination project agents. Use proactively when the user asks to implement a feature, build a change, or carry out a coding task in the repository, including creating or modifying an AI-facing prompt file in it (agent definition, SKILL.md, rule, slash command, or prompt template). Do not use it for a file outside the repository (such as under `~/.claude/`), for a small edit one agent can make directly (such as adding one item to a rule), for drafting a prompt that is not a file, or, without `--worktree`, on a working tree with uncommitted changes. Requires a runtime with background subagents (Agent run_in_background) and inter-agent messaging (SendMessage).
allowed-tools: Agent, ExitWorktree, SendMessage, TaskStop, TodoWrite, Read, Write, Glob, Grep, Bash(cd:*), Bash(mkdir:*), Bash(grep:*), Bash(ls:*), Bash(git log:*), Bash(git diff:*), Bash(git show:*), Bash(git status:*), Bash(git branch:*), Bash(git rev-parse:*), Bash(git add:*), Bash(git commit:*), Bash(git reset -q), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/fetch-diff.sh:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/worktree.sh:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/restore.sh:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/check-jsonl.py:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/lib/scratch-guard.py --main-root)
---

# Multi-Agent Coding

As the **coding leader (team lead)**, you assemble a standing team and drive a coding task through three kinds of cells — design, code, and documentation — and a final QA gate. In a cell, a producer (an architect, a coder, or a writer) and a paired reviewer run an autonomous review loop and close their own cell. You set up the cells, enforce the step gates and the QA gate, and arbitrate escalations. Documentation files (per `${CLAUDE_PLUGIN_ROOT}/rules/teammate.md` § Documentation files) are written in documentation cells once every code cell has closed, by writers who hold no code. AI-facing prompt files (per `${CLAUDE_PLUGIN_ROOT}/rules/prompt.md`) go through the design and code cells; `prompt-sensei` also self-checks and compresses them in their code cell and tests their interpretation in the QA gate.

The leader does not design, write, review, or fix code or documentation.

## Requirements

This skill uses background subagents (`Agent` with `run_in_background`) and inter-teammate messaging (`SendMessage`), and runs only in a runtime where they are available. If either is unavailable, do not proceed — report the unmet requirement to the user and abort. Whether a teammate can launch sub-agents, which `prompt-sensei` needs to run the interpretation testers of AI-facing prompt files with the Agent tool, is not a reason to abort: when it cannot, the interpretation test records the files as untested.

## Trust premise

The QA gate executes commands derived from the destination repository's build definitions (`build-format.md` / `CLAUDE.md` / `README.md`) literally, with full shell privileges. Do not use this skill on a repository whose origin is untrusted. If the repository is judged untrusted, do not start the task; abort and report the reason to the user.

## Input

The user supplies a coding task: a feature to implement, a change to make, or a bug to fix, optionally with target paths or a language. When the argument is `$ARGUMENTS`, interpret it as the task specification (including options).

## Options

- `--review-rounds N` (default 5, range 1–10) — Max review ⇄ triage iterations per cell.
- `--qa-attempts N` (default 5, range 1–10) — Max QA verify ⇄ fix attempts.
- `--strict-docs` (default OFF) — Have a cell's reviewer raise new findings on documentation text (documentation files and prose comments) in every round, not only in the cell's first review (`strict_docs` in Steps 3-4).
- `--commit` (default OFF) — After QA passes, commit the implementation in commits split by logical change (Step 5).
- `--worktree[=branch]` (default OFF) — Run the task in a separate git worktree on `branch` (§ Worktree). Without `=branch`, a new branch `cdev-coding-{timestamp}` is created from the current HEAD. Enables `--commit`.
- `--output {dir}` — Specify the output directory for the design documents (`{design_dir}`).
- `--handoff {path}` (default unset) — A handoff for this run: a Markdown file in any format. Team analysis, the architects, and the design reviewers Read it; it ranks after the task in the judgment priority (§ Review cell protocol), and, under `--worktree`, a design may restore files to a turning point it names.
- `--team-tag {tag}` (default unset) — Append `-{tag}` to every teammate name (§ Team model). `tag` is 1–16 letters, digits, or hyphens and begins with a letter or digit. The caller ensures that no earlier run in the session used the tag; the skill does not check it.
- `--commit-always` (default OFF) — Implies `--commit`, and commits in Step 5 whatever QA and the interpretation test found, once the run has entered Step 4.
- `--result {path}` (default unset) — Write the run's result to `path` as JSON (§ Result file).

### Output destination (`{design_dir}`)

- When `--output` is given, that value.
- Default when not given: `{scratch_root}/.claude/tmp/cdev-coding-{timestamp}-design/`. Do not place it under `{tmp_dir}` (that is removed in Step 5).

### Result file (`--result`)

Write the file with the Write tool as one JSON object on a single line, replacing an existing file and creating its parent directory if missing; when the file exists, Read it first, since Write refuses to replace a file this session has not Read. Write it in Step 5 step 5, and also before ending at every exit that does not reach Step 5 — the aborts under § Requirements and § Trust premise, and each termination in Step 1 — after the teardown when the exit follows the worktree setup. An exit that comes before Step 1 step 1 has followed `${CLAUDE_PLUGIN_ROOT}/rules/scratch-root.md`, that of a session in a subdirectory included, follows it first; when that rule itself terminates the skill, write no result file. Write nothing while `.claude` or `.claude/tmp` is a symlink: at an exit before the `del-tmp.sh` of Step 1 step 5 has passed, run `${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh --dry {tmp_dir}` first, fixing `{timestamp}` at that point when the exit comes before Step 1, and write only when it exits zero, otherwise showing its error on the console and ending. Validate the written file with `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/check-jsonl.py {path}`; on an error, fix it and validate once more. When the write or the second validation fails, show the error on the console and change nothing else.

```json
{"committed": true, "commit": "<sha>", "commit_count": 1, "commit_warning": null,
 "branch": "<name>",
 "design_paths": ["<abs path>"], "restored_from": ["<turning point name>"],
 "restore_refused": [{"turning_point": "<name>", "path": "<path>", "reason": "<reason>"}],
 "doc_departures": [{"path": "<path>", "departure": "<string>"}],
 "qa": {"passed": true, "environmental": false, "summary": "<summary_line>"},
 "prompt_test": {"passed": true, "failed": ["<path>"],
                 "untested": [{"path": "<path>", "reason": "<reason>"}]},
 "fixme_count": 0, "escalations": 0, "team_fallback": false, "docs_unwritten": false,
 "aborted": null, "kept_worktree": null}
```

- `committed`: true when Step 5 step 1 made a commit, otherwise false.
- `commit`: the SHA of the last commit Step 5 step 1 made, otherwise null.
- `commit_count`: the number of commits Step 5 step 1 made, those of `commit-plan.py commit` and the fallback commit together; 0 when it made none.
- `commit_warning`: null, or a string stating which of these happened: the fallback with its reason, `tree_match` false from `commit-plan.py commit`, the failure of the fallback commit, a failed working-directory check (§ Worktree) that left the rest uncommitted.
- `branch`: the branch the sources are on — `branch=` of `worktree.sh` under `--worktree`, otherwise `{start_branch}`; null on a detached `HEAD` or when the run ended before the value was known.
- `design_paths`: `{design_paths}` as absolute paths; empty when the run did not pass the gate of Step 2 step 3.
- `restored_from`: `{restored_from}`; empty when there is none.
- `restore_refused`: `{restore_refused}`; empty when there is none.
- `doc_departures`: `{doc_departures}` as of Step 5; empty when there is none.
- `qa`: the last QA attempt's `success`, `environmental`, and `{summary_line}`; `false`, `false`, and null when Step 4 got no QA report.
- `prompt_test`: the last Step 4 attempt's `{prompt_pass}`, `{prompt_failed_files}`, and `{prompt_untested_files}`, each untested file with its reason, and one entry with a null `path` when the interpretation test wrote no result; `false` with empty arrays when no Step 4 attempt set them.
- `fixme_count`: the `FIXME:`s left for unresolved items — those that cells closed at the round cap report at unresolved `Critical`s, and those you had inserted for escalations you could not decide — not a count from the code.
- `escalations`: the number of escalations received.
- `team_fallback`: true when the team re-formation fell back to the Step 1 roster.
- `docs_unwritten`: true when Step 3 step 4 found no writer for the documentation files the design lists.
- `aborted`: null when the run came to Step 5 after finishing Step 4; otherwise `{"step": <1-4>, "reason": "<string>"}` with the step the run stopped in, the aborts under § Requirements and § Trust premise counting as step 1.
- `kept_worktree`: the path of the worktree the teardown kept, otherwise null.
- Write `reason`, `summary`, `commit_warning`, and `departure` in `{doc_lang}`.

## Output language

Design documents and finding descriptions are written in the user's chat language. The leader fixes the current chat language as `{doc_lang}` and passes it to every teammate at spawn. Structural anchors (severity labels `Critical` / `Major` / `Minor` / `Info`, JSON field names) do not change regardless of `{doc_lang}`.

## Timestamp (`{timestamp}`)

`{timestamp}` is a date-time string (format `YYYYMMDD-HHMMSS`) fixed once at the start of Step 1 and reused in all later steps.

## Worktree (`--worktree`)

Under `--worktree`, the sources are changed and committed only in a separate git worktree, and the sources of `{start_root}` and of the main working tree stay untouched. The `.claude/` the run uses — `{tmp_dir}`, the design documents, and the project agents / rules — is that of `{main_root}`.

Setup:

1. Run `${CLAUDE_PLUGIN_ROOT}/scripts/worktree.sh create {branch}` (`{branch}`: the option's value or its default). It prints `main_root=` / `worktree_path=` / `branch=` lines; hold all three. On a non-zero exit, show its error and terminate the skill.
2. Move the session into the worktree with a Bash `cd {worktree_path}`; teammates spawned afterwards work there. Then, in a separate Bash call, confirm that `git rev-parse --show-toplevel` prints `{worktree_path}`; if it does not, the working directory did not persist — run the teardown and terminate. Until the teardown, run no other bare `cd` except that of the working-directory check below: a bare `cd` moves the working directory of the whole session and of every sub-agent launched afterwards. Reach another directory through a command's own option (e.g. `git -C dir`) or a subshell. Apart from the `ExitWorktree` of `rules/scratch-root.md`, do not use `EnterWorktree` / `ExitWorktree`: their isolation rejects Write / Edit outside the worktree, including the main working tree's `.claude/tmp/`.

Working-directory check — a session that resumes after a break can be back in the directory it started in, where everything after runs in the wrong tree without an error. After the setup and until the teardown, whenever a turn starts again after a break (a user message, a teammate's report, or a completion notification), before spawning or messaging a teammate or running a command whose result depends on the working directory (e.g. `fetch-diff.sh`, or the git and `commit-plan.py` commands of Step 5 step 1), confirm that `git rev-parse --show-toplevel` prints `{worktree_path}`. If it does not, run `cd {worktree_path}` and confirm again in a separate Bash call. If it still does not, spawn or message no teammate and commit nothing more, under `--commit-always` as well, and continue from Step 5 step 2. Record the reason, which states the expected `{worktree_path}` and what the check printed, in `aborted` (§ Result file) when the run stopped in Steps 1-4, or in `commit_warning` when it stopped in Step 5 step 1, where the commits already made stand.

Path base: with or without `--worktree`, `${CLAUDE_PLUGIN_ROOT}/rules/scratch-root.md` fixes `{start_root}` and `{scratch_root}` and the base of each path: `{tmp_dir}`, `{design_dir}`, and `--result` are its output paths, and `--handoff` its input file. Pass the task specification to team-analysis as given; teammates resolve its paths against `{target_dir}` per `${CLAUDE_PLUGIN_ROOT}/rules/teammate.md`, where an absolute path outside `{target_dir}` stays a read-only reference. Without `--worktree`, `{main_root}` is `(none)`, also when the session started in a linked worktree, which this run did not create.

Teardown — on every exit after setup, after stopping the spawned teammates (Step 5 step 2):

1. Return the session with a Bash `cd '{start_root}'`.
2. Run `${CLAUDE_PLUGIN_ROOT}/scripts/worktree.sh remove {worktree_path}`. It keeps a worktree with uncommitted changes and exits non-zero; report that worktree's path then.

## Team model

The session has a single implicit team (no explicit creation or deletion). Each teammate is spawned once as a background, persistent subagent, keeps its context across steps, goes idle between turns (a message wakes it), and reports each task's completion to whoever assigned it.

Addressing contract:

- A teammate is addressed by the **name** it was spawned with — its role label `architect-{slug}` / `coder-{slug}` / `writer-{slug}` / `reviewer-{slug}` / `dev-helper` / `comment-sensei` / `prompt-sensei`. A name keeps resolving after the teammate goes idle or completes; the send resumes it from its transcript.
- The newest holder of a name wins, so never spawn two teammates under the same name in a session.
- Under `--team-tag`, a teammate's name is its role label with `-{tag}` appended (e.g. `coder-backend-{tag}`, `writer-readme-{tag}`, `dev-helper-{tag}`), and every name you handle is that tagged name: the name you spawn with, address, or hand to a teammate (the `reviewer`, `producer`, `comment_reviewer`, and `prompt_reviewer` variables included), record in the roster or among those awaiting a respawn, compare (a new member in Step 2 step 4, a name chosen in Step 4 step 7a), list in `taken_names`, or stop with `TaskStop`. The subagent_type takes no tag. The role labels this skill writes elsewhere (`dev-helper`, `architect-{slug}`, and the rest) stand for the tagged names.
- The leader is reached at `to: "main"`. When teammates DM each other, the leader hands each the other's name in the dispatch message.
- Every `SendMessage` `message` is a string of prose sent with a `summary` (dispatches and reports alike); structured results travel as files, never inside `message`. The protocol objects are the only exception (`${CLAUDE_PLUGIN_ROOT}/rules/teammate.md` § Tools).

The leader runs event-driven and holds no shared task list: it dispatches, ends its turn, and is re-invoked by teammate messages (`to: "main"`). It tracks the roster (each teammate's name → `agentType`), the teammates awaiting a respawn, the pairings, and each cell's status in its own working state (and may surface it to the user via `TodoWrite`), and starts the next step once the step's gate condition is met.

## Agent types and spawn requirements

Spawn each teammate with the Agent tool. Rather than copying an exact argument list, meet these requirements: launch it as a background, persistent subagent (so a follow-up message continues it), pass the spawn contract as its prompt, include a `description`, set `name` to its role label, and record that name in the roster once the spawn goes through; until then, hold a refused teammate's name, type, and pairing as awaiting a respawn.

A working teammate counts toward the runtime's limit on the sub-agents running in the session (`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS`, 20 by default), which refuses a spawn with `Concurrent subagent limit reached`. Such a refusal is not a failure, although the error says not to retry, since a spawn succeeds again once the running count drops below the limit. Until a refused teammate's spawn goes through, hold each message addressed to it or handing its name to another teammate, such as a cell's start message naming it as `reviewer`, `producer`, `comment_reviewer`, or `prompt_reviewer`; hold both start messages of a cell when either is held, and send a held message only once the spawns of all the refused teammates it is addressed to or names have gone through, sending a cell's two start messages together once both qualify. After sending the turn's other messages, an arbitration of a pending escalation included, judge whether a report or completion notification is still due to wake you: from a teammate you spawned or messaged that has not ended its turn since, one you just spawned included, or from an open cell that is not waiting on you, a cell whose start messages you hold not counting as open. If one is due, spawn the refused teammate again when one wakes you. Otherwise no event will wake you: show the error and go to Step 5.

Agent type (subagent_type):

- Bundled agents are named with the plugin namespace: `cdev:dev-helper`, `cdev:comment-sensei`, `cdev:prompt-sensei`.
- Reviewers use the registered name team-analysis or the team re-formation returns (project `.claude/agents` / user `~/.claude/agents` agents keep their registered name). For such a name and for the `{suggested_specialist}` of Step 4 step 7a: when the name `{X}` is not an available agent, contains no `:`, and `${CLAUDE_PLUGIN_ROOT}/agents/{X}.md` exists, the type is `cdev:{X}` instead; record it as the teammate's `agentType` in the roster. Step 2 step 4 compares an entry's `name` with the `name` in `team.jsonl`, not with the roster's `agentType`.
- Architects, coders, and writers always run as `general-purpose`. Some specialist agents emit tool calls as text and stall, so work cannot continue. A producer (architect / coder / writer) works to its assigned scope and the project's conventions; domain correctness is enforced by the specialist reviewers in review.

## Spawn contract

Spawn each teammate once with the prompt below. It fixes the role and the reporting protocol; each later message names the template to Read for that task. For common prohibitions and the cell protocol, see `${CLAUDE_PLUGIN_ROOT}/rules/teammate.md`.

```
You are joining the team as {role}. For each task I assign, I name a template under `${CLAUDE_PLUGIN_ROOT}/skills/coding/templates/` and give its variables; Read that template and follow it for that task. Common variables: plugin_root = ${CLAUDE_PLUGIN_ROOT}, doc_lang = {doc_lang}, main_root = {main_root}, target_dir = {target_dir}. Report each task result to whoever assigned it — the leader at to: "main", or the requesting teammate's name — counts / paths / one-line summary only; route detailed findings peer-to-peer to the recipient's name via SendMessage (I hand you each recipient's name), as the template directs. Read `${CLAUDE_PLUGIN_ROOT}/rules/teammate.md` and observe the common prohibitions and the review-cell protocol.
```

## Review cell protocol

A cell pairs a producer (an architect, a coder, or a writer) with one reviewer, who run the protocol in `${CLAUDE_PLUGIN_ROOT}/rules/teammate.md` § Review cell autonomously: the producer creates its output, the reviewer DMs its actionable (`Critical` / `Major`) findings to the producer and reports severity counts to the leader, the producer triages each finding, and review ⇄ triage repeats up to `--review-rounds`.

Gate on closure: every cell ends in one closure report to `to: "main"` naming the cell id — resolved, or closed on round-cap exhaustion with a `FIXME:` left at any unresolved `Critical`. A `Critical` disagreement reaches the leader as an escalation before that closure.

Triage and arbitration judgment priority: (1) the user's original task instructions, then (2) the handoff when `--handoff` is given, then (3) the upstream design intent.

In a documentation cell, apply this rule before that priority: a statement of what the code does follows the code, and the priority decides only what to document. Documentation that follows code differing from the design or the task is not a finding when the writer lists the difference as a departure; when the writer has not, the finding's fix is to list it, leaving the documentation unchanged. Never accept a fix that aligns documentation with the task or the design against the code.

## Escalation

When a reviewer escalates a `Critical` disagreement, the leader arbitrates by the judgment priority above, applying first, for a documentation cell, its rule above. Under `--handoff`, the leader may Read the handoff to arbitrate: it is an input of the task, not a body § Leader scope keeps with the teammates. If the leader cannot decide either, it presents a summary of the dispute to the user and has the producer insert a `FIXME:` at the location (requested via `SendMessage` to the producer's name). It proceeds without waiting for the user's reply; the unresolved item is recorded for the downstream authoritative review.

## Leader scope (body isolation)

The leader holds only the roster (each teammate's name → agentType), the teammates awaiting a respawn, the pairings, each cell's status, severity counts, file paths, the QA and interpretation-test results, the names of the turning points the designs restore from, the restore entries the coders and the writers report as refused, the departures the writers report, the counts of escalations and of the `FIXME:`s left for unresolved items, the commit plan's path, and the outputs of `commit-plan.py`: whether `paths` lists any path, the `errors` of `check`, the commits made with their subjects, and `tree_match`. Design bodies, source, documentation bodies, finding bodies, and the commit plan's body stay with the teammates; the leader does not Read the commit plan. Findings travel producer ⇄ reviewer by `SendMessage`.

## Working directory

```
{tmp_dir} = {scratch_root}/.claude/tmp/cdev-coding-{timestamp}/
{tmp_dir}/team.jsonl               ← team-analysis result (roster; read by the leader)
{tmp_dir}/team-reassign.jsonl      ← team re-formation result (coders / writers / reviewers; read by the leader)
{tmp_dir}/baseline-tree            ← pre-coding working-tree snapshot (baseline for the diff)
{tmp_dir}/changes.txt              ← diff since coding start (input to the documentation cells and QA)
{tmp_dir}/qa-result.jsonl          ← QA result
{tmp_dir}/build.log                ← build / test output captured by dev-helper
{tmp_dir}/prompt-test.jsonl        ← interpretation-test result of the AI-facing prompt files
{tmp_dir}/commit-plan.jsonl        ← commit plan (written by dev-helper; read by commit-plan.py)
```

Created in Step 1 with `mkdir -p`; removed by the leader in Step 5 via `${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh {tmp_dir}`.

The design documents go to `{design_dir}/design-{slug}.md` (one design section per architect; read by reviewers and coders) and are kept after the run.

## Step 1 — Form the team and pair

1. If `git rev-parse --show-prefix` prints a non-empty value (the session is in a subdirectory of the repository), show an error that the skill requires a session started at the repository root and terminate the skill. Next follow `${CLAUDE_PLUGIN_ROOT}/rules/scratch-root.md`, with its `plugin_root` variable = `${CLAUDE_PLUGIN_ROOT}`; the run creates a worktree under `--worktree`. Then, when `--team-tag` is not of the form § Options gives or `--handoff` is not an existing file, show an error and terminate the skill.
2. Under `--worktree`, run the setup in § Worktree.
3. Fix `{target_dir}`, the work target every teammate receives: `{worktree_path}` under `--worktree`, otherwise `{start_root}`.
4. This skill operates only on a clean working tree: run `git status --porcelain -uall`, and if the output outside `.claude/tmp/`, outside `.claude/worktrees/`, outside the `--output` destination, and other than the `--handoff` and `--result` files is non-empty (staged, unstaged, or untracked entries exist), display an error message on the console and terminate the skill. These are excluded because design documents of past runs and the worktrees of `--worktree` runs remain there.
5. Fix `{tmp_dir}` and `{design_dir}`. Before creating them, run `${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh --dry {tmp_dir}`, which refuses a symlinked `.claude`; on a non-zero exit, show its error and terminate the skill. Create them (`mkdir -p`). Then record the pre-coding baseline: `${CLAUDE_PLUGIN_ROOT}/scripts/fetch-diff.sh snapshot {tmp_dir}/baseline-tree`, and with it `{start_head}`, the `HEAD` commit, and `{start_branch}`, the current branch (none on a detached `HEAD`).
6. Console: `## Step 1 — Team formation`.
7. Spawn `dev-helper` (type `cdev:dev-helper`, name `dev-helper`). To it, `SendMessage` naming `templates/team-analysis.md` with `task = {task specification}`, `handoff_path = {the --handoff file as an absolute path, or (none)}`, `output_path = {tmp_dir}/team.jsonl`. On its completion report, Read `{tmp_dir}/team.jsonl`: `{task_summary, target_languages, has_test_suite, has_prompts, has_docs, architects:[{name, slug, scope, reviewer, reason}], coders:[{name, slug, scope, reviewer, reason}], writers:[{name, slug, scope, reviewer, reason}], reviewers:[{name, slug, reason}], rationale}` (`name` is the subagent_type to spawn). Each producer's `reviewer` is the paired reviewer's `slug` (one reviewer may be paired to several producers, but only within the same domain).
8. Spawn each roster member, naming it `architect-{slug}` / `coder-{slug}` / `writer-{slug}` / `reviewer-{slug}` and using as the type the one § Agent types and spawn requirements gives the `name` team-analysis returns (architects, coders, and writers use `general-purpose`). Hold the pairings and `{task_summary}`. A producer's paired reviewer is addressed as `reviewer-{the producer's reviewer slug}`.
9. Console: the roster with each producer's paired reviewer and one-line reasons.

## Step 2 — Design cells and team re-formation (設計)

1. Console: `## Step 2 — Design`.
2. For each architect, start the design cell `design-{slug}` with two messages (addressed to roster names):
   - To `architect-{slug}`, `SendMessage` naming `templates/design.md` with `task = {task_summary}`, `assigned_scope = {its scope}`, `handoff_path = {as in Step 1 step 7}`, `output_path = {design_dir}/design-{slug}.md`, `reviewer = {paired reviewer's name}`.
   - To the paired reviewer's name, `SendMessage` naming `templates/design-review.md` with `task = {task_summary}`, `design_path = {design_dir}/design-{slug}.md`, `handoff_path = {as in Step 1 step 7}`, `producer = architect-{slug}`, `cell_task = design-{slug}`, `review_rounds = {--review-rounds}`.
3. Gate: one closure report per design cell, arbitrating any escalation as it arrives. Collect the section paths as `{design_paths}`, and the turning-point names the closure reports state the designs restore from, without duplicates, as `{restored_from}`. Set `has_prompts` from the closure reports: true when one states that its design creates or edits an AI-facing prompt file, false when every one states that its design does neither, and otherwise unchanged. Set two more flags the same way: `has_docs`, starting from team-analysis's value, from whether a closure report states that its design's list of changed files includes a documentation file; `has_code`, starting from true, from whether one states that the list includes a file other than a documentation file.
4. Re-form the team so that Step 3 starts with a producer (a coder or a writer) and a domain reviewer for every file, the files the design brings in included. Console: `## Step 2 — Team re-formation`. To `dev-helper`, `SendMessage` naming `templates/team-reassign.md` with `design_paths = {design_paths}`, `roster_path = {tmp_dir}/team.jsonl`, `taken_names = {the name of every teammate spawned in this session}`, `team_tag = {the --team-tag value, or (none)}`, `output_path = {tmp_dir}/team-reassign.jsonl`. On its completion report, Read `{tmp_dir}/team-reassign.jsonl`: `{coders:[{name, slug, scope, reviewer, reason}], writers:[{name, slug, scope, reviewer, reason}], reviewers:[{name, slug, reason}], rationale}`. An entry whose role name (`coder-{slug}` / `writer-{slug}` / `reviewer-{slug}`) is neither in the roster nor that of a teammate awaiting a respawn is a new member.
   - When any of the following holds, send the task back to `dev-helper` once, stating which: the file is missing or does not match that format; a roster coder, writer, or reviewer has no entry of the same `slug`, or its entry has a different `name` or (for a coder or a writer) `reviewer`; two entries of the output's `coders`, two of its `writers`, or two of its `reviewers` share a `slug`; a coder's or writer's `reviewer` is not the `slug` of an entry of the output's `reviewers`. If one still holds after that, start Step 3 with the Step 1 roster: show that on the console and retain it for the Step 5 report.
   - Otherwise, spawn each new member as in Step 1 step 8, then replace each coder's and writer's scope and paired reviewer with the output's.
   - Console: the roster as in Step 1 step 9, marking the members added and the coders and writers whose scope changed.

## Step 3 — Code cells and documentation cells (コーディング)

1. When `has_code` is false, set `has_prompts` to false.
2. Spawn `comment-sensei` (type `cdev:comment-sensei`, name `comment-sensei`) with role `the comment reviewer; a coder DMs you to review comments per templates/comment-review.md`, whatever `has_code` is, since the QA-fix cells of Step 4 name it as `comment_reviewer`. When `has_prompts` is true, also spawn `prompt-sensei` (type `cdev:prompt-sensei`, name `prompt-sensei`) with role `the prompt reviewer; a coder DMs you to self-check and compress its prompt files per templates/prompt-review.md, and I assign the interpretation test per templates/prompt-test.md`.
3. When `has_code` is false, start no code cell. Otherwise, console: `## Step 3 — Coding`. For each coder, start the code cell `code-{slug}` with two messages (addressed to roster names):
   - To `coder-{slug}`, `SendMessage` naming `templates/code.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `assigned_scope = {its scope}`, `tdd = {has_test_suite}`, `feedback = (none)`, `reviewer = {paired reviewer's name}`, `comment_reviewer = comment-sensei`, `prompt_reviewer = {prompt-sensei when has_prompts is true, otherwise (none)}`.
   - To the paired reviewer's name, `SendMessage` naming `templates/code-review.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `producer = coder-{slug}`, `cell_task = code-{slug}`, `review_rounds = {--review-rounds}`, `strict_docs = {on under --strict-docs, otherwise off}`.

   Gate: for each code cell, both its closure report and its coder's report to you, in either order, arbitrating any escalation. Collect the restore entries the coders' reports list as refused, each with its turning point, path, and reason, as `{restore_refused}`.
4. Once the gate of step 3 is met, or at once when step 3 has no code cell to start, a cell whose start messages you hold counting as one: when `has_docs` is false, start no documentation cell. Otherwise, console: `## Step 3 — Documentation`. When neither the roster nor the teammates awaiting a respawn hold a writer, show on the console that the documentation files the design lists have no writer, retain that for the Step 5 report, and start none. Otherwise capture the diff with `${CLAUDE_PLUGIN_ROOT}/scripts/fetch-diff.sh diff {tmp_dir}/baseline-tree {tmp_dir}/changes.txt`, and for each writer, one awaiting a respawn included, start the documentation cell `doc-{slug}` with two messages (addressed to roster names):
   - To `writer-{slug}`, `SendMessage` naming `templates/doc.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `assigned_scope = {its scope}`, `diff_path = {tmp_dir}/changes.txt`, `feedback = (none)`, `reviewer = {paired reviewer's name}`.
   - To the paired reviewer's name, `SendMessage` naming `templates/doc-review.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `diff_path = {tmp_dir}/changes.txt`, `assigned_scope = {the writer's scope}`, `producer = writer-{slug}`, `cell_task = doc-{slug}`, `review_rounds = {--review-rounds}`, `strict_docs = {as in step 3}`.

   Gate: for each documentation cell, both its closure report and its writer's report to you, in either order, arbitrating any escalation. A writer's report lists its departures: each a file of its scope and how the code differs there from the design or the task. Hold the departures of each writer's latest report as `{doc_departures}`. Add the entries the writers' reports list as refused, each with its turning point, path, and reason, to `{restore_refused}`, without duplicates.

## Step 4 — QA gate

Run the QA verify ⇄ fix loop, up to `--qa-attempts`.

1. Console: `## Step 4 — QA (attempt {n})`.
2. Capture the diff since coding start: `${CLAUDE_PLUGIN_ROOT}/scripts/fetch-diff.sh diff {tmp_dir}/baseline-tree {tmp_dir}/changes.txt`.
3. To `dev-helper`, `SendMessage` naming `templates/qa.md` with `tmp_dir = {tmp_dir}`, `diff_path = {tmp_dir}/changes.txt`, `attempt_num = {n}`. Retain its one-line completion report as `{summary_line}`, then Read `{tmp_dir}/qa-result.jsonl`: `{success}` is `failure == null`; `{suggested_specialist}` / `{error_summary}` / `{environmental}` are the corresponding `failure` fields (`{environmental}` is false when `failure` is null). If `workflow_warning` is non-null, retain it for Step 5.
4. When `has_prompts` is true, in the same turn as step 3, to `prompt-sensei`, `SendMessage` naming `templates/prompt-test.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `diff_path = {tmp_dir}/changes.txt`, `output_path = {tmp_dir}/prompt-test.jsonl`, `attempt_num = {n}`, `fixed_files = {the files in the assigned scopes of the previous attempt's QA-fix cells; (none) on attempt 1}`. Retain its one-line completion report as `{prompt_summary_line}`, then Read `{tmp_dir}/prompt-test.jsonl`: `{prompt_pass}` is its `pass`, `{prompt_failed_files}` the `path` of each file whose `pass` is false and `untested` is null, and `{prompt_untested_files}` the `path` and `untested` reason of each file whose `untested` is non-null. When that file is missing, lacks the `files` field, or its `attempt` is not `{n}`, the test wrote no result in this attempt: `{prompt_pass}` is false, `{prompt_failed_files}` is empty, and `{prompt_untested_files}` records that the interpretation test wrote no result. An empty `files` array is a valid result with no prompt file to test: use its `pass`. When `has_prompts` is false, `{prompt_pass}` is true.
5. Once the reports of steps 3-4 are in, exit the loop if `success` and `prompt_pass` are both true.
6. The fixable failures are the build / test failure when `success == false` and `environmental` is false, and the prompt-test failure when `{prompt_failed_files}` is non-empty. When `success == false` and `environmental` is true, present `error_summary` to the console as an environmental failure; it gets no QA-fix cell. Present `{prompt_untested_files}` with their reasons to the console the same way; they get no QA-fix cell. If no fixable failure exists, proceed to Step 5.
7. If attempts remain: when the build / test failure is fixable (step 6) and its `error_files` is neither null nor empty, first take out of it each entry whose file a writer's scope holds, the scope naming the file or a directory above it, as a documentation error of that writer, one awaiting a respawn included: the build / test failure's files below are the rest, and when no entry remains, that failure gets no QA-fix cell. Otherwise the build / test failure's files are its `error_files`, and there is no documentation error. Run one QA-fix cell per fixable failure, in parallel. When the build / test failure's files and `{prompt_failed_files}` share a file, run the two failures as one QA-fix cell instead: its scope is the union of their files, its feedback the two feedbacks of step b joined, its cell id `code-qa-{n}`, and its reviewer matched to the build / test failure.
   a. Cover the failing scope — the build / test failure's files, or `{prompt_failed_files}` — with a `general-purpose` coder and a paired reviewer whose domain matches the failure (`{suggested_specialist}` is the hint for a build / test failure; AI-facing prompts are the domain of a prompt-test failure). Reuse roster members that fit, never giving both cells the same coder and never making the `prompt-sensei` teammate a cell's reviewer, since it runs the prompt review and the interpretation test of the cell's files; otherwise spawn under a `coder-{slug}` / `reviewer-{slug}` name that is neither in the roster nor that of a teammate awaiting a respawn. A newly spawned reviewer uses as its subagent_type, for a build / test failure, the type § Agent types and spawn requirements gives `{suggested_specialist}` when that type is an available agent, `cdev:prompt-sensei` for a prompt-test failure, otherwise `general-purpose`.
   b. To the coder's name, `SendMessage` naming `templates/code.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `assigned_scope = {the failing files}`, `tdd = {has_test_suite}`, `feedback = {the failure's feedback}`, `reviewer = {paired reviewer's name}`, `comment_reviewer = comment-sensei`, `prompt_reviewer = {as in Step 3}`; and to the reviewer's name, `SendMessage` naming `templates/code-review.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `producer = {the coder's name}`, `cell_task = {the failure's cell id}`, `review_rounds = {--review-rounds}`, `strict_docs = {as in Step 3}`. Per failure:
      - Build / test: `feedback = QA failure — Read {tmp_dir}/qa-result.jsonl (failure section) and {tmp_dir}/build.log; fix the build/test error.`, cell id `code-qa-{n}`.
      - Prompt test: `feedback = Prompt interpretation test failure — Read {tmp_dir}/prompt-test.jsonl (the files whose pass is false and untested is null); make each unclear item answerable from the prompt.`, cell id `prompt-qa-{n}`.
   c. Once every QA-fix cell of this attempt has closed, or at once when step 7 gives this attempt no QA-fix cell, a cell whose start messages you hold counting as one, start the QA documentation cells when a writer has a documentation error, or when `has_docs` is true and a QA-fix cell ran in this attempt. Recapture `{tmp_dir}/changes.txt` as in step 2. Their writers are every writer, one awaiting a respawn included, when `has_docs` is true and a QA-fix cell ran, otherwise the writers with a documentation error. For each, start the cell `doc-qa-{n}-{slug}` with the two messages of Step 3 step 4, `cell_task` being that cell id and `feedback` the following, joined when both apply:
      - Documentation error: `QA failure — Read {tmp_dir}/qa-result.jsonl (failure section) and {tmp_dir}/build.log; fix the errors they report in the documentation files of your scope.`
      - `has_docs` is true and a QA-fix cell ran: `Code changed in the QA-fix cells of attempt {n} — Read {tmp_dir}/changes.txt; bring the documentation of your scope in line with the code.`

      They are not QA-fix cells: step 4's `fixed_files` leaves their files out.
   d. Once every QA documentation cell of this attempt has closed, or at once when step c gives this attempt no QA documentation cell, a cell whose start messages you hold counting as one, return to step 1 of this loop (re-QA). Their gate is their closure reports alone; update `{doc_departures}` from each writer's report as it arrives, a late one included.
8. If a fixable failure remains after the max attempts, present `error_summary` and `{prompt_failed_files}` for the failures that remain to the console and proceed to Step 5.

## Step 5 — Clean up and report

1. Commit the implementation if `--commit` is on and the loop of Step 4 exited with both QA and the interpretation test passing, or if `--commit-always` is on and the run entered Step 4, whatever QA and the interpretation test found, a run that came to Step 5 on a refused spawn in Step 4 included. Under `--handoff`, first confirm that the current branch and the `HEAD` commit are still `{start_branch}` and `{start_head}`; if not, do not commit, and retain that for the report. To commit, commit the working tree's changes in commits split by logical change, leaving out `.claude/tmp` and `.claude/worktrees`, which `commit-plan.py` always leaves out, and `{commit_excludes}`. Fix `{commit_excludes}` as the absolute paths of `{design_dir}` and, when given, the `--handoff` and `--result` files, and `{exclude_options}` as one `--exclude {path}` option for each of them, the path quoted. Hold the SHA and subject of each commit made, and their number, for steps 5-6.
   a. First run `git reset -q`, since `commit-plan.py --worktree` refuses an index with staged changes. Then run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py paths --worktree {exclude_options}`. When its `paths` is empty, do not commit.
   b. To `dev-helper`, `SendMessage` naming `templates/commit-plan.md` with `task = {task_summary}`, `design_paths = {design_paths}`, `exclude = {commit_excludes}`, `output_path = {tmp_dir}/commit-plan.jsonl`, `rejection = (none)`.
   c. On its completion report, run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py check --worktree {exclude_options} --plan {tmp_dir}/commit-plan.jsonl` yourself. When it fails with `errors` in its output, send the task back to `dev-helper` once, with `rejection` stating those `errors` in the message's prose, one sentence each, and run `check` again on its report.
   d. When `check` passes, run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py commit --worktree {exclude_options} --plan {tmp_dir}/commit-plan.jsonl` with the Bash tool's `run_in_background`, and go on only once it exits, judging by its exit code and output: it runs the project's commit hooks for each commit, which can outlast the Bash tool's longest timeout. When it succeeds with `tree_match` false, record that in `commit_warning` and make no further commit.
   e. Fall back to one commit, recording the reason in `commit_warning`, when `dev-helper` is not in the roster or the `SendMessage` to it fails, when `paths` exits non-zero, when `check` fails with no `errors` or fails again after the send-back, or when `commit` exits non-zero, keeping the commits it made before failing. Stage every change still uncommitted among those to commit, and commit once with a message per `${CLAUDE_PLUGIN_ROOT}/rules/commit-plan.md` § Messages, reading its B as `HEAD` and its `plugin_root`, `main_root`, and `target_dir` as `${CLAUDE_PLUGIN_ROOT}`, `{main_root}`, and `{target_dir}`; with nothing to stage, do not commit. When the fallback commit fails, add that to `commit_warning` and do nothing more.
2. Stop the teammates: call `TaskStop` with each roster name as `task_id`, and go on to the next step without waiting for a reply or a notification. An idle teammate has no running task, so a failure saying it is not running means it is already stopped. Do not send `shutdown_request`: it gives the leader no completion signal to wait on.
3. Remove the working directory: `${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh {tmp_dir}`.
4. Under `--worktree`, run the teardown in § Worktree.
5. Under `--result`, write the result file (§ Result file).
6. Report to the console: the design document paths (`{design_paths}`), the team roster with pairings, whether the team re-formation fell back to the Step 1 roster, the cells resolved per step, the documentation cells included, any escalations and the `FIXME:`s left for unresolved items, files changed, the number of commits Step 5 step 1 made with each subject, `commit_warning` when it is not null, any restore entry the coders or the writers reported as refused, with its turning point, path, and reason, the departures in `{doc_departures}`, that no documentation cell ran for the documentation files the design lists when Step 3 found no writer for them, the prompt-review counts the coders reported, the QA result when Step 4 ran (`summary_line`, plus `workflow_warning` if any, and `prompt_summary_line` when `has_prompts` is true), any unfixed QA failure, stated as environmental when `environmental` is true, any prompt file still failing the interpretation test, any prompt file left untested with its reason, any teammate whose `TaskStop` failed for a reason other than not running, and, when the run came to Step 5 on a refused spawn, the step it stopped in and each teammate whose spawn was still refused, or, when it came there on a failed working-directory check (§ Worktree), the step it stopped in and the reason. Add, when `--commit-always` committed with QA or the interpretation test not passing, that fact; any commit skipped because the branch or `HEAD` moved; and, under `--result`, the result file's path or that writing it failed. Under `--worktree`, add the branch and any worktree the teardown kept.
