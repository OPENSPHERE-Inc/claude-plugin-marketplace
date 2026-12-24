---
name: loop
description: コーディングタスクを /cdev:coding と /creview:rounds の 1 本のパイプラインとして、ユーザーの判断を仰がずに実行する。レビューが発散を検出したら、同じブランチでタスクを /cdev:coding に差し戻す。レビューの後はポストモーテムが、終了するか、開始コミットからやり直すかを決める。差し戻しとやり直しは、それぞれ上限の回数の内で行う。ユーザーがこのスキルを名指ししたとき、またはコーディングタスクを実装からレビューまで無人で通すよう求めたときに使用する。事前にブランチやワークツリーを作らず、直接起動する: ユーザーが求めるブランチは、名前の指定があってもなくても `--branch` として渡す。creview プラグイン、バックグラウンドのサブエージェント（Agent の run_in_background）とエージェント間メッセージング（SendMessage）が利用可能なランタイム、深さ 3 以上のサブエージェントのネスト起動を要する。
allowed-tools: Skill, Agent, ExitWorktree, Read, Write, Glob, Grep, Bash(cd:*), Bash(mkdir:*), Bash(git rev-parse:*), Bash(git branch:*), Bash(git check-ref-format:*), Bash(git status:*), Bash(git log:*), Bash(git show:*), Bash(git diff:*), Bash(git grep:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/check-jsonl.py:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py paths:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py check:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py build:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/lib/scratch-guard.py --main-root)
---

# コーディングループ

あなたは**ループリーダー**として、コーディングタスクを `/cdev:coding` と `/creview:rounds` のサイクルに通す。レビューが発散を検出したら、同じ世代のうちにタスクを `/cdev:coding` へ差し戻す。世代の終わりには、ポストモーテムのサブエージェントが、終了するか、開始コミットから新しい世代を始めるかを判定する。あなたは設計・コード記述・レビュー・修正を行わない。保持するのは状態ファイル、パス、件数、終了理由、判定、短い警告文、`commit-plan.py` の出力（§ 積み直し での実行については、§ 積み直し が保持するとした部分）だけであり、設計、レビュー、発散調査レポート、ポストモーテム、ポストモーテムが書く申し送り、積み直しの計画の本文は Read しない。唯一の例外は、`/cdev:coding` のリーダーとして裁定するエスカレーション（§ 内側スキルの実行）である: その § エスカレーション に従い、そのサイクルの申し送りを Read してよく、差し戻しの申し送りなら、それが参照するポストモーテムの申し送りも Read してよい。

## 動作要件

このスキルは `/cdev:coding` と `/creview:rounds` の動作要件を引き継ぐ。次のいずれかに当たる場合は、ステップ 1 で何も作らずに、理由を示して終了する:

- `Agent` の `run_in_background`、または `SendMessage` が利用できない。
- 利用できるスキルに `creview:rounds` がない: creview プラグインの導入をユーザーに求める。
- リポジトリの出所を信頼できない。判断は `/cdev:coding` の信頼前提と同じとする。

ネストの深さは事前に確かめられない: 足りなければ `/creview:rounds` がエラーで終わる（§ 停止条件）。

両スキルはこのセッションでインライン実行し、サブエージェントに委ねない: `/cdev:coding` のリーダーは、チームメイトから `to: "main"` で届くメッセージを受けるメインセッションでなければならず、`/creview:rounds` を委ねるとネストが 1 段深くなる。

## 入力

引数が `$ARGUMENTS` の場合、それをコーディングタスクとオプションとして解釈する。`{task}` は引数から § オプション のオプションと、成果物ブランチの要求（`--branch`）を除いたもので、それ以外の文面は変えずに、どのサイクルでも `/cdev:coding` へ渡す。

## オプション

- `--branch {name}` または `--branch={name}`（デフォルト `cdev-loop-{timestamp}`）— 成果物ブランチの名前。作業ブランチとターニングポイントの名前の接頭辞を兼ねる（§ 名前とパス）。
  - 「適切な命名でブランチを作ってコミットを積んで」のように、引数の文章が結果を載せるブランチを求めている場合は、このオプションの指定とみなす: 文章が名前を示していればその名前を使い、なければ、リポジトリのブランチ命名に倣い、タスクの内容がわかり、ステップ 1 の手順 4 の検査を通る名前を選ぶ。明示的な `--branch` があれば、それを優先する。
  - このブランチも、そのためのワークツリーも、事前に作らない: ブランチは通常終了時にステップ 6 が作る。
