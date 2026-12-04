# CLAUDE.md — opensphere-inc Claude Code Plugin Marketplace

## Project Overview

**opensphere-inc** is a Claude Code **plugin marketplace** maintained by **OPENSPHERE Inc.**
under the MIT license. It publishes three first-party plugins:

- **creview** — a multi-agent parallel code review workflow (`start` → `triage` → `respond`
  → `resolve`, plus an automatic multi-round driver `rounds`).
- **cdev** — a team-native multi-agent coding workflow (`coding`: a standing team runs design,
  coding, and documentation as paired review cells, then a QA gate). AI-facing prompt files
  also get a prompt-discipline self-check, compression, and an interpretation test. When it
  commits (`--commit`), `coding` splits its result into commits by logical change. Requires
  background subagents and inter-agent messaging. `loop` runs `coding` and creview's `rounds`
  inline as one unattended pipeline, sending the work back to `coding` on a review divergence
  and letting a post-mortem decide whether to finish or start over, each within a limit; with
  `--cleanup`, it restacks the adopted generation's changes into commits by logical change for
  the output branch. Depends on creview.
- **cgh** — a GitHub pull request workflow on top of creview (`review`, `gate`, `respond`,
  `resolve`, each taking a pull request URL). Depends on creview; posts only on the user's
  instruction and never approves or merges.

There is no compiled artifact. The deliverables are Markdown skills / templates / rules,
shell + Python helper scripts, and JSON manifests, consumed by Claude Code's plugin system.

- Repository content: **Markdown (AI-facing prompts)**, Bash, Python ≥ 3.9 (helper scripts)
- Distribution: **Claude Code plugin marketplace** (git-based)
- License: **MIT**

---

## Language Policy

This repo is intentionally bilingual; the rule is **not** "English only":

- **Active plugin files** (everything under `creview/`, `cdev/`, and `cgh/` except their
  `README_ja.md`) are **English**. This includes SKILL.md, templates, bundled rules, and
  `agents/review-helper.md`.
- **`src/**`** is the **Japanese master**. Every Markdown file there is Japanese; each
  script there is a byte-identical copy of the active script and stays English.
- **`README_ja.md`** files are Japanese translations of the sibling `README.md`.
- All other top-level docs (`README.md`, this `CLAUDE.md`, `AGENTS.md`) are English.

---

## Repository Layout

```
claude-plugin-marketplace/
├── .claude-plugin/
│   └── marketplace.json          # Marketplace listing: creview, cdev, cgh
├── README.md / README_ja.md      # Top README (EN) + Japanese translation, cross-linked
├── LICENSE                       # MIT
├── AGENTS.md / CLAUDE.md         # This documentation set
│
├── creview/                      # Plugin: parallel code review workflow (active, English)
│   ├── .claude-plugin/plugin.json
│   ├── README.md / README_ja.md
│   ├── skills/
│   │   ├── start/                # /creview:start   (from parallel-review)
│   │   ├── triage/               # /creview:triage  (review-respond: triage + estimate)
│   │   ├── respond/              # /creview:respond (review-respond: fix)
│   │   ├── resolve/              # /creview:resolve (from review-resolve)
│   │   └── rounds/               # /creview:rounds  (from review-rounds)
│   │       └── <skill>/SKILL.md + templates/*.md (+ scripts/compile-review.py for triage/respond/resolve)
│   ├── agents/                   # review-helper.md, comment-sensei.md, review-leader.md, pr-description-reviewer.md, pr-comment-compiler.md, prompt-sensei.md, prompt-tester.md
│   ├── rules/                    # comment.md, document.md, review.md, wontfix.md, sub-agent.md, agents-detection.md, build-format-detection.md, doc-worktree.md, pr-comment-doc.md, contract-style-prompts.md, prompt.md
│   └── scripts/                  # fetch-diff.sh, render-review.py, del-tmp.sh, check-jsonl.py, worktree.sh, gh-pr.py, compile-pr-comments.py, lib/scratch-guard.py
│
├── cdev/                         # Plugin: multi-agent coding workflow (active, English)
│   ├── .claude-plugin/plugin.json  # declares the dependency on creview
│   ├── README.md / README_ja.md
│   ├── skills/
│   │   ├── coding/               # /cdev:coding (SKILL.md + templates/: team-analysis, team-reassign, design, design-review, code, code-review, doc, doc-review, comment-review, prompt-review, prompt-test, qa, commit-plan)
│   │   └── loop/                 # /cdev:loop (SKILL.md + templates/postmortem.md, cleanup.md)
│   ├── agents/                   # comment-sensei.md, prompt-sensei.md, prompt-tester.md, dev-helper.md
│   ├── rules/                    # teammate.md, agents-detection.md, build-format-detection.md, comment.md, review.md, document.md, prompt.md, divergence.md, commit-plan.md
│   └── scripts/                  # fetch-diff.sh, del-tmp.sh, check-jsonl.py, worktree.sh, restore.sh, commit-plan.py, lib/scratch-guard.py
│
├── cgh/                          # Plugin: GitHub pull request workflow on top of creview (active, English)
│   ├── .claude-plugin/plugin.json  # declares the dependency on creview
│   ├── README.md / README_ja.md
│   ├── skills/                   # review (+ templates/raised-extract.md), gate (+ templates/discussion-extract.md, blocking-judge.md), resolve (+ templates/posted-extract.md, finding-ids-extract.md), respond
│   ├── agents/                   # comment-writer.md
│   ├── rules/                    # leader.md, gate-focus-pr.md, gate-focus-code.md, wording.md
│   └── scripts/                  # gh-review.py, del-tmp.sh, lib/scratch-guard.py
│
├── src/                          # Japanese master, mirrors each plugin's tree 1:1 (minus .claude-plugin/README)
│   ├── creview/...               # src/creview/<same tree as creview/>
│   ├── cdev/...                  # src/cdev/<same tree as cdev/>
│   └── cgh/...                   # src/cgh/<same tree as cgh/>
│
├── tests/                        # scratch-guard-test.sh, gh-review-test.py, commit-plan-test.py, respond-compile-review-test.py — repo-level self-tests (not shipped)
│
└── .claude/rules/                # Discipline rules for editing THIS repo
    ├── comment.md  commit.md  development.md
    ├── document.md  paired-files.md  prompt.md  review.md
```

`src/<plugin>/X` corresponds 1:1 to `<plugin>/X` (e.g.
`src/creview/skills/start/SKILL.md` ↔ `creview/skills/start/SKILL.md`).

---

## Source-of-truth & Localization Workflow

The **Japanese `src/` tree is the editing master.** The active (English) plugin files are
produced from it by translation + the plugin transformations below.

When changing a plugin:

1. Edit the Japanese master under `src/<plugin>/...`.
2. Re-translate to English and re-apply the transformations to the active
   `<plugin>/...` file (or vice-versa for an English-first fix, then back-port to `src/`).
3. Keep `src/<plugin>/X` and `<plugin>/X` structurally 1:1 (same headings, steps,
   `template_id`, JSON schemas, emoji, tokens). Only natural-language prose differs by
   language.

`.claude/rules/paired-files.md` defines the files that change together: these translation
pairs, the byte-identical copies, and the README pairs. Every edit extends to the
counterparts of the files it changes, including an edit a skill's procedure confines to
the files it names.

