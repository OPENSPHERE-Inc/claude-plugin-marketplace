# CLAUDE.md and AGENTS.md

`CLAUDE.md` and `AGENTS.md` are loaded into every session. They hold only what an agent changing this repository needs and cannot read from the files themselves. Do not use them as a ledger of features or files.

When you add or change a feature, do not add to them:

- What a skill, agent, script, or flag does, or the steps of a workflow. That belongs in the SKILL.md, the template, the script, and the plugin's README.
- A list of files, agents, rules, or scripts, or of the files a rule applies to. State the criterion instead, such as "every bundled rule opened with Read".
- Manual test scenarios. Add them to `tests/smoke-test.md`.
- Change history.

Add to them only:

- A rule or invariant that holds across files or skills and that a change can break without any test failing, with its reason when the reason is needed to judge an edge case.
- A pitfall an agent is likely to fall into when it adds or changes a feature here.
- A command that validates the repository.

When a rule needs a list kept in sync, keep the list in the one place a tool checks, such as the `same` checks of `tests/scratch-guard-test.sh`, and point to it.

When you edit `CLAUDE.md`, keep the section headings that files under `.claude/` cite as `CLAUDE.md § ...`, or update those citations.