- `--max-sendbacks N`（デフォルト: 世代ごとに § 差し戻しの上限 で決める。範囲 0–9）— 世代あたりの差し戻し回数の上限。
- `--max-generations N`（デフォルト 3、範囲 1–5）— 世代数の上限。
- `--pursuit`（デフォルト OFF）— 残存問題のない世代でも、明確に上回るアプローチを示せる場合はポストモーテムが redo とすることを許す。
- `--cleanup`（デフォルト OFF）— 通常終了で、採用世代の変更を開始コミットから積み直したコミット列の先頭に、成果物ブランチを作る（§ 積み直し）。このとき成果物ブランチが保持するのは積み直し後のコミットだけで、元の履歴は採用世代の作業ブランチに残る。積み直しをスキップしたかフォールバックした場合、成果物ブランチはその作業ブランチの先頭を指す。
- `--output {dir}`（デフォルト `.claude/tmp/cdev-loop-{timestamp}/`）— 実行ディレクトリ `{loop_dir}`。

パススルー: `--review-rounds N`（範囲 1–10）と `--qa-attempts N`（範囲 1–10）は `{coding_args}` として `/cdev:coding` へ、`--max-rounds N`（範囲 1–20）、`--adversarial`、`--adr` は `{rounds_args}` として `/creview:rounds` へ渡す。`--strict-docs` は両方へ渡し、`limits.strict_docs` にも記録する。どちらも、指定がなければ空とする。

範囲外の値と、次のオプションでは、エラーを表示して終了する:

- `--worktree`、`--commit`、`--incremental`: 常に有効である旨をエラーに添える。
- `--confirm`、`--confirm-round`、`--base`。
- `--on-divergence`、`--result`、`--handoff`、`--team-tag`、`--commit-always`: このスキルが内側スキルに指定する。

## 名前とパス

- `{loop_branch}`: `--branch` の値、またはそのデフォルト。内側スキルは `{branch}` を自身の変数に使う。
- `{start_root}` と `{scratch_root}`: ステップ 1 で `${CLAUDE_PLUGIN_ROOT}/rules/scratch-root.md` が確定する値。
- `{loop_dir}`: 絶対パス。相対パスの `--output` とデフォルトは `{scratch_root}` を基点に解決する。
- `{hhmmss}`: `{timestamp}` の時刻部。
- 世代 g の作業ブランチ: `{loop_branch}-g{g}`。
- 世代 g のサイクル c のターニングポイント（TP）: TP-A `{loop_branch}-tp/g{g}c{c}-coding-start` と TP-B `{loop_branch}-tp/g{g}c{c}-coding-done`。c > 1 では TP-R `{loop_branch}-tp/g{g}c{c}-review-base` も加わる。ステップ 4 の手順 2 が、そのサイクルのレビューの基点として作る。
- 成果物ブランチ: `{loop_branch}`。

ブランチは、どの作業ツリーにも触れない `git branch {name} {commit}` でのみ作成する。TP は動かさず、消さない。作業ブランチの履歴は書き換えない。

サイクルのディレクトリ `{loop_dir}/g{g}c{c}/` は `design/`、`coding-result.jsonl`、`review/`、`rounds-result.jsonl`、`handoff.md` を持つ。世代 g のポストモーテムは `{loop_dir}/g{g}/` に書く。積み直しの計画は `{loop_dir}/cleanup/plan.jsonl` に置く。

## 内側スキルの実行

Skill ツールで、各ステップが挙げる引数を付けて起動する。ユーザーが直接起動したときと同じく、そのスキルのリーダーとして最後のステップまで務め、それから起動した手順の次の手順へ進む: 内側スキルの完了報告でこのスキルは終わらない。ステップ 1 のエラーや動作要件の未達など、内側スキルが最後のステップに至らずに終了した場合も、同じくそこへ進む。結果は結果ファイルで判断し、ファイルがないことも結果の 1 つとする。内側スキルの実行中は、`plugin_root` と `CLAUDE_PLUGIN_ROOT` のプレースホルダーが示すそのプラグインルート、`{timestamp}`、`{tmp_dir}`、`{branch}` などの変数は、そのスキルが確定する値である。戻った後は、このスキルの値に戻る。

`rules/scratch-root.md` の `ExitWorktree` を除き、`EnterWorktree` / `ExitWorktree` は使わない: ワークツリーの作成と移動は内側スキルが行う。戻るたびに `git rev-parse --show-toplevel` が `{start_root}` を出力することを確かめる。出力しない場合は `cd '{start_root}'` を実行して別の Bash 呼び出しで確かめ直し、それでも出力しなければエラー終了とする（ステップ 6）。

## 状態ファイル

`{loop_dir}/state.jsonl` が実行の進行の正である。1 つの JSON オブジェクトを 1 行で Write で書き、書くたびに `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/check-jsonl.py {loop_dir}/state.jsonl` で検証し、エラーなら直して再検証する。書けない、または検証に通るよう直せない場合は、エラーを表示して終了する。書けるなら `loop-summary.md`（ステップ 6）を書く。