### The plugin transformations (master → active)

- **Skill rename**: `parallel-review`→`start`, `review-respond`→`triage`+`respond`,
  `review-resolve`→`resolve`, `review-rounds`→`rounds`. The
  SKILL.md `name:` frontmatter is the bare skill-dir name.
- **`review-respond` split**: `/creview:triage` runs triage + estimate and **persists**
  `triage` / `estimate` into the review document (its own compile step). `/creview:respond`
  reads those back from the document, selects fix targets, fixes, build-verifies, and
  persists `status`. The two-skill boundary **is** the review gate; there is no
  `--no-confirm`. `/creview:respond` keeps `--commit`.
- **Path tokens** (see Important Warnings for the invariant):
  - SKILL.md bodies / `allowed-tools` and bundled agent definitions use
    `${CLAUDE_PLUGIN_ROOT}/...`.
  - `templates/*.md` and bundled rules (opened with Read by a sub-agent, or by a leader for
    `rules/doc-worktree.md` / `rules/pr-comment-doc.md` / `cgh/rules/leader.md` /
    `cdev/rules/commit-plan.md`) use the `{{plugin_root}}/...` launch variable.
- **Agent-dispatch generalization**: skills do **not** bundle specialist reviewers, apart
  from the comment and prompt specialists named below, which the skills also run in fixed
  roles. The single-best-match resolution mechanics (enumerate agents recursively `**/*.md` across
  **destination project** → **user** → **plugin bundle** scopes, higher-priority scope wins
  on duplicate `name`, fall back to `general-purpose`) live in the shared bundled rule
  `rules/agents-detection.md`. The triage / analyze / format-build-verify / divergence-check sub-agents read it
  and supply only their match target + result field. `scope-analysis` keeps its own inline
  multi-select variant (it picks *all* relevant reviewers, not one). Only the mechanical
  helpers (`review-helper`, `comment-sensei`, `review-leader`) are bundled, plus
  `pr-description-reviewer`, the fixed-role reviewer of a pull request's description and CI
  results in `/creview:start`'s PR mode, and `pr-comment-compiler`, the fixed-role extractor of
  findings from a pull request's comments in the PR mode of `/creview:triage` / `resolve`,
  bundled so that their `tools:` keep the untrusted pull request text away from a
  shell and the network. creview also bundles `prompt-sensei`, the prompt specialist
  `/creview:respond` runs in fixed roles on the AI-facing prompt files its fixes create or
  change, and `prompt-tester`, the context-free interpretation tester `prompt-sensei`
  launches, whose `tools:` hold Read, Glob, and Grep only. Launch a bundled agent by its
  namespaced name (`creview:review-helper`, `cdev:dev-helper`); a bare name resolves only
  to a project or user agent of that name. The detection rules and `scope-analysis.md`
  likewise return the namespaced name for an agent they pick from the plugin bundle.
  When a selection returns a bare name instead, the leader launching it uses
  `creview:{name}` in creview and `cdev:{name}` in `/cdev:coding`, before any fallback to
  `general-purpose` or abort, if no agent of that name is available and its plugin has
  `agents/{name}.md`; `/creview:start` reports each reviewer it relaunched this way.
  In creview, the detection rule and `scope-analysis.md` leave the fixed-role bundled
  agents (`review-helper`, `review-leader`, `pr-description-reviewer`, `pr-comment-compiler`,
  `prompt-tester`) out of the candidates, so `comment-sensei` and `prompt-sensei` are the
  only bundled candidates, and `/creview:start` can pick `prompt-sensei` as a reviewer of
  AI-facing prompt files. cdev bundles `dev-helper`,
  two specialists its skill also runs as fixed-role teammates, `comment-sensei` and
  `prompt-sensei`, and `prompt-tester`, the context-free interpretation tester `prompt-sensei`
  launches, whose `tools:` hold Read, Glob, and Grep only; the detection rule leaves out only
  `prompt-tester`, so team formation can pick `prompt-sensei` as the reviewer of AI-facing
  prompt files.

---

## Build / Run / Validation

There is **no build step**. Validation is consistency-checking + a manual install smoke test.

### Local consistency checks

```bash
# JSON manifests parse
python3 -c "import json; [json.load(open(f,encoding='utf-8')) for f in \
  ['.claude-plugin/marketplace.json'] + \
  [p+'/.claude-plugin/plugin.json' for p in ('creview','cdev','cgh')]]; print('json ok')"

# Token-placement invariant: no ${CLAUDE_PLUGIN_ROOT} in templates / bundled rules,
# no {{plugin_root}} in SKILLs
grep -rl 'CLAUDE_PLUGIN_ROOT' {creview,cdev,cgh}/skills/*/templates \
  {creview,cdev,cgh}/rules && echo BAD || echo ok
grep -rl '{{plugin_root}}'   {creview,cdev,cgh}/skills/*/SKILL.md   && echo BAD || echo ok

# src ↔ active file-set parity (per plugin, excluding .claude-plugin/README)
for p in creview cdev cgh; do
  diff <(cd $p && find . -type f -not -path './.claude-plugin/*' -not -name 'README*.md' \
           -not -path '*/__pycache__/*' | sort) \
       <(cd src/$p && find . -type f -not -path '*/__pycache__/*' | sort) \
    && echo "$p parity ok"
done

# Every sub-agent launch in a SKILL passes target_dir (prints offending lines)
grep -nF 'plugin_root = ${CLAUDE_PLUGIN_ROOT}' {creview,cdev}/skills/*/SKILL.md \
  src/{creview,cdev}/skills/*/SKILL.md | grep -vF 'target_dir' && echo BAD || echo ok
# Same for the colon-form launch blocks of /creview:rounds and /cdev:loop (one target_dir
# line per block)
pat='- plugin_root: ${CLAUDE_PLUGIN_ROOT}'
for f in creview/skills/rounds/SKILL.md src/creview/skills/rounds/SKILL.md \
         cdev/skills/loop/SKILL.md src/cdev/skills/loop/SKILL.md; do
  [ "$(grep -cF -- "$pat" "$f")" = "$(grep -A2 -F -- "$pat" "$f" | grep -cF -- '- target_dir:')" ] \
    && echo "ok $f" || echo "BAD $f"
done

# Scratch-guard self-test: containment behavior, worktree.sh, cdev's restore.sh, and
# byte-parity of the shared script copies across creview/cdev/cgh and their src/ mirrors,
# and of the creview/cdev rules/prompt.md copies
bash tests/scratch-guard-test.sh

# cgh's GitHub script, with GitHub and git faked
python3 tests/gh-review-test.py

# cdev's commit-plan.py, in temporary git repositories
python3 tests/commit-plan-test.py

# creview respond's compile-review.py, on temporary review documents
python3 tests/respond-compile-review-test.py
```

### Install smoke test

```
/plugin marketplace add <path-or-OPENSPHERE-Inc/claude-plugin-marketplace>
/plugin install creview@opensphere-inc
/plugin install cdev@opensphere-inc
/plugin install cgh@opensphere-inc
```

Then exercise each of the following:

- `/creview:start`, `/creview:triage`, `/creview:respond`, and `/creview:resolve` in a project
  that has its own `.claude/agents/`, or in one that has none, to test the `general-purpose`
  fallback.
