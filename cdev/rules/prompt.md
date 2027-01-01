# Prompt Discipline

When writing or modifying AI-facing prompts, follow these rules. An AI-facing prompt is a file an AI agent reads as its instructions, and only these kinds: agent definitions, skills (SKILL.md), slash commands, rules, and the prompt templates a skill has an agent Read. Project memory files such as CLAUDE.md / AGENTS.md (documentation humans read as well, governed by [document.md](document.md)), an externalized Markdown output template (the skeleton an agent fills), and a prompt string embedded in source code are not AI-facing prompts.

These rules do not apply to human-facing documentation (README, API references, design docs, etc.). Human-facing documentation is governed by [document.md](document.md).

## Contract-style prompts

An AI-facing prompt is not program code. The AI infers requirements from context even when an instruction is loose, so do not write rigid procedural instructions where consistency and reproducibility are not required.

- State the goal concretely and leave the method of reaching it to the executing AI. Do not over-specify the procedure.
- State explicitly the contracts that must hold at each checkpoint — a command that must be run in a given form, the format of a return value, and the like.
- When a strict command line or execution flow is required, consider extracting it into an external script and writing only its invocation and the expected result in the prompt.
- Recommended pattern: state the result to be obtained (the goal) and lay out the tools to be used.
- Anti-pattern: enumerate the exact command lines procedurally in the prompt and make the AI follow them.

## The reader is an AI

- The reader of a prompt is an AI agent. Explanatory writing aimed at users or other humans is unnecessary.
- Do not write meta-commentary like "This prompt was created to ..." or "The following describes ...". Write the instruction itself.
- Limit explanations of background and motivation to what the AI needs for judgment. Do not include history that does not affect the AI's work.

### Meta-explanation patterns to avoid

The patterns below have no effect on AI runtime behavior, so remove them. The list items are example clusters; the final decision follows the Decision criterion at the end of this subsection. When multiple patterns coexist in a single sentence, remove only the matching portion and keep the actual instruction for the current step.

- Restating the effect of an action: "Do X. This causes Y to happen." / "By doing X, Y is achieved." / "Do X to propagate it to Z." (the effect of the immediately preceding action is inherent in the action itself)
- Emphasizing the intent of an action: "Be sure to Y." / "Do X without omission." / "Always do Z." (the imperative verb already conveys intent)
- Explanatory preambles: "In what follows ..." / "This section ..." / "Next, we describe ..." / "To do X, ..." (in-prompt or in-section structural narration that is self-evident from the body)
- Maintenance guidelines aimed at editors: "Avoid duplicate descriptions." / "Future maintainers should X." / "When editing the code, ..." (these address the editing of the SKILL or Rule itself, not actions the AI executes)
- Forward references to other steps: "This is not done in this step; it is done in Step N." / "Aggregation is performed in the next step." (information about other steps that the reader does not need to execute the current step; distinct from explanatory preambles, which describe in-prompt structure rather than other steps)

Decision criterion: if removing a sentence does not change the action the AI should take, remove it. This criterion applies to all items in the list above.

### Judgment WHY vs effect-restatement WHY

WHY explanations come in two kinds. Keep the first; remove the second.

- **Judgment WHY** (keep): constraints, hidden premises, or anti-misunderstanding notes the AI needs when judging edge cases.
  - Example: "cat heredoc breaks quoting on apostrophes inside values, so it cannot be used" (prevents the misunderstanding "is it OK if there are no apostrophes?").
  - Example: "Do not throw C++ exceptions across the C API boundary (prevents ABI mismatch)" (provides the basis of the constraint).
- **Effect-restatement WHY** (remove): restates the effect of the immediately preceding action.
  - NG: "Append it. This propagates it to the Sub." ← appending itself is the propagation.
  - NG: "Read it. This obtains the data." ← reading itself is obtaining.
  - Decision: is the effect inherent in the action itself? If yes, remove.

### Separation of maintenance guidelines from runtime instructions

- AI runtime instructions: concrete actions for the AI to read and execute. Write these in the prompt.
- Maintenance guidelines: editing policies for the prompt / skill / rule itself. They do not affect AI runtime.
  - NG: "Do not duplicate common rules." / "Do not include meta-explanations in Sub prompts." (these are policies for editing the prompt)
  - Treatment: consolidate them into a meta rule file like this one (prompt.md), or remove them. Do not write them in the body of an individual prompt.

## Structure and decoration

- Excessive decoration is unnecessary. Keep heading hierarchy minimal.
- Use the minimum line breaks required. Separating paragraphs with blank lines is enough.
- As a rule, do not use tables. Replace them with bullet lists.
  - Exception: When specifying an output format for the AI, showing a table as an output example is acceptable.
- Use emphasis (`**` and `*`) only for genuinely important points. Overuse dilutes the meaning.

## Embedded prompts and output templates

- Write a prompt embedded in a triple-backtick code block for the Agent tool as plain text: no headings, tables, or emphasis (`**` / `*` / `__`). The table exception in § Structure and decoration does not apply inside this block. Bullet lists for genuine enumerations and code / JSON snippets are allowed. Keep the body of a Markdown output template out of this block; to hand one over, write the path of the file that holds it and have the agent Read it. Write placeholders the caller fills as `{...}`.
- In a skill (its SKILL.md and the templates it has an agent Read), do not embed a Markdown output template (the skeleton of the Markdown a prompt has an agent produce) in a code block. Put it in its own file under the skill's `templates/` and leave in the body only its path and who Reads it. An agent definition, slash command, or rule outside a skill keeps its output template embedded, since Claude Code loads a file placed beside it (under `agents/`, `commands/`, or `.claude/rules/`) as one more agent, command, or rule. Embed the template in a code block of the file's own body, separate from any prompt for the Agent tool; headings and tables are allowed there. When an agent launched from such a file needs a skeleton, put it in that agent's definition, or put it in a file outside those three directories and have the prompt give the agent that file's path to Read. Input-format examples and non-Markdown formats (JSONL, JSON, command lines) may stay embedded.

## Eliminating context dependence

- Do not write in a way that depends on the chat context (same policy as [document.md](document.md)).
- Avoid phrasings that presume conversation history, such as "Because the user said ..." or "In the previous prompt ...". Each prompt must stand alone.

## What to include

- Include only the instructions and context the agent needs to do its work.
- Drop digressions, supplementary remarks, and "just-in-case" information. AI accuracy degrades with verbose instructions.
- Write instructions concretely. Avoid vague directives ("appropriately", "nicely", etc.); state the judgment criteria explicitly.

## Output format instructions

- When the AI outputs Markdown, note that Markdown viewers do not render single newlines as line breaks.
  - To split lines visually, use a list (`-` or `1.`) or separate paragraphs with a blank line.
  - Just inserting `\n` results in a single paragraph with whitespace separating the parts after rendering.
- When instructing the AI to produce Markdown output, write the format spec with this in mind.