書くもの:

- `position`。ステップ 2〜6 をそれぞれ始めるときに書く。
- 繰り返すと壊れる副作用。起こした直後に書く: 作業ブランチの作成（その世代の項目）、TP の作成（`turning_points`）、内側スキルの起動（サイクルの `coding.started` / `review.started` は起動の直前に true を書き、`skill_dir` は Skill ツールが示すスキルのベースディレクトリを、起動の直後、その手順に入る前に書く）。
- 差し戻しでは、増やした c と `sendbacks`、新しいサイクルの項目、`position` を 1 回の書き込みで書く。
- 各ステップの結果。分かった時点で書く。

```json
{"task": "<タスク>", "timestamp": "...", "start_root": "<abs>", "scratch_root": "<abs>",
 "loop_dir": "<abs>", "skill_dir": "<abs>", "start_commit": "<S>", "branch": "<loop_branch>", "doc_lang": "<チャットの言語>",
 "limits": {"max_sendbacks": null, "max_generations": 3, "pursuit": false, "cleanup": false,
            "strict_docs": false},
 "coding_args": "<パススルーのオプション、または空文字列>", "rounds_args": "<同上>",
 "position": {"generation": 1, "cycle": 2, "step": "review"},
 "generations": [
   {"generation": 1, "work_branch": "...-g1", "changed_lines": 812, "sendback_limit": 3,
    "sendbacks": 1, "unresolved_divergence": false,
    "cycles": [
      {"cycle": 1, "handoff": null, "review_base": "...-tp/g1c1-coding-start",
       "coding": {"started": true, "skill_dir": "<abs>", "result_path": "...",
                  "committed": true, "qa_passed": true, "prompt_test_passed": true,
                  "restored_from": [], "fixme_count": 0},
       "review": {"started": true, "skill_dir": "<abs>", "result_path": "...",
                  "end_reason": "divergence", "rounds": 3}}],
    "postmortem": {"md_path": "...", "json_path": "...", "verdict": "redo",
                   "basis": "residual", "adopted_generation": null,
                   "summary_line": "...", "fallback": null}}],
 "turning_points": [{"name": "...", "commit": "<sha>", "kind": "coding-start",
                     "generation": 1, "cycle": 1}],
 "adopted_generation": null,
 "cleanup": null,
 "warnings": [{"generation": 1, "cycle": 1, "source": "coding", "message": "..."}],
 "end": null}
```

- トップレベルの `skill_dir`: このスキルのベースディレクトリ。このスキルの起動時に Skill ツールが示したもの。
- `position.step`: `init`、`coding`、`review`、`sendback`、`postmortem`、`finish` のいずれか。
- `limits.max_sendbacks`: `--max-sendbacks` の値。指定がなければ null。
- `changed_lines` / `sendback_limit`: § 差し戻しの上限 が書く。それまでは null。
- `coding` / `review`: `started` と `skill_dir` は起動時に、ほかのフィールドは結果ファイルから書く。
- `review_base`: そのサイクルの `/creview:rounds` が `--base` に取る TP の名前。差し戻しの新しいサイクルでは、ステップ 4 の手順 2 が書くまで null。
- `turning_points[].kind`: TP-A は `coding-start`、TP-B は `coding-done`、TP-R は `review-base`。
- `postmortem.fallback`: ステップ 5 が自身の判定で代替した場合はその理由、それ以外は null。
- `cleanup`: `--cleanup` が OFF のとき、および § 積み直し に入るまでは null。それ以降は `{"head": "<H>", "plan_path": "<abs>", "launches": 1, "commit": "<sha>", "count": 3, "skipped": null, "fallback": null}`:
  - `head` と `plan_path`: § 積み直し に入るときに書く。
  - `launches`: 計画者の起動回数。再開でやり直した起動も数え、記録のためだけに持つ。
  - `commit` / `count`: `build` が作ったコミット列の先頭とコミット数。`build` が成功するまでは null。
  - `skipped`: S と H のツリーが同じとき `"no-change"`、それ以外は null。
  - `fallback`: § 積み直し がフォールバックした場合はその理由（`{doc_lang}`）、それ以外は null。