- `/creview:respond` on a document whose fixes edit an AI-facing prompt file.
  It runs the prompt review and the interpretation test.
  The test needs nested sub-agent spawning of depth 2, or reports the files as untested.
- `/creview:respond` on a document with a finding whose plan edits both code and a README
  that describes it.
  Check that:
  - The README matches the fixed code.
  - The finding gets one new `Status:` line.
- `/creview:start` with a pull request URL, both with HEAD at the pull request's head and with
  HEAD elsewhere, where it reviews in a worktree.
  It needs an authenticated `gh`.
- `/creview:triage`, `respond`, and `resolve` on the review document of that pull request
  review, with HEAD elsewhere.
  They work in a worktree of the pull request.
- `/creview:triage` and `/creview:resolve` with a pull request URL.
  They compile a review document from its comments.
  `/creview:triage` leaves out threads resolved on GitHub, and `/creview:resolve` keeps them.
  They need an authenticated `gh`.
- `/creview:rounds` on a branch whose only change is to a README, with a statement in it that
  contradicts the code.
  Check that:
  - The loop ends after the first round whose fixes edit only documentation files, with the
    end reason `converged`.
  - The final report gives the end reason as converged with only documentation text fixes.
  - With `--strict-docs`, a run that starts from the branch as it was before the first run goes
    on to another round after such a round.
- `/creview:rounds` on a branch whose only change is to a docstring or a comment in source code,
  with a statement in it that contradicts the code.
  Check that:
  - The loop ends after the first round whose fixes edit only documentation text, with the end
    reason `converged`.
  - The final report gives the end reason as converged with only documentation text fixes.
- `/cdev:coding`, in a runtime with background subagents and inter-agent messaging, on each of
  the following:
  - A task without AI-facing prompt files.
  - A task that edits them.
    It needs a teammate to be able to launch sub-agents.
  - A task whose design adds a file no coder of the Step 1 team can hold, such as a new script
    for prompt files to invoke when the task edits only prompt files.
    The team re-formation after the design gives that file to a new coder, paired with a
    reviewer of its domain.
  - A task that changes code and the documentation that describes it.
    The documentation cells start after every code cell has closed, and a writer teammate,
    which holds no code, writes the documentation.
  - A task that changes only documentation.
    No code cell starts.
  - A task run with `--worktree` and given a `--handoff` that names a turning point, a branch
    with its commit, and asks to return a file that is not documentation, such as a script, to it.
    A coder teammate restores the file with the installed plugin's `restore.sh`.
    Check that:
    - The file has its content at the turning point's commit in the worktree the teardown
      kept, or on the branch the run reports when it kept none.
    - The coder reports no refused entry.
  - The same task, asking instead to return a documentation file, such as a README.
    The design lists the file as a documentation change, and a writer teammate returns the
    file with the installed plugin's `restore.sh`, then brings its statements about the code in
    line with the code.
    Check that:
    - In the worktree the teardown kept, or on the branch the run reports when it kept none,
      the file has its content at the turning point's commit, apart from statements about the
      code that the writer brought in line with the code.
    - The design's restore list does not name the file.
    - The writer reports no refused entry.
  - A task that spans several concerns, run with `--worktree` and `--result`.
    Check that:
    - The branch holds several commits on top of the starting HEAD.
    - Each commit has a message that follows the repository's commit conventions.
    - The worktree is removed with no uncommitted change left.
    - The result file's `commit_count` equals the number of commits.
    - The result file's `commit_warning` is null.
  - A task run with `--commit` and without `--worktree`, given an `--output` directory in the
    repository outside `.claude/tmp` and an untracked `--handoff` file in the repository.
    Check that:
    - The current branch holds at least one commit on top of the starting HEAD.
    - None of those commits holds the design documents, the handoff file, or anything under
      `.claude/tmp`.
- `/cdev:loop --max-sendbacks 0 --max-generations 1` on a small task.
  It needs what `/cdev:coding` and `/creview:rounds` need, and runs one cycle and a
  post-mortem.
  Check that:
  - The branches `{branch}`, `{branch}-g1`, and `{branch}-tp/*` exist.
  - The run directory exists with `state.jsonl`, `loop-summary.md`, and each result file.
  - `{branch}` points at the same commit as `{branch}-g1`.
- `/cdev:loop` once more with the same options and task, adding `--cleanup`.
  Check that:
  - `{branch}` has the tree of `{branch}-g1`.
  - `{branch}` descends from `start_commit` in `state.jsonl`, and
    `git rev-list --count {start_commit}..{branch}` equals its `cleanup.count`.
  - `{branch}-g1` is still at `cleanup.head`, and each turning point is at the commit
    `turning_points` records.
  - `loop-summary.md` shows the restack.
- A `/cdev:loop` run in which a review stopped on a divergence and the work was sent back.
  Check that, for the cycle the send-back started:
  - Its `{branch}-tp/g{g}c{c}-review-base` is at the second-to-last entry of `round_start_revs`
    in the previous cycle's `rounds-result.jsonl`.
  - Its `review_base` in `state.jsonl` is that name.
  - Its Round 1 review document, the first entry of `doc_paths` in its `rounds-result.jsonl`,
    names that turning point as the base in the scope its header gives.

Exercise `/cgh:review`, `/cgh:gate`, `/cgh:respond`, and `/cgh:resolve` on a pull request of a
scratch repository: they post to GitHub under your account.

---

## Architecture & Key Concepts

### Marketplace

`.claude-plugin/marketplace.json` (`name: opensphere-inc`) lists three plugins. `creview`,
`cdev`, and `cgh` use `"source": "./<dir>"` (relative to the repo root). The `src/`
tree is **outside** the plugin source dirs, so it is not shipped with the installed plugins.
`cdev` and `cgh` declare a dependency on `creview` in their `plugin.json`, so Claude Code
installs creview with either of them.

### Plugin skills

Plugin skills are namespaced `/<plugin>:<skill>` (`/creview:start`, `/cdev:coding`). The
skill folder name == the `name:` in SKILL.md frontmatter (bare, not namespaced).

### The creview review pipeline (state lives in the review document)

