# AGENTS.md — opensphere-inc Claude Code Plugin Marketplace

For the rules and pitfalls of changing this repository, see **[CLAUDE.md](CLAUDE.md)**.
What each plugin and skill does is in the plugin's `README.md` and its `skills/*/SKILL.md`.

## Quick Reference

- **Content**: Markdown (AI-facing prompts), Bash, Python ≥ 3.9 (helper scripts)
- **Distribution**: Claude Code plugin marketplace (git-based), `name: opensphere-inc`
- **Plugins**: `creview` (code review workflow), `cdev` (team-native coding workflow;
  depends on `creview`), `cgh` (GitHub pull request workflow on top of `creview`)
- **License**: MIT
- **Maintainer**: OPENSPHERE Inc.
- **No build step. No CI.** Validation = the checks and self-tests in CLAUDE.md
  § Build / Run / Validation, and the manual smoke test in `tests/smoke-test.md`.

## Essential Rules

1. **Language policy is not "English only".** Active plugin files = English;
   `src/**` = Japanese master, whose scripts stay byte-identical English copies;
   `*_ja.md` = Japanese. Top-level docs = English.
2. **`src/` is the editing master.** Edit `src/<plugin>/X` and active `<plugin>/X` as a
   translation-paired change and keep them structurally 1:1. Every edit extends to the
   counterparts of the files it changes, byte-identical copies across plugins included,
   even when a skill's procedure confines an edit to the files it names; see
   `.claude/rules/paired-files.md`.
3. **Token-placement invariant.** `${CLAUDE_PLUGIN_ROOT}` only in files Claude Code loads
   itself (SKILL.md bodies / `allowed-tools`, bundled `agents/*.md`); `{{plugin_root}}` only
   in files opened with Read (templates and bundled rules). Never cross them.
4. **`template_id` must match** the per-step UUID hard-coded in the SKILL that launches it.
5. **Reviewers come from the destination project.** Skills resolve reviewers / fixers by
   detection with a `general-purpose` fallback, and name a bundled agent only by its
   namespaced name.
6. **The review document is the handoff between creview skills**, not a shared temp dir.
7. **Preserve verbatim** across translation: `{{...}}` placeholders,
   `${CLAUDE_PLUGIN_ROOT}`, `.claude/...` paths, `template_id` UUIDs, `allowed-tools`,
   JSON field names, emoji, skill names, severity labels, Markdown structure.
8. **`src/` is not shipped**; never reference it from active skills.
9. **Keep README EN ↔ JA in sync**, including the H1 cross-link line.
10. **CRLF** in skill/template files is inherited from upstream; avoid global reflow churn.
11. **Agent frontmatter uses `tools:`**, not `allowed-tools:` (that key is ignored in
    `agents/*.md`, leaving the agent unrestricted).
12. **Skill data files are `.jsonl`, never `.json`**, and are JSON Lines. See CLAUDE.md
    § Naming conventions.
13. **Do not turn this file or CLAUDE.md into a feature ledger**; see
    `.claude/rules/agent-docs.md`.