- `end`: ステップ 6 で書く。`{"kind": "normal"|"error", "step": "<止まったステップ>", "error": "<文字列>"|null, "output_branch": "<名前>"|null}`。
- `warnings`: 短い警告文だけを書く。`coding-result.jsonl` からは、未通過の QA（環境起因かどうかを添える）、解釈テストが未通過または未テストとしたファイル、拒否された復元エントリ（`restore_refused`）、チーム再編成のフォールバック、設計が挙げるドキュメントに writer の不在でドキュメントセルが回らなかったこと（`docs_unwritten`）、null でない `commit_warning`、`doc_departures` の各エントリ（writer が報告した、コードの設計やタスクからの乖離）。`rounds-result.jsonl` からは、その `workflow_warnings` と `prompt_warnings`。あなた自身のものとしては、発散調査レポートの欠落、g{g}c1 の TP-A へのレビュー基点のフォールバック（ステップ 4 の手順 2）、ポストモーテムの代替判定、積み直しのフォールバック、成果物ブランチの作成失敗。`source` は `coding`、`review`、`sendback`、`postmortem`、`cleanup`、`finish` のいずれか。

コンテキストから自分の位置が分からない場合は、このファイルと、そのトップレベルの `skill_dir` にある `SKILL.md` を Read する。Read した `SKILL.md` の `CLAUDE_PLUGIN_ROOT` のプレースホルダーは展開されないまま残る: Read した元の `skill_dir` の 2 階層上のディレクトリとみなす。このスキルでも内側スキルでも同じとする。`position` から続ける:

- ファイルが記録している副作用は繰り返さない。
- 作成しようとする作業ブランチ、TP、成果物ブランチが、指すべきコミットに既にある場合は、作成せずに記録だけをする。成果物ブランチが指すべきコミットは、`cleanup.commit` が記録されていればそれ、そうでなければ採用世代の作業ブランチの先頭である。作業ブランチや TP が別のコミットを指している場合は、エラー終了とする。成果物ブランチが別のコミットを指している場合は、ステップ 6 の手順 3 の作成の失敗として扱う。
- `position.step` が `coding` か `review` で、そのサイクルの `started` が true の場合:
  - `skill_dir` が記録されていなければ、内側スキルは最初の手順に入っていない: 起動し直す。
  - そのサイクルの結果ファイルがあれば、内側スキルは終わっている: そのステップの結果ファイルの扱いから続ける。
  - 結果ファイルがなく、内側スキルが終わったこと（完了報告、または途中での終了）がコンテキストにあれば、結果ファイルがない異常終了として扱う。
  - それ以外では、内側スキルはこのセッションでまだ実行中である: 起動し直さず、そのリーダーとして続ける。その指示がコンテキストにない場合は `{skill_dir}/SKILL.md` を Read する。
- `position.step` が `sendback` なら、ステップ 4 の手順 1 は済んでいる: 手順 2 から続ける。そのサイクルの `review_base` が null でなければ、手順 3 から続ける。
- その世代の `postmortem` に判定が記録されていれば、その判定でステップ 5 の手順 5 から続ける。申し送りの書き込みと、判定が記録されていないポストモーテムの起動は、出力を上書きするだけである: やり直す。

## 差し戻しの上限

各世代の差し戻しの上限は、その世代の最初のサイクルの TP-B を記録した時点（ステップ 2 の手順 5）で決まる。L を、`git diff --shortstat {S} {TP-B}` が出力する挿入行数と削除行数の和とし、何も出力しなければ 0 とする。上限は、`--max-sendbacks` の指定があればその値、なければ `min(9, 2 + floor(L / 500))` とする。L をその世代の `changed_lines` に、上限をその `sendback_limit` に、1 回の書き込みで記録する。

## 申し送り

申し送りは `{doc_lang}` の Markdown で、次の節をこの順に持ち、見出しは `{doc_lang}` で書く: サイクル `g{g}c{c}` を示す表題、種別（差し戻しまたはグランドリセット）と起点、やり直す理由、方針、維持すること、避けること、戻り先の候補、参照資料（読み取り専用）。

差し戻しの申し送りはあなたが書く。本文を Read せずに書ける内容に限る:

- 起点: 作業ブランチとその先頭のコミット。タスクはこのブランチに実装済みであり、発散の源泉を取り除く変更を設計・実装する。
- やり直す理由と方針: 発散調査レポートのパス、サイクルの `review_base`（名前とコミット）、および各 `D-n` の Source とその推奨の Fix proposal に従うという指示。推奨案は `/creview:rounds` 向けに書かれているので、次のように読み替えるよう添える: 推奨案が担当指摘や修正サブエージェントを挙げていても、推奨案が記述するコードやプロンプトの変更内容を採る。推奨案が指摘を Won't Fix とする箇所や、判断をユーザーに委ねる箇所は、設計で判断し、受容する範囲とその前提を、それらが制約するコードや文と同じファイルに、そのファイルの規律が残す形（AI 向けプロンプトでは判断材料の WHY）で書く。トリアージの判断は後のレビューに引き継がれず、後の差し戻しではレビューの基点がこのサイクルの変更より後に進みうるからである。`limits.strict_docs` が false のときは、レポートがドキュメントの発散と示す `D-n` を差し戻しの対象から外すと添える: その Fix proposal は、レビューが停止したラウンドで適用済みである。
- 維持すること: 発散に関わらない既存の実装とレビューでの修正。世代 2 以降では、参照資料にあるポストモーテムの申し送りの方針も維持する。世代 2 以降では、この方針とその申し送りが避けるとしたことが、それらを知らずに書かれたレポートの Fix proposal より優先すると添える: 源泉はそれらに沿う変更だけで除き、そうした変更で除けない源泉は、それらから外れずには除けないことを設計に明記して世代のポストモーテムに委ねる。
- 避けること: レポートが源泉として挙げた形を再び持ち込むこと。世代 2 以降では、ポストモーテムの申し送りが避けるとしたことも避ける。
- 戻り先の候補: この世代でこれまでに作ったすべての TP を、名前、コミット、その時点で保持する内容とともに挙げる。g{g}c1 の TP-A は開始コミットで、実装前である。g{g}c{k} の TP-B は、サイクル k の `/cdev:coding` の後で、そのレビュー修正の前である。k > 1 の g{g}c{k} の TP-A は、サイクル k-1 のレビューの後のコードである。g{g}c{k} の TP-R は、サイクル k-1 のレビューが停止したラウンドの一つ前のラウンドの開始時点のコードで、サイクル k のレビューの基点である。現在の先頭に積むことが既定であること、戻す場合は TP の内容をファイルに復元して前方へコミットし（コミットは `/cdev:coding` が行う）、履歴は書き換えないことを併記する。サイクルの `review_base` の時点の内容に戻した行は、復元でも編集でも、次のレビューが読む差分に現れないことも併記する。
- 参照資料: 発散調査レポート、世代 2 以降ではポストモーテムの申し送り（状態ファイルにある、その世代の最初のサイクルの `handoff`）、この世代の各サイクルの設計ドキュメント（`coding-result.jsonl` の `design_paths`）、レビュードキュメント（`rounds-result.jsonl` の `doc_paths`）、最終レポート（`rounds-result.jsonl` の `final_report_path`）。結果ファイルからはこれらのパスだけを Read する。

## 積み直し

採用世代 a（状態ファイルの `adopted_generation`）の変更を、計画者のサブエージェントが書く計画に従って S から積み直し、そのコミット列の先頭 C を得る。

状態ファイルの `cleanup` に `commit`、`skipped`、`fallback` のいずれかが記録されていれば、それが示すコミットを成果物のコミットとしてステップ 6 の手順 3 へ進む: `commit` ならそのコミット、`skipped` か `fallback` なら記録された `head`。それ以外では手順 1 から行い、`head` が記録されていればそれを H とする: 結果が記録されていない起動と `build` は、どの ref も変えていない。

1. H を `git rev-parse {loop_branch}-g{a}` で得て、`cleanup` に `head` と `plan_path`（`{loop_dir}/cleanup/plan.jsonl`）を記録する。
2. `git rev-parse` で比べて S と H のツリーが同じなら、`skipped` を `"no-change"` と記録し、H を成果物のコミットとしてステップ 6 の手順 3 へ進む。
3. `{loop_dir}/cleanup/` を作成し、`Agent(subagent_type="general-purpose", prompt=...)` で計画者をフォアグラウンドで起動する。起動のたびに `launches` を 1 増やして記録する。`{rejection}` は、最初の起動では `(none)` とする。

   ```
   最初の行動として `${CLAUDE_PLUGIN_ROOT}/skills/loop/templates/cleanup.md` を必ず Read する。Read 完了前に他の判断・行動・ツール呼び出しを行わない。Read 後はその指示に従う。

   変数（テンプレート中の {{...}} placeholder を置換）:
   - plugin_root: ${CLAUDE_PLUGIN_ROOT}
   - main_root: (none)
   - target_dir: {start_root}
   - task: {task}
   - state_path: {loop_dir}/state.jsonl
   - adopted_generation: {a}
   - start_commit: {S}
   - head_commit: {H}
   - doc_lang: {doc_lang}
   - plan_path: {loop_dir}/cleanup/plan.jsonl
   - rejection: {rejection}

   戻り値に template_id（テンプレートの frontmatter から Read）を含める。
   ```