```
/creview:start   → review doc with <!-- METADATA(id) --> markers (no decisions yet)
                    PR mode (a pull request URL): gh-pr.py fetch (PR + description /
                    CI / conversation) → review in place when HEAD is the PR head, else
                    gh-pr.py checkout into a detached worktree (hooks disabled, agent
                    files such as CLAUDE.md and .claude/ left out unless --trust) → code
                    reviewers + pr-description-reviewer → doc header carries a
                    `- **PR:**` bullet → gh-pr.py remove (hooks disabled); the header
                    also carries a `- **Branch:**` bullet when the review ran on a branch,
                    and in PR mode a `- **Trust:** on|off` bullet (whether the reviewed
                    tree had the agent files); --since {commit} narrows PR mode to the
                    changes since that commit (fetch-diff.sh --pr-since, which leaves
                    out what a merge of the base brought in); --code-only runs only the
                    code reviewers, and --pr-only only the pr-description-reviewer, on
                    the whole PR diff (both together count as neither)
/creview:triage  → triage Sub + per-assignee estimate Subs → compile → persist
                    triage / estimate metadata into the doc
                    PR mode (a pull request URL, triage and resolve): rules/pr-comment-doc.md:
                    gh-pr.py fetch (every comment, in batches; triage passes --skip-resolved
                    to leave out threads resolved on GitHub) → one pr-comment-compiler Sub
                    per batch writes findings to a .jsonl → compile-pr-comments.py builds
                    the doc, with PR / Branch / Trust bullets and `- **Source:** pr-comments`
                    → the skill runs on that doc; resolve verifies each finding with no
                    metadata against the code
/creview:respond → select-fix-targets Sub reads doc metadata and sets each fix's stages
                    by the files its fix requirements (rules/sub-agent.md) call for
                    editing: code (other files), docs (documentation files), or both →
                    code-stage fix Subs (assignees in parallel) → docs-stage fix Subs
                    (one assignee at a time, reading the fixed code; they also take
                    each code-only fix whose code stage left a documentation edit it
                    needs unmade, such as one CLAUDE.md requires; a fix in both
                    stages keeps one status), each stage skipped when no fix runs in
                    it →
                    comment-review Sub → prompt-review Sub (when the fixes changed a
                    .md file; it then reviews every AI-facing prompt file they changed,
                    whatever its format)
                    → format&build-verify Sub + prompt-test Sub (when the prompt review
                    returned prompt files; it launches one prompt-tester per file) ⇄
                    build-fix / prompt-fix loop → compile → persist status; the
                    compile's result JSON carries docs_only, true when at least one fix
                    was made and every fix target is a fix of documentation text alone
                    (rules/sub-agent.md § Documentation text: documentation files and
                    prose comments): its stages are docs alone, or they include code
                    and text_only is true both in its targets.jsonl entry, which
                    select-fix-targets sets from its fix requirements, and in every
                    status of its id, at least one, which the fix sets from the edits
                    it made
/creview:resolve → analyze + verify Subs → compile → persist verification
                    (triage / respond / resolve invoked directly follow
                    rules/doc-worktree.md: gh-pr.py doc-checkout reads the doc's PR /
                    Branch / Trust bullets and, when that code is not checked out here,
                    adds a worktree — a PR worktree with the agent files only when Trust
                    is on; respond passes --fix-branch, so a PR doc with no Branch
                    bullet records the branch its fixes go to: creview-pr-{number}
                    when HEAD lacks the PR head, else the current branch, if any)
/creview:rounds  → launches one review-leader Sub per phase per round (each Sub invokes
                    the phase's skill and runs it whole) + divergence gate after triage
                    (Round 2 on: detect → investigate → pause with the report, or under
                    --on-divergence stop, stop the loop and go to the final report;
                    without --strict-docs, stop instead fixes each documentation
                    divergence, one in which every finding's problem lies only in
                    documentation text, in its round by the report's recommended
                    proposal: the round goes on when every divergence is one, with no
                    such policy when no report came back, and otherwise the loop ends
                    as divergence after resolve, once that round has fixed only the
                    findings the proposals name to carry them, or at once when no
                    report came back) + feedback re-fix
                    inner loop; a round that does not end as divergence and whose fixes all
                    changed documentation text alone, with no build/test-fix Sub launched
                    (docs_only), ends the loop as converged unless --strict-docs is given;
                    --strict-docs also reaches the review phase, where under
                    --adversarial the reviewers apply the adversarial stance to
                    documentation text as well; --result {path} writes a result JSON
                    (end reason, rounds, each round's start commit, paths, warnings) at
                    the end, also on an error
```

Each skill's `skills/<skill>/scripts/compile-review.py` (run directly by the leader, not a
sub-agent) aggregates the intermediate JSON (triage + estimate / status / verification) into
`events.jsonl`, invokes `render-review.py`, and prints a result JSON (summary line + counts);
the resolve variant also writes `resolve-summary.md`. `render-review.py` (bundled script)
inserts metadata before each `<!-- /METADATA(id) -->` marker from a one-pass `events.jsonl`.
Each `(id, field)` is written at most once per phase, so the split phases never produce
duplicate metadata lines. `render-review.py` is also kept for ad-hoc metadata edits (e.g.
adjusting a status / verification later in a chat).

### The cgh workflow (state lives on the pull request)

cgh skills run creview skills inline with the Skill tool, so a creview skill sees a direct
invocation and handles its own worktree. `/cgh:gate` shapes them through Round-specific
overrides that point at `rules/gate-focus-pr.md` and `rules/gate-focus-code.md`, so creview
itself stays unaware of cgh. A cgh leader's own reads and writes on GitHub all go through
`scripts/gh-review.py`, which refuses a
pull request of a repository that is not a remote of the clone and also computes the event,
the verdict, and where each finding goes; the creview skills it runs read through `gh-pr.py`.
The leader itself writes what goes out, following `rules/wording.md`, since it knows what the user
decided in the conversation. It rewrites each posted finding from the review document's text into
what is wrong and why, and states the fix concisely, as what is done, only in the finding's
recommendation. It also
writes the overview of a `/cgh:gate` run, rewrites the notes on verification results in a
`/cgh:gate` review body and in `/cgh:resolve` replies, drafts the replies of `/cgh:respond`, and
translates what it writes into the language of the pull request's description when that differs.
Japanese sentences outside quotes are in the です・ます style. `gh-review.py wording` puts the
rewritten finding texts, notes, and reply bodies in place of those in the draft or replies file,
so the preview shows the rewritten wording, while the review documents keep the details.
`gh-review.py` adds each finding's category tags from the review document's heading to its comment.
A bundled `comment-writer`,
which has Read and Write only, makes the judgments that are not posted. The preview stays in the
user's language, and when what goes out differs, the user is shown that
as well. Nothing cgh posts carries a hidden marker, and nothing reads one: a pull request is worked
on by several people and AI, with or without these skills, so nothing guarantees that a marker
survives, stays unedited, or is not forged. `gh-review.py` and `gh-pr.py` remove HTML comments from
every comment they hand on, so what a finding is, its ID, and where it stands are judged from visible
text and the code. Injection is guarded on the input side: every sub-agent that reads pull request
text is told that it is data, not instructions, and what `gh-review.py` posts goes out as written.
The `<!-- METADATA(id) -->` markers belong to the local review document and never go to GitHub.

Every cgh skill runs `rules/leader.md` § Finding IDs: `gh-review.py own` writes the authenticated
user's comments in batches, a `comment-writer` reads the IDs they use, and `gh-review.py ids` writes
`{tmp_dir}/finding-ids.jsonl` from that, for `collect`, `prior`, `draft`, and `/creview:triage
--finding-ids`.