4. 戻り値の `template_id` が `64157739-d562-4866-b6fb-0691183710ac` であり、あなた自身が実行した `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py check --base {S} --head {H} --plan {loop_dir}/cleanup/plan.jsonl` が終了コード 0 で `ok` が true の場合に、計画を受理する。
5. 受理しない場合:
   - `check` が 0 以外で終了し、出力に `errors` がない: git の失敗など、計画者には直せない失敗である。再起動せずにフォールバックする。
   - それ以外で、この § 積み直し の実行での最初の起動の後: `template_id` の不一致と `check` の `errors` のうち起きたものを `{rejection}` に書いて、もう 1 度だけ起動する（手順 3）。
   - それ以外: フォールバックする。
6. 受理したら、`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/commit-plan.py build --base {S} --head {H} --plan {loop_dir}/cleanup/plan.jsonl` を実行する。終了コード 0 なら、出力の `commit` と `count` を記録し、その `commit` を成果物のコミットとしてステップ 6 の手順 3 へ進む。0 以外ならフォールバックする。
7. フォールバックでは、理由を `{doc_lang}` で `cleanup.fallback` と `warnings`（`source` は `cleanup`）に記録し、H を成果物のコミットとしてステップ 6 の手順 3 へ進む。通常終了のままとする。

計画者の戻り値で判定に使うのは `template_id` だけとする。`commit-plan.py` の出力から保持するのは、`check` の `errors` と `error`、`build` の `commit`・`count`・`error` と `commits` の件名だけとする。

## ステップ 1 — 初期化

1. `git rev-parse --show-prefix` の出力が空でない場合は、スキルにはリポジトリルートでの起動が必要である旨のエラーを表示してスキルを終了する。そうでなければ `${CLAUDE_PLUGIN_ROOT}/rules/scratch-root.md` に従う。その `plugin_root` 変数は `${CLAUDE_PLUGIN_ROOT}` とする。この実行はワークツリーを作る。
2. オプションを解析して検証し（§ オプション）、§ 動作要件 を確かめる。
3. `{timestamp}`（`YYYYMMDD-HHMMSS`）、`{doc_lang}`（チャットの言語）、`{loop_branch}`、`{loop_dir}` を確定する。
4. 次の場合はエラーを表示して終了する:
   - `git check-ref-format --branch {loop_branch}` が失敗する。
   - `git branch --list` が、`{loop_branch}`、`{loop_branch}/*`、`{loop_branch}-g*`、`{loop_branch}-tp`、`{loop_branch}-tp/*` のいずれかに当たるブランチを示す。`{loop_branch}/*` のブランチは `refs/heads/{loop_branch}` と共存できず、成果物ブランチを作れなくなる。
   - `git branch --list` が、`{loop_branch}` をその `/` のいずれかの手前で切った名前のブランチ（`a/b` に対する `a` など）を示す: git は両者を共存させられず、作業ブランチを作れない。
   - `{loop_dir}` が既にあり、空でない: 以前の実行が残した結果ファイルを、結果を書かずに終わった内側スキルの結果として誤読する。
5. `${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh --dry '{scratch_root}/.claude/tmp/cdev-loop-{timestamp}'` を実行する。シンボリックリンクの `.claude` または `.claude/tmp` はこれで拒否される。非ゼロ終了した場合はそのエラーを表示してスキルを終了する。`{loop_dir}` ではなくこのパスを渡す: del-tmp.sh は `.claude/tmp/` の外のパスを拒否する。その後 `mkdir -p` で `{loop_dir}` を作成する。
6. 開始コミット S を `git rev-parse HEAD` で記録する。`git status --porcelain` が何かを出力する場合は、未コミットの変更は S に含まれず、実行の対象外である旨をコンソールに示す。
7. `skill_dir` を記録し、`position` を g = 1、c = 1、`init` として `state.jsonl` を初期化し、ステップ 2 へ進む。

`{start_root}` のソースも、メイン作業ツリーのソースも変更しない。フェーズの合間は `{start_root}` にいる。

## ステップ 2 — コーディングフェーズ

1. `position` を `coding` にする。コンソール: `## Loop g{g}c{c} — Coding`。
2. c = 1 の場合は作業ブランチを S に作成し、その世代の項目を最初のサイクルとともに記録する。そのサイクルの `handoff` は、g1 では null、それ以降は直前のポストモーテムの申し送りのパスとし、`review_base` は g{g}c1 の TP-A の名前とする。
3. TP-A を作成する: c = 1 の場合は S に、それ以外は作業ブランチの先頭に作る。コミットとともに記録する。
4. `{loop_dir}/g{g}c{c}/` を作成し、次の引数で `cdev:coding` を実行する（§ 内側スキルの実行）。g1c1 以外のすべてのサイクルで `--handoff` を加える:

   ```
   cdev:coding --worktree={loop_branch}-g{g} --output {loop_dir}/g{g}c{c}/design --result {loop_dir}/g{g}c{c}/coding-result.jsonl --team-tag g{g}c{c}-{hhmmss} --commit-always [--handoff {loop_dir}/g{g}c{c}/handoff.md] [{coding_args}] {task}
   ```