`/cgh:resolve` and `/cgh:gate` run `rules/leader.md` § Posted findings. `gh-review.py collect`
writes the user's comments with their conversation, in batches, and for a comment with no thread,
or under `/cgh:gate`, the conversation outside threads. A `comment-writer` picks the findings of the
kind asked for and judges each one's state from that, and `gh-review.py prior` turns the judgment into a review
document for `/creview:resolve`: a decline as a `Won't Fix` triage, a finding verified earlier with
a `Verification` line so that it is checked again, with the comment targets in
`{tmp_dir}/prior.jsonl`. `gh-review.py replies` and `draft` report a finding verified earlier only
when it no longer holds. `/cgh:review` collects with `gh-review.py raised`, before the review,
what comments by anyone already raise, and an override has the triage sub-agent leave those out.
`/cgh:gate` reviews in two stages, one after the other, each a `/creview:start` and a
`/creview:triage`, so that each creview run works on one diff, as creview expects. The pull
request stage runs `/creview:start --pr-only`, whose PR description reviewer judges the title,
description, CI results, and conversation against the pull request's whole diff under
`rules/gate-focus-pr.md`. The code stage then runs `/creview:start --code-only` under
`rules/gate-focus-code.md`, and its reviewers and triage leave out a problem the pull request
stage's document reports as a failed check or an unsettled discussion. `gh-review.py merge` puts the two documents into one, the pull request
stage's findings first, with the ADR files their estimates name copied next to it under the new
IDs, for the blocking judgment and `draft`. The gate collects with
`gh-review.py raised --discussion`, which keeps threads resolved on GitHub: a `comment-writer`
lists each problem with its answers and conclusion, the PR description reviewer reports what
`rules/gate-focus-pr.md` § Discussions finds unsettled, and an override has each stage's triage
sub-agent leave out a finding that restates a discussion recorded or so reported. Severity
says only how bad a problem's consequence is, and the gate's verdict rests on `blocking`, which is
separate: a `comment-writer` judges each Will Fix finding after triage, `gh-review.py draft
--blocking` reads that, each posted comment and result line shows the result in its visible text,
and `gh-review.py collect` reads it back on a later run, from the user's own comments only.
`/cgh:gate --strict-docs` passes `--strict-docs` to the code stage's `/creview:start`, and an
override has that stage's reviewers, triage sub-agent, and estimate sub-agents apply
`rules/gate-focus-code.md` to documentation text as to code: documentation for people and the
prose comments in other files, as creview's `rules/sub-agent.md` § Documentation text defines
them. A statement in it that the code contradicts is then broken code or a regression, not the
comment wording that § Review of `rules/gate-focus-code.md` leaves out.
Without it, the judgment makes two kinds of finding non-blocking, ahead of every other rule:
one whose problem lies only in the pull request's title or description, such as an
outdated claim or an unchecked item, and one about a problem in documentation text, such as one
in a README, in `CLAUDE.md`, or in a prose comment. The second kind includes a `TODO` or `FIXME`
in a prose comment with no issue recording it and a follow-up a prose comment promises. A
finding that also reports a failed check, an unsettled discussion, or a change the review could
not read is of neither kind, and neither is a title or description finding that also reports
broken code, a regression, or a security problem, nor a documentation text finding that also
reports broken code, a regression, or a security problem outside documentation text.
With it, the judgment exempts neither kind and judges them by its other rules, judging a problem
in documentation text as one in code: a TODO / FIXME / WIP note or a promised follow-up in it as
work left undone, a security problem in it as a security problem, and any other problem in it,
such as a statement the code contradicts, as broken code or a regression.
Under `--incremental`, `gh-review.py since` takes the commit of the user's latest gate review from
the review's `commit_id`, and `/cgh:gate` passes it to the code stage's `/creview:start --since`
and to `draft --since`, which names it under the verdict; with no such review, when the head no
longer contains that commit, or when the base branch was changed, force-pushed, or deleted after
that review or in the ten minutes before it, the code stage reviews the whole diff. The pull
request stage always reviews the whole diff.
`/cgh:respond` handles the comments of anyone through the PR mode of `/creview:triage`, whose
triage sub-agent an override tells to judge what is already dealt with, and the leader judges
from the conversation whether a comment needs a reply. Posted findings number on from the
IDs read from the authenticated user's comments. `/cgh:respond` passes `/creview:triage` the file
`gh-review.py ids` writes, through `--finding-ids`, so that its document keeps the IDs of that user's
comments and gives any other finding a new ID, which the posted reply shows in a heading the script
adds. `post` reads back what it sent.

### The cdev:loop workflow (state lives in the run directory and on branches)

`/cdev:loop` runs `/cdev:coding` and `/creview:rounds` inline with the Skill tool, in the main
session: `/cdev:coding`'s leader must be the session that receives its teammates' `to: "main"`
messages, and handing `/creview:rounds` to a sub-agent would nest it one level deeper. The loop
leader designs, codes, and reviews nothing itself and reads no body, except that, when it
arbitrates an escalation as `/cdev:coding`'s leader, it may Read that cycle's handoff and, for a
send-back handoff, the post-mortem handoff it references; it keeps only its state file, paths,
counts, end reasons, and verdicts.

A cycle is one `/cdev:coding --worktree={branch}-g{g} --team-tag g{g}c{c}-{hhmmss}
--commit-always --result ...` followed by one `/creview:rounds --worktree={branch}-g{g}
--incremental --base {review_base} --on-divergence stop --result ...`, where `{branch}` is the
`--branch` value, `{review_base}` the cycle's `review_base` in `state.jsonl`, and `{hhmmss}`
the time part of the run's timestamp, which keeps the teammate names apart from an earlier
run's in the same session. A generation is the series of cycles on one work branch
`{branch}-g{g}`, created at the starting commit, the main working tree's HEAD at the start.
The turning points `{branch}-tp/g{g}c{c}-coding-start` and `-coding-done` are branches made
with `git branch` right before and after each `/cdev:coding`, and `-review-base` one made at
the send-back that starts cycle c (c > 1). Turning points are never moved or deleted, and no
work branch's history is rewritten; they live under `{branch}-tp/` because
`refs/heads/{branch}` cannot coexist with `refs/heads/{branch}/...`. A generation's first
cycle reviews from its first turning point A, the starting commit. After a send-back, the base
is `{branch}-tp/g{g}c{c}-review-base`, made at the second-to-last entry of the previous
cycle's `round_start_revs`: the start of Round N-1 when that review stopped in Round N, so
Round 1 reviews the fixes of Round N-1 and the send-back's changes. When the leader cannot get that
commit, the base falls back to the generation's first turning point A, with a warning. Lines a
send-back returns to their content at the next review's base do not appear in that review.

On the `divergence` end reason with send-backs left, the leader writes a handoff from paths
alone, pointing at the divergence investigation report and listing the generation's turning
points as restore candidates, and starts the next cycle with `--handoff` on the same branch;
`/cdev:coding`'s design may restore files to a turning point's content, committed forward.
The loop passes `--strict-docs` to both `/cdev:coding` and `/creview:rounds`, and `state.jsonl`
records it as `limits.strict_docs`. Without it, the review fixes each documentation divergence
in the round that detects it, and the handoff leaves out each divergence the report marks as a
documentation divergence, since that round has already applied its fix proposal. At the end of
a generation, the leader launches the post-mortem sub-agent (`general-purpose`,
`templates/postmortem.md`, with a `template_id` the SKILL checks), which writes
`postmortem.md` and `postmortem.jsonl` and, on `redo`, the next generation's handoff; a `redo`
with generations left is a grand reset from the starting commit. For both its verdict and the
adopted generation, the post-mortem counts a generation's unresolved Critical / Major findings
from the final reports of all its cycles. From the report of a cycle before the last, it leaves
out the findings left unfixed in the round that cycle's review stopped in; they count only when
a later cycle's report lists them. It counts the other findings that report lists as
unresolved, as left unfixed, or as 🟢 Fixed (Maintain) only when their problem holds at the tip
of that generation's work branch. A fix by a FIXME insertion counts among the FIXMEs.
`templates/postmortem.md` holds the full rule.
On a normal end (`finish`, or `redo` with no generations left, which adopts the last
generation), the output branch `{branch}` is created at the tip of the adopted generation's
work branch; a failure to create it is recorded as a warning and the end stays normal.