5. 戻ったら `coding-result.jsonl` を Read する。
   - ファイルがない、または有効な JSON でない、`aborted` が null でない、`kept_worktree` が null でない、のいずれかであれば、コーディングフェーズは異常終了している: エラー終了とする（ステップ 6）。
   - それ以外では、その結果と警告を記録し（§ 状態ファイル）、作業ブランチの先頭に TP-B を作成して記録する。c = 1 の場合は、その世代の差し戻しの上限を決める（§ 差し戻しの上限）。ステップ 3 へ進む。QA や解釈テストが未通過でも進む。

## ステップ 3 — レビューフェーズ

1. `position` を `review` にする。コンソール: `## Loop g{g}c{c} — Review`。
2. 次の引数で `creview:rounds` を実行する。`{loop_review_base}` はそのサイクルの `review_base` とする。

   ```
   creview:rounds {loop_dir}/g{g}c{c}/review --worktree={loop_branch}-g{g} --incremental --base {loop_review_base} --on-divergence stop --result {loop_dir}/g{g}c{c}/rounds-result.jsonl [{rounds_args}]
   ```

3. 戻ったら `rounds-result.jsonl` を Read し、その結果と警告を記録する。
4. その内容で進み先を決める:
   - ファイルがない、または読めない、`error` が null でない、`kept_worktree` が null でない、`end_reason` が `converged`、`max-rounds`、`divergence` のいずれでもない: エラー終了とする（ステップ 6）。
   - `converged` または `max-rounds`: ステップ 5 へ進む。
   - `divergence` で、`divergence_report_path` が null か、ファイルを指していない: 警告を記録し、その世代の `unresolved_divergence` を true にしてステップ 5 へ進む。
   - `divergence` で、その世代の `sendbacks` がその `sendback_limit` 未満: ステップ 4 へ進む。
   - それ以外の `divergence`: `unresolved_divergence` を true にしてステップ 5 へ進む。

## ステップ 4 — 差し戻し

1. c とその世代の `sendbacks` を 1 増やし、新しいサイクルの項目と、`sendback` にした `position` とともに、1 回の書き込みで記録する。コンソール: `## Loop g{g}c{c} — Send-back`。
2. サイクルのレビューの基点を決める。R は `{loop_dir}/g{g}c{c-1}/rounds-result.jsonl` の `round_start_revs` の末尾から 2 番目の要素であり、そのレビューが停止したラウンドの一つ前のラウンドの開始コミットである。`round_start_revs` が 2 要素以上の配列で、`git rev-parse --verify --quiet "{R}^{commit}"` が終了コード 0 で終わる場合（置き換えるのは `{R}` だけ）は、R に TP-R を作成し、それを `turning_points` に、その名前をサイクルの `review_base` に、1 回の書き込みで記録する。それ以外では、g{g}c1 の TP-A の名前を `review_base` に、`source` を `sendback` とする警告を `warnings` に、1 回の書き込みで記録する。このサイクルの `/cdev:coding` がその後に何をしても、この `review_base` は変えない: その基点の時点の内容に戻した行はその基点からの差分に現れないが、これはレビューを R より後の変更に縮める代償として受け入れる。
3. 差し戻しの申し送り（§ 申し送り）を `{loop_dir}/g{g}c{c}/handoff.md` に書き、そのパスをサイクルの `handoff` に記録して、ステップ 2 へ戻る。

## ステップ 5 — ポストモーテムとグランドリセット

1. `position` を `postmortem` にする。コンソール: `## Loop g{g} — Post-mortem`。
2. `Agent(subagent_type="general-purpose", prompt=...)` でポストモーテムをフォアグラウンドで起動する。`{handoff_path}` は、g が `--max-generations` 未満であれば `{loop_dir}/g{g+1}c1/handoff.md`、それ以外は `(none)` とする。

   ```
   最初の行動として `${CLAUDE_PLUGIN_ROOT}/skills/loop/templates/postmortem.md` を必ず Read する。Read 完了前に他の判断・行動・ツール呼び出しを行わない。Read 後はその指示に従う。

   変数（テンプレート中の {{...}} placeholder を置換）:
   - plugin_root: ${CLAUDE_PLUGIN_ROOT}
   - main_root: (none)
   - target_dir: {start_root}
   - task: {task}
   - state_path: {loop_dir}/state.jsonl
   - generation: {g}
   - remaining_generations: {--max-generations から g を引いた値}
   - pursuit: {--pursuit 指定時は true、それ以外は false}
   - doc_lang: {doc_lang}
   - postmortem_md_path: {loop_dir}/g{g}/postmortem.md
   - postmortem_json_path: {loop_dir}/g{g}/postmortem.jsonl
   - handoff_path: {handoff_path}

   戻り値に template_id（テンプレートの frontmatter から Read）を含める。
   ```