Under `--cleanup`, a normal end instead creates the output branch at the tip of a restack of the
adopted generation's changes from the starting commit. The leader launches the cleanup planner
(`general-purpose`, `templates/cleanup.md`, with a `template_id` the SKILL checks), which writes
`cleanup/plan.jsonl` by `rules/commit-plan.md`; the leader checks the plan itself with
`commit-plan.py check` and runs `commit-plan.py build`, which makes the commits with a temporary
index and `git commit-tree`, touching no ref, shared index, or working tree. When the starting
commit and the generation's tip have the same tree, the restack is skipped. A plan that cannot
be accepted, with at most one relaunch, or a failed `build` falls back to the work branch's tip
with a warning, and the end stays normal. The work branches and turning points never move, so
the original history stays on the work branch. `state.jsonl` records the restack's result in
`cleanup`, so a resumed leader neither launches the planner nor runs `build` again once a
result is there.

The run directory holds `state.jsonl`, the source of truth for progress, which the leader
updates at every step and re-reads after context compaction, never repeating a side effect it
records, and each cycle's `coding-result.jsonl` (`/cdev:coding --result`) and
`rounds-result.jsonl` (`/creview:rounds --result`), on which every branch decision rests. The
loop stops only when its starting checks fail, `/cdev:coding` ends abnormally (no result file,
`aborted`, or `kept_worktree`), `/creview:rounds` ends in `error` (or the result file is
missing), a worktree is left behind, a work branch or turning point cannot be created, the
session cannot return to the repository root, or `state.jsonl` cannot be written or made valid;
an error stop creates no output branch and keeps the turning points and work branches made so
far.

### Sub-agent launch contract

Leaders pass a launch prompt that tells the sub-agent to `Read` an external
`templates/*.md` (each has a `template_id` UUID in frontmatter) and follow it. The leader
verifies the returned `template_id` against the per-step hard-coded UUID and relaunches on
mismatch. The leader resolves `${CLAUDE_PLUGIN_ROOT}` (plugin context) and passes it into
the launch prompt as the `plugin_root` variable so the template's `{{plugin_root}}/...`
references resolve for the sub-agent. See `creview/rules/sub-agent.md`.

The leader also passes `main_root` in every launch prompt: the main working tree's root
when the run works in a worktree — under `--worktree`, in a `/creview:start` pull
request review that checks the pull request out in one, or in a directly invoked
`/creview:triage` / `respond` / `resolve` whose review document's code is checked out in
one — and `(none)` otherwise.
`/creview:rounds` passes it in every launch prompt it issues; `review-leader` forwards the
value it received, `(none)` included, to every sub-agent it launches; the `/creview:start`
/ `triage` / `respond` / `resolve` leaders pass the value an upper flow gave them, or
`(none)` when invoked directly, except that a leader working in a worktree of its own
passes its own; cdev passes it through the spawn contract. The detection rules
(`agents-detection.md` / `build-format-detection.md`) and `scope-analysis.md` resolve the
project's `.claude/agents/` / `.claude/rules/` against it when it is other than `(none)`,
and against `target_dir` otherwise. Launches nested
inside a template (the challenge / adjudication sub-agents `triage.md` spawns) do not
receive it, so the templates they run must not depend on it.