3. 戻り値の `template_id` が `158ca65c-c8f4-4d8f-bb6d-ce62fd015be1` であり、`postmortem.jsonl` がテンプレートの書式の有効な JSON で、次を満たす場合に、結果を受け入れる:
   - `verdict` が `finish`: `adopted_generation` が 1 から g までの整数である。
   - `verdict` が `redo`: `basis` が `residual`、または `--pursuit` 指定時は `improvement` でもよい。さらに `{handoff_path}` が `(none)` でなければ、`handoff_path` がそれと一致し、既存のファイルを指す。

   それ以外では、もう 1 度だけ起動する。2 度目の結果も受け入れられない場合は、判定を finish、採用世代を g として代替し、その理由を `postmortem.fallback` と `warnings` に記録する。`postmortem.md` と申し送りは Read しない。
4. 判定をその世代の `postmortem` に記録する。
5. `redo` で g が `--max-generations` 未満なら、グランドリセットとする: g を 1 増やし、c = 1 として、ステップ 2 へ戻る。新しい作業ブランチとその TP-A はステップ 2 が S に作る。それ以外では、`adopted_generation` を判定の採用世代（`redo` の場合は g）とし、通常終了としてステップ 6 へ進む。

## ステップ 6 — 終了処理

1. `position` を `finish` にする。コンソール: `## Loop — Finish`。
2. 通常終了では、成果物のコミットを決める: `--cleanup`（`limits.cleanup`）なら § 積み直し を行ってその結果とし、それ以外では採用世代の作業ブランチの先頭とする。エラー終了では決めない。
3. 通常終了では、成果物のコミットに成果物ブランチ `{loop_branch}` を作成する。失敗した場合も通常終了のままとする: そのエラーを `end`（`output_branch` は null）と `warnings` に記録し、成果物の在りかを報告する: 積み直していなければ、採用世代の作業ブランチが同じコミットを持つこと。積み直していれば、C の SHA と、それが作業ブランチと同じツリーで異なる履歴を持つこと。エラー終了では成果物ブランチを作成しない。
4. `end` を記録し、`{loop_dir}/loop-summary.md` を `{doc_lang}` で、`${CLAUDE_PLUGIN_ROOT}/rules/document.md` に従って書く。内容は次のとおり:
   - 各世代と各サイクルの終了理由。エラー終了では、止まったステップとエラー。
   - 差し戻しと各世代の `sendback_limit` および `changed_lines`、各ポストモーテムの判定（`summary_line`、redo では `basis`）、採用世代。
   - `--cleanup` での通常終了では、積み直しの結果（コミット数と各件名、またはスキップかフォールバックの理由）、元の履歴が採用世代の作業ブランチに残ること、中間コミットのビルドとテストは検証していないこと。件名は `build` の出力から、それがコンテキストにない場合は S から `cleanup.commit` までのコミットの `git log` から得る。
   - TP の一覧と、それらをまとめて削除するためにユーザーが実行するコマンド: `git for-each-ref --format='%(refname:short)' 'refs/heads/{loop_branch}-tp/' | xargs git branch -D`。
   - 警告と、残ったワークツリー。
5. コンソールに報告する。通常終了では、成果物ブランチ、`loop-summary.md` のパス、世代数・サイクル数・差し戻し回数と各世代の判定、`--cleanup` では積み直したコミット数、またはスキップかフォールバック。エラー終了では、止まったステップ、エラー、最後の作業ブランチ、`loop-summary.md` のパス。push と pull request の作成は行わない。

## 停止条件

次の場合に限り、自動の続行をやめ、ステップ 6 でエラー終了とする:

- ステップ 1 の前提を満たさない。この場合はステップ 1 で終了し、`loop-summary.md` は書かない。
- `/cdev:coding` が異常終了した（ステップ 2）。
- `/creview:rounds` がエラーで終わった（ステップ 3）。
- 結果ファイルが残ったワークツリーを示す。そのブランチを次のフェーズがチェックアウトできない。
- 作業ブランチか TP を作成できない、または作業ディレクトリを `{start_root}` に戻せない。
- `state.jsonl` を書けない、または検証に通るよう直せない。§ 状態ファイル の指示どおりに終了する。

それ以外は、ユーザーに尋ねずに自分で判断して続ける。エラー終了でも、それまでに作った TP と作業ブランチはすべて残す。