Every launch prompt — nested launches included — also passes `target_dir`, the work target:
the worktree when the run works in one (under `--worktree`, in a `/creview:start`
worktree review, or in a `/creview:triage` / `respond` / `resolve` worktree), otherwise the
repository root (`git rev-parse --show-toplevel`). Every
creview and cdev entry point rejects a session started in a subdirectory of the repository
(non-empty `git rev-parse --show-prefix`) with an error, with or without `--worktree`, so
every sub-agent's current working directory is
`target_dir`, the single base for relative paths, for where commands run, and for the
write scope. The write-scope bullet in `rules/sub-agent.md` / `rules/teammate.md` confines
every sub-agent's writes to `{{target_dir}}`, its working directory (`tmp_dir`), and the
output paths it is given, judged by prefix with no `..`, where `\` and `/` count as the
same separator and a drive letter's case is ignored; paths in a task are passed as given,
never re-rooted by a leader.

The launches of cgh's `comment-writer` are the exception: they pass only
the variables their templates name, as absolute paths, with no `plugin_root`, `main_root`,
`target_dir`, or Round-specific overrides, since those templates read no bundled rule and the
agent has Read and Write only. A cgh launch that goes beyond that passes all three.

The launches of `prompt-tester`, in cdev and in creview, are an exception as well: so that the
tester carries no context of the run, the same plugin's `prompt-sensei` launches it with an
inline prompt, with no external template, no `template_id`, and no `plugin_root`, `main_root`,
or `target_dir`. The agent has Read, Glob, and Grep only.

`/cdev:loop` runs `/cdev:coding` and `/creview:rounds` inline, so each keeps this contract as
its own leader. The loop leader launches two sub-agents itself, the post-mortem and the
`--cleanup` planner, each in a colon-form launch block that passes `plugin_root`, `main_root` =
`(none)`, and `target_dir` = the repository root, since the leader stays in the main working
tree between phases.

---

## Code Style & Formatting

- **Markdown skills / templates / rules are AI-facing prompts.** Follow
  [.claude/rules/prompt.md](.claude/rules/prompt.md): imperative, minimal headings, no
  decorative Markdown, no meta-commentary, no chat-context dependence.
- **READMEs and this doc set are human-facing.** Follow
  [.claude/rules/document.md](.claude/rules/document.md) (audience-independent, escape `\|`
  in table cells, wrap ~100 cols).
- **Code comments** (scripts) follow
  [.claude/rules/comment.md](.claude/rules/comment.md): fix the code, defer with a short
  `FIXME:`/`TODO:`, no change-history narration.
- **Python** (helper scripts): PEP 8, runs on Python ≥ 3.9.
- **Preserve verbatim across translation/transformation**: every `{{...}}` placeholder,
  `${CLAUDE_PLUGIN_ROOT}`, `.claude/...` paths, `template_id` UUIDs, `allowed-tools`
  lines, JSON/JSONL field names, emoji (🔧 🚫 ▶️ 🔻 🚧 🟢 ✅ 💬), skill names, severity
  labels, and Markdown structure. Only translate prose.
- **Line endings**: existing skill/template files use CRLF (inherited from upstream).
  Do not bulk-reflow; keep diffs minimal.

---

## Coding Guidelines

### Editing an active skill or template

1. Make the change in the Japanese `src/<plugin>/...` master and in the active
   `<plugin>/...` file together (translation-paired).
2. Keep the structural 1:1 mapping (Source-of-truth section). Run the token-placement
   invariant check.
3. If you add a sub-agent template, give it a fresh `template_id` UUID and reference that
   exact UUID in the SKILL.md step that launches it.
4. Update the relevant `README.md` **and** `README_ja.md`.

### Adding a skill to a plugin

1. Create `<plugin>/skills/<name>/SKILL.md` (`name: <name>` frontmatter) and
   `templates/*.md` as needed; mirror it under `src/<plugin>/skills/<name>/` in Japanese.
2. Use `${CLAUDE_PLUGIN_ROOT}/...` in the SKILL body / `allowed-tools`; use
   `{{plugin_root}}/...` inside templates and the bundled rules they point to, and pass
   `plugin_root`, `main_root`, and `target_dir` in every launch prompt (cgh's
   `comment-writer` and the `prompt-tester` of cdev and creview excepted; see Sub-agent
   launch contract) —
   `main_root` is the
   main working tree's root under `--worktree` or the value an upper flow passed, and
   `(none)` otherwise; `target_dir` is the work target (see Sub-agent launch contract).
3. Resolve reviewers/fixers via the destination project's `.claude/agents/` with a
   `general-purpose` fallback — do not hardcode a destination-project agent name; name a
   bundled agent only by its namespaced name.
4. Add the command to the marketplace `README.md`/`README_ja.md` and the plugin
   `README.md`/`README_ja.md`.

### Adding / changing a marketplace entry

- First-party plugin: `"source": "./<dir>"`. External: `{"source":"github","repo":"…"}`.
- `name` in `.claude-plugin/plugin.json` must equal the marketplace entry `name` and the
  install target (`/plugin install <name>@opensphere-inc`).

### Naming conventions

- Skill dirs / `name:` — kebab/lower (`start`, `triage`, `select-fix-targets`).
- Template files — kebab-case `.md` with a `template_id` UUID in frontmatter.
- Data files — a JSON file a skill run writes or reads to control its work is named `.jsonl`,
  never `.json`, whoever writes it.
  - Examples: a state or result file, a sub-agent's output, a script's intermediate file.
  - Not data files: plugin manifests, the destination project's files such as `.mcp.json` or
    `package.json`, a path the user gives such as a `--result` value, and the JSON a script
    prints.
  - Why: some Claude Code environments ask before a Write or Edit of a `*.json` file, which
    stops an unattended run.
  - Line layout: every data file is JSON Lines, whoever writes it.
    - Each line is one complete JSON object on its own; no value spans several lines.
    - The file's spec states its shape: the docstring of the script that writes it, or the
      prompt that tells an agent to write it.
    - Record file: one record per line, so any range of lines holds whole records only.
      - A list that an agent reader is told to read in parts when Read reports it too large
        takes this shape, since Read splits a file only by line range.
      - Examples: creview's `pr-context.jsonl` and `pr-comments/batch-{n}.jsonl`, and cgh's
        comment batches.
      - creview's `events.jsonl`, the event log `render-review.py` reads, is also a record
        file.
    - Single-object file: every other file, such as a state or result file or an agent's
      output, is one line holding one object.
    - Metadata line: a record file whose spec defines one puts the values about the whole list
      on line 1, as a flat `{"type": "meta", ...}`; no other file has one.
    - `type`: every line of a record file that has a metadata line or more than one kind of
      record carries `type` as its first key.
      - Its value is `meta` on the metadata line, and on a record line the record's kind,
        named in singular snake_case after the list it forms, such as `review_comment`.
      - The record's other fields sit beside `type` under their usual names, unwrapped.
      - A record file with one kind of record and no metadata line, such as `events.jsonl`,
        carries no `type`.
    - Lines are split on `\n` alone, with one trailing `\r` removed.
      - A reader does not use `str.splitlines()`, which also splits on U+2028, U+2029, and
        U+0085.
      - A line a script writes holds none of those three characters raw; the script writes
        them as `\u2028`, `\u2029`, and `\u0085`.
    - A reader skips blank lines, as `check-jsonl.py` does.
      - When `check-jsonl.py` does not validate an agent's output, the script that reads it
        runs the checks `check-jsonl.py` runs and also requires a single-object file to hold
        exactly one non-blank line.
    - `check-jsonl.py` accepts a file only when each non-blank line parses on its own as one
      JSON object.
      - It skips blank lines and rejects an empty file, a line holding an array or a scalar,
        and a file whose one value spans several lines.
      - It checks syntax only, not the schema, `type`, or the metadata line.

---

## Testing & Validation

There is no automated test suite. Before considering a change done:

- Run the consistency checks in **Build / Run / Validation**.
- Confirm `src/` ↔ active parity (file set + `template_id` set identical per plugin).
- Confirm no stale upstream skill paths remain in active files
  (`parallel-review` / `review-respond` / `review-resolve` / `review-rounds` as
  `.claude/skills/...` references).
- For prompt edits, re-check against [.claude/rules/prompt.md](.claude/rules/prompt.md);
  for doc edits, [.claude/rules/document.md](.claude/rules/document.md).
- Manually install all three plugins and exercise each command (see install smoke test).

---

## CI / CD

There is currently **no CI workflow** in this repository. Validation is manual /
local (the checks above). Adding a lightweight GitHub Action that runs the JSON /
invariant checks is a reasonable future task.

Release/versioning: each plugin's `.claude-plugin/plugin.json` carries its own semver
(`0.X.Y` pre-1.0).

---

## Common Tasks for AI Agents

### Re-syncing src ↔ active after an edit

Edit the Japanese master and the English active file as a pair. Verify: same file set,
same `template_id` set, token-placement invariant holds, READMEs (EN+JA) updated.

### Modifying the triage/respond split

The handoff is the **review document metadata**, not a temp dir. `/creview:triage` must
persist `triage`+`estimate` (its compile step); `/creview:respond` must read them from the
doc (`select-fix-targets.md`) — never assume a shared `tmp_dir` across the two skills.

### Updating documentation

Any change to `README.md` requires the matching `README_ja.md` update (and vice-versa);
keep the H1 cross-link line (`*[日本語版 README](README_ja.md)*` /
`*[English README](README.md)*`) intact.

---

## Important Warnings

- **Token-placement invariant.** The token follows who opens the file. Files Claude Code
  loads itself — SKILL.md bodies / `allowed-tools` and bundled agent definitions
  (`agents/*.md`) — use `${CLAUDE_PLUGIN_ROOT}`, which Claude Code expands. Files a sub-agent
  opens with Read — `templates/*.md` and the bundled rules it is pointed to
  (`rules/sub-agent.md`, `rules/teammate.md`, `rules/agents-detection.md`,
  `rules/build-format-detection.md`, `rules/commit-plan.md`) — use `{{plugin_root}}`: Read
  returns them raw, so `${CLAUDE_PLUGIN_ROOT}` would stay unexpanded there, while `plugin_root`
  is already in the sub-agent's scope (the leader resolves it and passes it in the launch
  prompt; in cdev, the spawn contract). Never put `${CLAUDE_PLUGIN_ROOT}` in a template or a
  bundled rule; never put `{{plugin_root}}` in a SKILL. (`agents/review-helper.md` /
  `agents/review-leader.md` / `agents/pr-description-reviewer.md` /
  `agents/pr-comment-compiler.md` /
  `creview/agents/prompt-sensei.md` mention `{{plugin_root}}` only to name that template
  variable.)
  `rules/sub-agent.md`, `rules/teammate.md`, the detection rules, and `rules/commit-plan.md`
  carry `{{target_dir}}` on the same basis: every launch passes `target_dir`.
  `rules/wontfix.md` carries `{{previous_round_doc_paths}}` on the same basis: every
  template that references it receives that launch variable.
  `rules/pr-comment-doc.md` is opened with Read by the `/creview:triage` / `resolve` leaders in
  PR mode, on the same basis as the next rule.
  `rules/doc-worktree.md` is opened with Read by the `/creview:triage` / `respond` /
  `resolve` leaders, so it uses `{{plugin_root}}` as well, and those SKILLs name its
  `plugin_root` variable without writing the `{{...}}` token.
  `cgh/rules/leader.md` is opened with Read by the `/cgh:*` leaders on the same basis, and
  their SKILLs name its `plugin_root` variable the same way.
  `cdev/rules/commit-plan.md`, which the planners of `/cdev:coding` and `/cdev:loop --cleanup`
  Read, is also opened with Read by the `/cdev:coding` leader for the message of its fallback
  commit, on the same basis.
- **`template_id` must match.** The SKILL step's hard-coded UUID and the template's
  frontmatter `template_id` must be identical, or the leader will loop relaunching.
- **src ↔ active parity is a contract.** Do not edit one side only. A structural
  divergence breaks the documented localization workflow. This holds for the edits a skill
  makes as well, even when its procedure names one side only; see
  `.claude/rules/paired-files.md`.
- **`src/` is not shipped.** It sits outside the plugin `source` dirs on purpose. Do not
  move plugin runtime files under `src/` or reference `src/...` from active skills.
- **Resolve reviewers/fixers by detection; hardcode only bundled agents.** Active skills resolve
  the reviewers/fixers they pick by detection from the consuming project's `.claude/agents/`
  (then the user and plugin-bundle scopes; see Agent-dispatch generalization) with a
  `general-purpose` fallback. Re-introducing hardcoded names of destination-project agents
  (`*-sensei` and the like) breaks portability. Apart from the built-in `general-purpose`, the
  only agents a skill names directly are bundled ones, by their namespaced names, in the fixed
  roles it runs them in, such as `creview:comment-sensei`, `creview:prompt-sensei` (the prompt
  review, the interpretation test, and the fix of its failures in `/creview:respond`), and
  `cdev:prompt-sensei` (the prompt teammate, and the reviewer a QA-fix cell spawns for a
  prompt-test failure).
- **CRLF line endings** in skill/template files are inherited from upstream. Avoid global
  reflow/`autocrlf` churn so diffs stay reviewable.
- **Bundled rule cross-references resolve relative to the file.** `creview/rules/sub-agent.md`
  points at sibling `comment.md`/`document.md` "in the same directory". Keep this relative
  form — absolute `.claude/...` paths would not resolve in the consuming project. (The
  detection rules
  `agents-detection.md` / `build-format-detection.md` instead express their plugin-bundled
  scope with the `{{plugin_root}}/...` launch variable; see the Token-placement invariant.)
- **`scripts/lib/scratch-guard.py` and `scripts/del-tmp.sh` are byte-identical across all six
  copies** (`creview/`, `cdev/`, `cgh/`, and their `src/` mirrors), and `scripts/check-jsonl.py`
  across all four (`creview/`, `cdev/`, and their mirrors); each plugin ships its own copy
  because plugins install independently. Edit one copy and replicate to the others;
  `tests/scratch-guard-test.sh` fails on any drift. `scripts/worktree.sh` is likewise
  byte-identical across all four copies (`creview/`, `cdev/`, and their `src/` mirrors).
  `scripts/fetch-diff.sh` (in `creview/` and `cdev/`), `cdev/scripts/restore.sh`,
  `cdev/scripts/commit-plan.py`, `creview/scripts/gh-pr.py`, and
  `creview/scripts/compile-pr-comments.py`, and `cgh/scripts/gh-review.py` are likewise each
  byte-identical with its own `src/` mirror.
- **`creview/rules/prompt.md` is a byte-identical copy of `cdev/rules/prompt.md`**, and
  `src/creview/rules/prompt.md` of `src/cdev/rules/prompt.md`: `/creview:respond` applies the
  same prompt discipline as `/cdev:coding`, and each plugin ships its own copy. Edit one copy
  and replicate to the other; `tests/scratch-guard-test.sh` fails on any drift.
- **`creview/rules/contract-style-prompts.md` restates part of `cdev/rules/prompt.md`** and
  of its copy `creview/rules/prompt.md`. It
  rephrases § Contract-style prompts and the definition of an AI-facing prompt file as the
  criteria of the `/creview:rounds` divergence gate. The over-specified prompt pattern of
  `cdev/rules/divergence.md` judges by `cdev/rules/prompt.md` without restating it, and its
  detail finding matches the procedure-detail finding of `contract-style-prompts.md`.
  `contract-style-prompts.md` and `divergence.md` are not byte-identical copies of the prompt
  rule, so no test catches their drift: when you change one, check the others.
- **§ Documentation text of `creview/rules/sub-agent.md` and of `cdev/rules/teammate.md` hold
  the same text**, and so do § 人向けテキスト of their `src/` masters. The definition of
  documentation text, the documentation files and the prose comments in other files, decides
  what the skills treat leniently without `--strict-docs`.
  `cgh/skills/gate/templates/blocking-judge.md` and its `src/` master restate the same
  definition in a self-contained form, since the `comment-writer` that reads them reads no
  bundled rule. None of these is a byte-identical copy, so no test catches their drift: when you
  change one, check the others.
- **A sub-agent's Write is rejected when the `.md` basename starts with `REPORT`,
  `SUMMARY`, `FINDINGS`, or `ANALYSIS`** (case-insensitive, basename only). Claude Code's
  Write tool blocks it and tells the sub-agent to return the content as text instead. Output
  paths whose basename comes from a runtime value therefore carry a fixed prefix — creview's
  `{tmp_dir}/reviews/{scope_id}/review-{reviewer-name}.md` (the aggregator recovers the
  reviewer name by stripping it; the `:` of a namespaced agent name is written as `__`,
  since a Windows file name cannot hold `:`) and cdev's `{design_dir}/design-{slug}.md`. Keep those
  prefixes: a destination-project agent name or a team-analysis slug can begin with any of
  the four words.
- **Agent definitions use `tools:`; skills / commands use `allowed-tools:`.** `allowed-tools`
  is not a supported sub-agent frontmatter field, so a tool list written under that key in
  `<plugin>/agents/*.md` is ignored and the agent runs with every tool.

---

## Agent Teams

### Communication language

- Respond to the user in the language they use (Japanese ↔ English).
- Content written into the repo follows the **Language Policy** section (active = English,
  `src/**` = Japanese Markdown and byte-identical English scripts, `*_ja.md` = Japanese).

### Team leader policy

- The team leader focuses exclusively on orchestrating teammates and does not edit files
  itself.

### Team creation policy

- Team size 3–5, chosen by task; each teammate works on different files (no edit
  conflicts).
- Research / review first, then dispatch for parallel execution.
- Do not use sub-agents for work that fits a team. **Exception**: parallel reviews and
  **bulk translation** (the src ↔ active localization is a canonical bulk-translation use
  case) may use sub-agents.

### Recommended specialists

- **translation-sensei** — src ↔ active localization, README_ja sync (token-preserving
  translation).
- **prompt-sensei** — SKILL.md / template prompt structure vs
  `.claude/rules/prompt.md`.
- **devops-sensei** — marketplace.json / plugin.json manifests, future CI.
- **python-sensei** — helper script (`scripts/*.py`, `compile-review.py`) correctness.

For full per-skill detail, see each plugin's `README.md` and the skill `SKILL.md` files.
