---
name: rounds
description: レビュー・トリアージ・対応・検証を複数ラウンド自動で繰り返し、対応すべき指摘がなくなるまで反復する
allowed-tools: Agent, ExitWorktree, Read, Write, Glob, Grep, Bash(cd:*), Bash(grep:*), Bash(ls:*), Bash(find:*), Bash(git branch:*), Bash(git rev-parse:*), Bash(mkdir:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/check-jsonl.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/worktree.sh:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/lib/scratch-guard.py --main-root)
---

# レビューラウンド自動実行

あなたは**レビューラウンドオーケストレーター**として、`/creview:start` → `/creview:triage` → `/creview:respond` → `/creview:resolve` に相当するフローを複数ラウンド自動で繰り返し、重要な問題を網羅的に発見して修正する。各フェーズはフェーズリーダーサブエージェントが実行し、あなたはラウンドループの制御と各フェーズの戻り値の集約を担う。詳細な責務分担は「サブエージェント利用ルール」を参照。

## 入力

ユーザーはオプションで出力ベースパスを指定できる。引数が `$ARGUMENTS` の場合、出力ベースパス（およびオプション）として解釈する。出力ベースパスが指定されない場合は、`{scratch_root}/.claude/tmp/` をデフォルトとして使用する。

## オプション

- `--confirm`（デフォルト OFF）— トリアージ・見積がレビュードキュメントに永続化された後（ステップ 2.2）、修正フェーズ（ステップ 2.3）の前に、見積サマリをユーザーに提示して続行の指示を待つ。
- `--confirm-round`（デフォルト OFF）— 次ラウンドを開始する前にユーザーの続行の指示を待つ。
- `--commit`（デフォルト OFF）— 各指摘の修正後に git commit を行う（respond フェーズにそのまま渡す）。
- `--incremental`（デフォルト OFF）— Round 2 以降、ブランチ全体の差分ではなく、前ラウンド開始時点から今ラウンド開始時点までに追加されたコミット — 前ラウンドの修正コミット — のみをレビューする。有効にすると `--commit` も有効になる — コミットされない修正は以降のどのラウンドのコミット範囲にも入らないため。
- `--adr`（デフォルト OFF）— 設計判断の ADR ファイルを各ラウンドのレビュードキュメントの隣に新規作成することを許可する（triage / respond フェーズにそのまま渡す）。レビュードキュメントから参照されている ADR の読み込み・更新は、このフラグに寄らず修正時に実行される。
- `--max-rounds N`（デフォルト 10、範囲 1〜20）— 外側ループの最大ラウンド数を変更する。
- `--base {branch}`（デフォルト `main` または `master`）— ベースブランチを指定する（review フェーズに渡される）。`--incremental` は Round 2 以降これを上書きする。
- `--adversarial`（デフォルト OFF）— review フェーズを敵対的モードで実行する（review フェーズにそのまま渡す）。
- `--strict-docs`（デフォルト OFF）— ラウンドループの判断で、人向けテキスト（`${CLAUDE_PLUGIN_ROOT}/rules/sub-agent.md` § 人向けテキスト: ドキュメントファイルと人向けコメント）をコードと同じに扱う（review フェーズにそのまま渡す）。指定しない場合、修正が人向けテキストだけを変更したラウンドでラウンドループを終える（2.6）。
- `--worktree[=branch]`（デフォルト OFF）— 全ラウンドを `branch` 上の別の git ワークツリーで実行する（§ ワークツリー）。`=branch` を省略すると、現在の HEAD から新しいブランチ `creview-rounds-{YYYYMMDD-HHMMSS}`（開始時刻）を作成する。`--commit` を有効にする。
- `--on-divergence {ask|stop}`（デフォルト `ask`）— ステップ 2.2 の発散パターン検出ゲートが発散を検出したときの扱い。`ask`: 発散調査レポートを提示してユーザーの続行の指示を待つ。`stop`: 何も提示せずラウンドループを止める（ステップ 2.2 手順 8）。ただし `--strict-docs` を指定しない場合、ドキュメントの発散はそのラウンドで修正する（ステップ 2.2 手順 4.3）。
- `--result {path}`（デフォルトなし）— 実行の終わりに結果ファイル（§ 結果ファイル）を書く。

## ワークツリー（`--worktree`）

`--worktree` 指定時、修正とコミットは別の git ワークツリー内でのみ行い、`{start_root}` のソースにもメイン作業ツリーのソースにも触れない。実行が使う `.claude/`（レビュードキュメント、各フェーズの作業用ディレクトリ、プロジェクトの agents / rules）は `{main_root}` のものとする。

セットアップ:

1. `${CLAUDE_PLUGIN_ROOT}/scripts/worktree.sh create {branch}` を実行する（`{branch}`: オプションの値またはそのデフォルト）。出力される `main_root=` / `worktree_path=` / `branch=` の各行を 3 つとも保持する。非ゼロ終了した場合はそのエラーを表示してスキルを終了する。
2. Bash の `cd {worktree_path}` でセッションをワークツリーへ移す。以降に起動するサブエージェントはそこで作業する。続けて別の Bash 呼び出しで `git rev-parse --show-toplevel` が `{worktree_path}` を出力することを確認し、出力しない場合は作業ディレクトリが持続していないので、ティアダウンを実行して終了する。ティアダウンまでは、下記の作業ディレクトリの確認が行うものを除き、ほかに素の `cd` を実行しない: 素の `cd` はセッション全体と以降に起動するサブエージェントの作業ディレクトリを動かす。別のディレクトリにはコマンド自身のオプション（例: `git -C dir`）かサブシェルで到達する。`rules/scratch-root.md` の `ExitWorktree` を除き、`EnterWorktree` / `ExitWorktree` は使わない: その隔離はワークツリー外（メイン作業ツリーの `.claude/tmp/` を含む）への Write / Edit を拒否する。

作業ディレクトリの確認 — 中断の後に再開したセッションは開始時のディレクトリに戻っていることがあり、その場合、以降のすべてがエラーなしに誤ったツリーで動く。セットアップの後からティアダウンまで、中断の後にターンが再開するたび（ユーザーのメッセージ、サブエージェントの報告、または完了通知）、サブエージェントを起動するか、結果が作業ディレクトリに依存するコマンドを実行する前に、`git rev-parse --show-toplevel` が `{worktree_path}` を出力することを確認する。出力しない場合は `cd {worktree_path}` を実行し、別の Bash 呼び出しで再度確認する。それでも出力しない場合は、ユーザーの指示にかかわらず以降の作業を行わない: トリアージフェーズの `{tmp_dir}`（ステップ 2.2 手順 6）をまだ保持していれば削除し、`{end_reason}` を `error` にし、ステップ 3 を飛ばしてステップ 4 へ進む。

パスの基点: `--worktree` の有無によらず、`${CLAUDE_PLUGIN_ROOT}/rules/scratch-root.md` が `{start_root}` と `{scratch_root}`、および各パスの基点を確定する: 出力ベースパスと `--result` は同ルールの出力先である。`--worktree` を指定しない場合、`{main_root}` は `(該当なし)` とする。セッションがリンクワークツリーで始まった場合も同じである: この実行が作ったツリーではない。

ティアダウン — セットアップ後のあらゆる終了経路で、稼働中のサブエージェントがなくなってから実行する:

1. Bash の `cd '{start_root}'` でセッションを戻す。
2. `${CLAUDE_PLUGIN_ROOT}/scripts/worktree.sh remove {worktree_path}` を実行する。未コミットの変更があるワークツリーは残して非ゼロ終了するので、その場合はそのワークツリーのパスを報告する。

## 終了理由

実行の終わり方 `{end_reason}` を、次のいずれかとして保持する:

- `converged` — 2.6 が条件 2 を満たさないと判定した。または、前ラウンドがコミットを残していないため、ステップ 2.1 手順 3 がラウンドループを終了した。
- `max-rounds` — 最終ラウンドが次のラウンドに進む条件を満たし、ラウンドカウンターが `--max-rounds` を超えた。
- `divergence` — `--on-divergence stop` で、ステップ 2.2 手順 8 が発散によりラウンドループを止めた。または、混在の発散のラウンド（ステップ 2.2 手順 4.3）の後で 2.6 がラウンドループを終えた。
- `user-stop` — ステップ 2.2 手順 5、または 2.6 の `--confirm-round` の待機で、ユーザーがループの停止を指示した。
- `error` — フェーズの `error` で実行を終えた（ステップ 2 冒頭。§ フェーズサブエージェントの起動 がそれとして扱うものを含む）。§ ワークツリー の作業ディレクトリの確認が失敗した。または、ステップ 1 の手順 3 より後でスキルが終了した。

## 結果ファイル（`--result`）

`--result` 指定時、ステップ 1 手順 3 を通過した実行は `{result_path}` に結果ファイルを残す: ステップ 4 で書き、ステップ 1 の手順 3 より後でスキルが終了する場合は終了の前に、ティアダウンを実行するならその後に書く。1 つの JSON オブジェクトを 1 行で Write で書く（既存のファイルは置き換える）。`{result_path}` が既にある場合は先に Read する: Write は、このセッションで Read していないファイルの置き換えを拒否する。`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/check-jsonl.py {result_path}` で検証する。エラーなら修正して、もう 1 度だけ検証する。書き込みが失敗するか、その 2 度目の検証も失敗した場合を、書き出しの失敗とする。そのとき `{result_path}` にあるもの（以前の実行のファイル、または不正なファイル）は、この実行の結果ではない: そのまま残し、失敗とともにその旨を完了報告に述べる。書き出しに失敗しても、`{end_reason}` と完了報告は、失敗した旨を加える以外に変えない。

```json
{"end_reason": "converged", "rounds": 3,
 "round_start_revs": ["<sha>", "<sha>", "<sha>"],
 "final_report_path": "...", "divergence_report_path": null,
 "doc_paths": ["...", "...", "..."],
 "workflow_warnings": [{"round": 2, "warning": "..."}],
 "prompt_warnings": [{"round": 2, "source": "Step 5.2 attempt 1", "warning": "..."}],
 "error": null, "kept_worktree": null}
```

- `end_reason`: `{end_reason}`。
- `rounds`: レビューフェーズを起動したラウンドの数。ステップ 1 でスキルが終了した場合は 0。
- `round_start_revs`: それらの各ラウンドの `{this_round_rev}`（完全なハッシュ）をラウンド順に並べたもの。
- `final_report_path`: ステップ 3 の `report_path`。ステップ 3 がレポートを作らなかった場合は null。
- `divergence_report_path`: `{divergence_report_path}`（ステップ 2.2 手順 4.2。`--on-divergence` の値に寄らない）。レポートを保持していない場合は null。
- `doc_paths`: レビューフェーズが返した非 null の `doc_path` すべてをラウンド順に並べたもの。
- `workflow_warnings` / `prompt_warnings`: 2.3 / 2.5 で各ラウンドの記録用に保持した（中断したラウンドの分を含む）`workflow_warning` ごとの `{round, warning}` と、`prompt_warning` ごとの `{round, source, warning}`。ない場合は `[]`。
- `error`: `{end_reason}` が `error` でなければ null。`error` なら `{round, phase, message}`。`round` は実行が止まったラウンドで、`final-report` では最終ラウンド、`worktree` ではレビューフェーズを起動した最後のラウンド（1 つもなければ null）、`init` では null。`phase` は、フェーズの error（ステップ 2.5 での再実行を含む）では `review`、`triage`、`respond`、`resolve` のいずれか、ステップ 2.2 の検出・調査サブエージェントでは `divergence`、ステップ 3 のサブエージェントでは `final-report`、作業ディレクトリの確認（§ ワークツリー）の失敗では `worktree`、ステップ 1 での終了では `init`。`message` は返された `error`、または表示したエラー。`worktree` では、期待した `{worktree_path}` と確認が出力したもの。
- `kept_worktree`: ティアダウンが残したワークツリーのパス。それ以外は null。

パスはすべて絶対パスで書く。

## レビュードキュメントのファイル命名

- 形式: `{base-path}/{branch-dir}/review-round{N}.md`
- ブランチ名の取得: `git branch --show-current` で現在のブランチ名を取得する。出力が空（detached HEAD）の場合は `detached` を使う。
- パスやコマンドに使う前に、名前のうち、文字と数字（非 ASCII のものを含む）、`_`、`.`、`/`、`+`、`@`、`-` 以外の文字をすべて `_` に置き換える。その結果を `{branch-name}` とする。ブランチ名はシェルがコードとして実行する文字を持ち得て、パスを引用符で囲んでも防げない。
- `{branch-name}` はディレクトリパスとして扱う — 名前全体（`/` を含む）がそのままディレクトリ階層になる。
- ディレクトリ `{base-path}/{branch-name}` が既に存在する場合は、`{branch-name}_1`、`{branch-name}_2`、... と末尾に連番を付ける（存在しない最小番号）。
  - 例: ブランチ `feat/add-replay` の初回 → `{base-path}/feat/add-replay/review-round1.md`、再実行 → `{base-path}/feat/add-replay_1/review-round1.md`
  - 例: ブランチ `fix/a$(id)` → `{base-path}/fix/a__id_/review-round1.md`
- こうして決まる名前（連番を含む）を `{branch-dir}` とする。ステップ 1 で 1 回だけ決め、この実行のすべてのファイルに使う。
- デフォルトの base-path: `{scratch_root}/.claude/tmp/`。必要に応じてディレクトリを作成する。

## レビュードキュメントの言語

レビュードキュメントはユーザーのチャット言語で記述する。

## サブエージェント利用ルール

- **共通禁止事項とワンショット起動形態（`run_in_background: false`）は `${CLAUDE_PLUGIN_ROOT}/rules/sub-agent.md` を参照**。
- **各フェーズはフェーズリーダーサブエージェント（`subagent_type="creview:review-leader"`）へ丸ごと委譲する**。フェーズ Sub は対応するスキルを起動し、そのスキルのサブエージェント群・compile ステップ・内部の再実行ループを含めて最後まで実行する。フェーズ Sub 自身がさらにサブエージェントを起動し、triage Sub がさらに反証 / 裁定 Sub を起動するため、ネスト起動の深度 3 以上が必要。
  - レビューフェーズ（ステップ 2.1） — `creview:start`
  - トリアージ&見積フェーズ（ステップ 2.2 / 2.5） — `creview:triage`
  - 対応フェーズ（ステップ 2.3 / 2.5） — `creview:respond`
  - 検証フェーズ（ステップ 2.4 / 2.5） — `creview:resolve`
- **発散パターン検出サブエージェント（ステップ 2.2）** — `subagent_type="creview:review-helper"`。指摘への修正が後のラウンドの指摘を生む連鎖と、手続きの細部が毎ラウンド指摘を呼ぶ AI 向けプロンプトファイルから、ラウンドループの発散をすべて検出する。
- **発散調査サブエージェント（ステップ 2.2）** — `subagent_type` は発散パターン検出サブエージェントが返す `investigator` とし、`{investigator}` が利用可能なエージェントでなく、`:` を含まず、`${CLAUDE_PLUGIN_ROOT}/agents/{investigator}.md` が存在する場合は `creview:{investigator}` とする。各発散の源泉を特定し、修正案を発散調査レポートに書き出す。
- **最終レポート編纂サブエージェント（ステップ 3）** — `subagent_type="creview:review-helper"`。全ラウンドのレビュードキュメントから最終レポートを生成する。
- **オーケストレーター（あなた自身）が直接担うのは以下に限定する**:
  - コンソール見出しの表示、ラウンドループ制御、フィードバック再修正ループ。
  - フェーズサブエージェントの起動と戻り値（カウンタ・パス・1 行サマリ）の集約。
  - `--confirm` / `--confirm-round` / `--on-divergence ask` での発散パターン検出ゲートのユーザー対話。フェーズ Sub はユーザーに到達できないため、続行の指示待ちはすべてフェーズ間のここで行う。
  - triage フェーズの作業用ディレクトリの削除（ステップ 2.2）。このディレクトリはフェーズ Sub より長く生存する。
  - ワークツリーのセットアップとティアダウン（§ ワークツリー）。
  - ユーザーへの最終的なサマリ提示。
  - `--result` 指定時の結果ファイルの書き出し（§ 結果ファイル）。
- **オーケストレーターはレビュー指摘や判定の本文を context に載せない**。ファイルパス・カウンタ・リビジョンハッシュのみを保持し、詳細は各フェーズ内に留める。
- 各ラウンドの指摘と判定は**レビュードキュメントのみ**を通じて次ステップ／次ラウンドに引き継ぐ。ラウンドループ自身が持ち越す値は `{prev_round_rev}` だけ。
- 起動時に `model="..."` 指定は行わない（モデルは各 agent 定義の frontmatter に従う）。

## フェーズサブエージェントの起動

各フェーズは `Agent(subagent_type="creview:review-leader", prompt=...)` で起動する:

```
最初の行動として `${CLAUDE_PLUGIN_ROOT}/skills/rounds/templates/{template}` を必ず Read する。Read 完了前に他の判断・行動・ツール呼び出しを行わない。Read 後はその指示に従う。

変数（テンプレート中の {{...}} placeholder を置換）:
- plugin_root: ${CLAUDE_PLUGIN_ROOT}
- main_root: {main_root}
- target_dir: {target_dir}
- scratch_root: {scratch_root}
- {各ステップが挙げる変数}

ラウンド固有のオーバーライド（テンプレートの指示に従った後に適用）:
- {各ステップが挙げるオーバーライド。無い場合は (該当なし)}

戻り値に template_id（テンプレートの frontmatter から Read）を含める。
```

戻り値の `template_id` が各ステップの指定 UUID と一致することを確認し、不一致の場合はフェーズ Sub を再起動する。ステップ 2.2 の発散パターン検出サブエージェント・発散調査サブエージェントとステップ 3 のサブエージェントも、同じ起動プロンプトと同じ確認に従う。`${CLAUDE_PLUGIN_ROOT}/rules/sub-agent.md` § 起動プロンプトの完全性を参照。同ルールの中止に該当した場合は、スキルを終了せず、一致しなかった `template_id` をメッセージに含むフェーズの `error`（ステップ 2 冒頭）として扱う。最終レポートは作らずにステップ 4 へ進む。

## フロー概要

```
Round 1 開始
  ├─ 2.1 review          [フェーズ Sub] creview:start   → round1.md
  ├─ 2.2 triage+estimate  [フェーズ Sub] creview:triage  → トリアージ／見積を永続化
  │     ↳ Round 2 以降: [発散パターン検出 Sub] → 発散あり: [発散調査 Sub] → divergence-round{N}.md を提示し続行の指示を待つ（--on-divergence stop: 何も提示せずラウンドループを止め、最終ステップへ。--strict-docs なしでは、発散がすべてドキュメントの発散のラウンドはそれを修正して続け、ほかの発散もあるラウンドは、調査レポートが実在すればそれを修正した後で、なければ修正せずに止まる）
  │     ↳ --confirm: 見積サマリを提示し続行の指示を待つ
  ├─ 2.3 respond / fix    [フェーズ Sub] creview:respond → status を永続化
  │     ↳ Maintain / Alternative の対象がなければスキップ
  ├─ 2.4 resolve          [フェーズ Sub] creview:resolve → verification を永続化
  │     ↳ 2.3 をスキップした場合も実行する
  ├─ 2.5 フィードバック再修正ループ（最大 3 回）→ フィードバック用オーバーライド付きで 2.2 → 2.3 → 2.4 を再実行
  └─ 2.6 ラウンド終了 → 次ラウンドに進む条件を判定
Round 2 開始（前ラウンドのレビュードキュメントは渡さない）
  └─ ...（--incremental: Round 1 が追加したコミットのみをレビュー）
最終ステップ
  └─ [最終レポート編纂 Sub] 全 round{N}.md + テンプレート → final-report.md
フェーズの error → ラウンドループを終了し、最終ステップを飛ばしてステップ 4 へ
```

## ステップ 1 — 初期化

1. オプションを解析する。
2. `git rev-parse --show-prefix` の出力が空でない（セッションがリポジトリのサブディレクトリにある）場合は、スキルにはリポジトリルートでの起動が必要である旨のエラーを表示してスキルを終了する。そうでなければ `${CLAUDE_PLUGIN_ROOT}/rules/scratch-root.md` に従う。その `plugin_root` 変数は `${CLAUDE_PLUGIN_ROOT}` とする。`--worktree` 指定時の実行はワークツリーを作る。`--result` 指定時は `{result_path}` を保持する: `--result` の値を絶対パスにしたもの（§ ワークツリー のパスの基点）。
3. `${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh --dry '{scratch_root}/.claude/tmp/creview-rounds-{YYYYMMDD-HHMMSS}'`（開始時刻）を実行する。シンボリックリンクの `.claude` または `.claude/tmp` はこれで拒否される。非ゼロ終了した場合はそのエラーを表示してスキルを終了する。出力ディレクトリではなくこのパスを渡す: del-tmp.sh は `.claude/tmp/` の外のパスを拒否する。
4. `--worktree` 指定時は § ワークツリー のセットアップを実行する。
5. すべてのサブエージェントが受け取る作業対象 `{target_dir}` を確定する: `--worktree` 指定時は `{worktree_path}`、それ以外は `{start_root}`。
6. § レビュードキュメントのファイル命名 に従って `{branch-dir}` を確定する。
7. 出力ディレクトリ `{base-path}/{branch-dir}` を作成する。
8. ラウンドカウンターを 1、`{prev_round_rev}` を `(該当なし)`、`{docs_divergence_rounds}` を空に設定する。

## ステップ 2 — ラウンドループ

ラウンドカウンターが `--max-rounds` 以下の間、以下を繰り返す。

フェーズ Sub が、ステップ 2.5 での再実行を含め、非 null の `error` を返した場合は、今ラウンドの以降のフェーズとステップを実行せず、ラウンドループを終了し、ステップ 3 を飛ばしてステップ 4 へ進む。ステップ 2.2 では、先に作業用ディレクトリを削除する（手順 6）。ステップ 2.3 では、先に戻り値の `workflow_warning` / `prompt_warning` を手順 3 に従って、ステップ 2.5 での再実行ではステップ 2.5 手順 2 に従って保持する。

### 2.1 — レビューフェーズ（start スキル）

1. コンソールに表示: `## Round {N} — Step 1: Review`
2. `git rev-parse HEAD` で今ラウンドの開始リビジョン `{this_round_rev}` を記録する。
3. 今ラウンドのレビュー対象を確定する:
   - `--incremental` が OFF、または `{prev_round_rev}` が `(該当なし)`: `{review_base}` = `--base` の値、`{review_range}` = `(該当なし)`。
   - それ以外: `{review_base}` = `{prev_round_rev}`、`{review_range}` = `{prev_round_rev}..{this_round_rev}`。両リビジョンが等しい場合は前ラウンドがコミットを残していないため、ラウンドループを終了してステップ 3 へ進む。
4. `templates/phase-review.md`（`template_id`: `3e7b1c9d-6a24-4f85-b1d7-8c2e5a9f3b64`）でフェーズ Sub を起動する。
   - 変数: `round_num`（ラウンドカウンター）、`base`（`{review_base}`）、`review_range`（`{review_range}`）、`document_path`（今ラウンドのファイルパス）、`language`（ユーザーのチャット言語）、`adversarial`（`--adversarial` の状態）、`strict_docs`（`--strict-docs` の状態）
   - オーバーライド: (該当なし)
5. 戻り値（`{doc_path, findings_total, severity_counts, error}`）のみ context に保持する。

### 2.2 — トリアージ&見積フェーズ（triage スキル）

1. コンソールに表示: `## Round {N} — Step 2: Triage & Estimate`
2. `templates/phase-triage.md`（`template_id`: `6d2a8f4c-1e93-4b57-9c8a-3f7b2d6e1a95`）でフェーズ Sub を起動する。
   - 変数: `document_path`（今ラウンドのファイルパス）、`previous_round_doc_paths`（Round 1: `(なし)`、Round N: Round 1〜N-1 の doc_path）、`adr_flag`（`--adr` の状態）
   - オーバーライド: フィードバックループ外は (該当なし)、ループ内はステップ 2.5 が挙げるもの
3. 戻り値（`{will_fix_count, wontfix_count, flipped_count, maintain_count, alternative_count, downgrade_count, summary_path, summary_line, tmp_dir, error}`）のみ context に保持する。
4. 発散パターン検出ゲート: Round 2 以降のフィードバックループ外で、`error` が null、`will_fix_count` が 1 以上、かつ `maintain_count` と `alternative_count` の合計が 1 以上の場合に実行する。
   1. 検出: `Agent(subagent_type="creview:review-helper", prompt=...)` で `templates/divergence-check.md`（`template_id`: `6570a998-e9f3-4421-af84-6911eebd7c07`）のサブエージェントを起動し、戻り値（`{divergence_count, docs_count, investigator}`）のみ context に保持する。`docs_count` が欠けている、整数でない、または `divergence_count` より大きい場合は 0 とみなす。
      - 変数: `document_path`（今ラウンドのファイルパス）、`previous_round_doc_paths`（Round 1〜N-1 の doc_path）、`output_path`（`{tmp_dir}/divergence.jsonl`）
      - オーバーライド: (該当なし)
   2. 調査: `divergence_count` が 1 以上の場合、`Agent(subagent_type="{investigator}", prompt=...)` で `templates/divergence-investigate.md`（`template_id`: `ad54f81e-81f1-43c0-acff-0941524b8a3e`）のサブエージェントを起動し、戻り値（`{report_path}`）のみを `{divergence_report_path}` として context に保持する（後のラウンドのレポートで置き換える。`--on-divergence stop` では、`report_path` を返さなかった調査はこれを null にする）。
      - 変数: `divergence_path`（`{tmp_dir}/divergence.jsonl`）、`document_path`、`previous_round_doc_paths`、`template_path`（`${CLAUDE_PLUGIN_ROOT}/skills/rounds/templates/divergence-report.md`）、`report_path`（`{base-path}/{branch-dir}/divergence-round{N}.md`）、`language`（ユーザーのチャット言語）
      - オーバーライド: (該当なし)
   3. ドキュメントの発散: `--strict-docs` を指定しない `--on-divergence stop` では、手順 4.2 が返した `report_path` が実在するファイルを指せばそれを、そうでなければ null を `{docs_report_path}` とし、`docs_count` が 1 以上で `divergence_count` と等しいドキュメントのみの発散のラウンドか、`docs_count` が 1 以上で `divergence_count` より小さく、`{docs_report_path}` が null でない混在の発散のラウンドを、ドキュメントの発散のラウンドとする。それ以外の実行では、どのラウンドもドキュメントの発散のラウンドではない。ドキュメントの発散のラウンドを、種類と `{docs_report_path}` とともに `{docs_divergence_rounds}` に加え、`{docs_report_path}` が null でなければ、その種類に応じた下記の修正方針を、`{docs_report_path}` を埋めて、今ラウンドの 2.3 と 2.4、およびステップ 2.5 での 2.2 / 2.3 / 2.4 の再実行のオーバーライドに加える。
      - ドキュメントのみの発散のラウンド: `発散の修正方針: 発散調査レポート {docs_report_path} がドキュメントの発散と示す各発散について、その推奨修正案を、案が担い手として名指しする今ラウンドの指摘を通じて適用する。各担い手は、自身の Plan が求める変更の代わりに、案がそれを担い手として名指しするファイルへの案の変更を行う。そのような発散にある今ラウンドの指摘のうちその案が担い手として名指ししないものと、案が Won't Fix とする指摘は、修正対象から外す。指摘の Triage や Estimate と異なる箇所では、この方針を優先する。`
      - 混在の発散のラウンド: ドキュメントのみの発散のラウンドの方針に続けて `今ラウンドの修正対象には、それらの案が担い手として名指しする指摘だけを選ぶ。`
5. ユーザー確認: ここでは、ドキュメントの発散のラウンド（手順 4.3）を、手順 4 が発散を検出しなかったラウンドとして扱う。`--on-divergence stop` で手順 4 が発散を検出したラウンドでは、何も提示せず、何も待たない。それ以外では、以下のいずれかに該当する場合、該当するものをまとめてユーザーに提示し、続行の指示を待つ。`--worktree` 指定時は、その返答に従って動く前に作業ディレクトリの確認（§ ワークツリー）を行う。
   - 今回の手順 4 が発散を 1 件以上検出した（`--confirm` の状態に寄らない）: 発散パターンを検出した旨と、`report_path` を Read した内容。
   - `--confirm` が有効で、`error` が null かつ Maintain / Alternative が 1 件以上ある: `summary_path` を Read した内容。
6. `tmp_dir` が非 null の場合、`summary_path` を含むフェーズの作業用ディレクトリを削除する（`del-tmp.sh` は削除済みのターゲットを読み飛ばすため、`error` 経路も個別扱いは不要）:
   ```bash
   ${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh {tmp_dir}
   ```
7. `error` が非 null の場合は、ステップ 2 冒頭のフェーズの error の扱いに従う。
8. 手順 5 でユーザーがループの停止を指示した場合、または `--on-divergence stop` で、ドキュメントの発散のラウンド（手順 4.3）でないラウンドの手順 4 が発散を検出した場合は、以降のフェーズを実行せず 2.6 で今ラウンドの結果を記録し、次ラウンドへ進まずステップ 3 へ進む。
9. 手順 5 でユーザーが続行とともに修正方針を指示した場合は、その指示の原文を、参照先としての `report_path`、および指摘の Triage や Estimate、または手順 4.3 の修正方針と異なる箇所では方針を優先する旨の注記とともに、今ラウンドの 2.3 と 2.4、およびステップ 2.5 での 2.2 / 2.3 / 2.4 の再実行のオーバーライドに加える。
10. 対応フェーズのスキップ判定: `will_fix_count` が 0、または `maintain_count` と `alternative_count` がともに 0 の場合、2.3 をスキップして 2.4 に進む（Won't Fix / Downgrade の指摘は 2.4 で検証を受ける）。

### 2.3 — 対応フェーズ（respond スキル）

1. コンソールに表示: `## Round {N} — Step 3: Respond (Fix & Verify)`
2. `templates/phase-respond.md`（`template_id`: `8b5e3d7a-4c16-4a92-a7f3-2d9c6b1e8f47`）でフェーズ Sub を起動する。
   - 変数: `document_path`、`commit_flag`（`--commit` の状態）、`adr_flag`（`--adr` の状態）
   - オーバーライド: フィードバックループ外は (該当なし)、ループ内はステップ 2.5 が挙げるもの。ステップ 2.2 の修正方針（手順 4.3 または手順 9）があるラウンドでは、それを加える
3. 戻り値（`{fix_count, fixed_count, code_changed, docs_only, workflow_warning, prompt_warning, summary_line, error}`）のみ context に保持する。`workflow_warning` が非 null の場合は本ラウンドの記録用に保持する。`prompt_warning` が非 null の場合は、フィードバックループ外では出所 `Step 3` を付けて本ラウンドの記録用に保持し、ループ内ではステップ 2.5 手順 2 に従う。

### 2.4 — 検証フェーズ（resolve スキル）

1. コンソールに表示: `## Round {N} — Step 4: Resolve`
2. `templates/phase-resolve.md`（`template_id`: `2f9c6a1e-7b53-4d84-8e2b-5a1f9d3c7b26`）でフェーズ Sub を起動する。
   - 変数: `document_path`、`base`（今ラウンドの `{review_base}`）
   - オーバーライド: フィードバックループ外は (該当なし)、ループ内はステップ 2.5 が挙げるもの。ステップ 2.2 の修正方針（手順 4.3 または手順 9）があるラウンドでは、それを加える
3. 戻り値（`{summary_line, resolved_count, feedback_count, unresolved_count, error}`）のみ context に保持する。

### 2.5 — フィードバック確認と再修正ループ

混在の発散のラウンド（ステップ 2.2 手順 4.3）では、このステップを飛ばして 2.6 へ進む。

ステップ 2.4 の戻り値（`feedback_count`）から「フィードバック必要」な指摘の有無を判定する。レビュードキュメント本文を直接 Read しない。

- `feedback_count == 0`: ラウンド終了（2.6 へ）。
- `feedback_count > 0`: 再修正ループに入る（最大 3 回）。

各 attempt は 2.2 → 2.3 → 2.4 を再実行し、以下のテキストをフェーズ Sub の `overrides` 変数として渡す:

1. `## Round {N} — Step 5.1: Feedback Triage (attempt {M}/3)` を表示。2.2 をオーバーライド `トリアージサブエージェント: stage が "feedback" の指摘を優先的にトリアージする（current_meta.verification に Feedback 詳細あり）。` および `見積サブエージェント: current_meta.verification の Feedback 内容を踏まえて見積。コストが膨らむ場合は Downgrade を検討。` で再実行する。ステップ 2.2 手順 4.3 と手順 9 の修正方針があるラウンドでは、それらもオーバーライドに加える。
2. 2.2 が対応フェーズのスキップを決めた場合、この手順をスキップして手順 3 へ進む。そうでなければ `## Round {N} — Step 5.2: Feedback Fix (attempt {M}/3)` を表示し、2.3 をオーバーライド `フィードバック再修正パス: 修正対象は Verification が 💬 Feedback の指摘。そのフィードバック内容を踏まえて再修正する。` で再実行する。このオーバーライドを特定のサブエージェントに名指しで限定しない — 修正対象を選定するサブエージェントにも届く必要がある。戻り値の `workflow_warning` が非 null の場合は本ラウンドの記録値を更新する（後勝ち）。戻り値の `prompt_warning` が非 null の場合は、出所 `Step 5.2 attempt {M}` を付けて本ラウンドの記録に追加し、それまでに保持した値は残す。
3. `## Round {N} — Step 5.3: Feedback Verify (attempt {M}/3)` を表示。ステップ 2.2 手順 4.3 と手順 9 の修正方針があるラウンドではそれらを、それ以外ではオーバーライド `(該当なし)` を渡して 2.4 を再実行。
4. フィードバックが残っていれば手順 1 に戻る。3 回で解消しない場合はラウンドを終了する（残った 💬 Feedback は 2.6 で「未解決」としてカウント）。

### 2.6 — ラウンド終了

ラウンドの結果を記録する。各カウンタはフェーズサブエージェントの戻り値から取得する（レビュードキュメント本文を Read してカウントしてはならない）。実行されなかったフェーズのカウンタは 0 とする:

- 総指摘数: レビューフェーズの `findings_total`
- 要対応の指摘数: トリアージフェーズの `will_fix_count`
- Won't Fix 数: トリアージフェーズの `wontfix_count`
- 反転数: トリアージフェーズの `flipped_count`
- Maintain / Alternative / Downgrade 数: トリアージフェーズの `maintain_count` / `alternative_count` / `downgrade_count`
- 修正数: 対応フェーズの `fixed_count`（Maintain 通常修正 + Alternative FIXME 付与の合計）
- 未解決数: ステップ 2.5 最終試行後の検証フェーズの `feedback_count`
- 解決数: 検証フェーズの `resolved_count`
- フィードバック試行回数: 本ラウンドで実施したステップ 2.5 の試行回数
- ラウンド開始リビジョン: 今ラウンドの `{this_round_rev}`
- docs_only: 今ラウンドの対応フェーズ実行のいずれかが `code_changed` を true で返し、そのような実行がすべて `docs_only` を true で返した場合は true。それ以外は false
- workflow_warning: 2.3 / 2.5 で保持した `workflow_warning`（フォーマット／ビルド手順未解決、または環境起因でビルド／テスト検証が完了しなかったラウンドのみ。それ以外は null）
- prompt_warning: 2.3 / 2.5 で保持した出所付きの `prompt_warning` をすべて 1 つの値に連結したもの（AI 向けプロンプトファイルが解釈テストに不合格のまま残ったか未テストだったラウンドのみ。それ以外は null）

混在の発散のラウンド（ステップ 2.2 手順 4.3）の後は、下記の条件を判定せずにステップ 3 へ進む。

次のラウンドに進む条件: 以下の**すべて**を満たす場合に限り、`{prev_round_rev}` を今ラウンドの `{this_round_rev}` に設定し、ラウンドカウンターをインクリメントしてステップ 2.1 へ戻る:

1. ラウンドカウンターが `--max-rounds` 以下である。
2. 今ラウンドの対応フェーズ実行（ステップ 2.3、またはステップ 2.5 の attempt の手順 2）のいずれかが `code_changed` を true で返した。`--strict-docs` を指定しない場合は、その同じ戻り値の `docs_only` が false であることも要する。対応フェーズが 1 度も実行されなかった場合は false として扱う。

条件を満たし、かつ `--confirm-round` が有効な場合は、ステップ 2.1 へ戻る前にユーザーの続行の指示を待つ。ユーザーが代わりにループの停止を指示した場合は、次のラウンドを始めずステップ 3 へ進む。`--worktree` 指定時は、どちらの指示でも、それに従って動く前に作業ディレクトリの確認（§ ワークツリー）を行う。

満たさない場合は最終レポート生成へ進む。

## ステップ 3 — 最終レポート（最終レポート編纂サブエージェントへ委譲）

最終レポートのパス: `{base-path}/{branch-dir}/final-report.md`

1. `Agent(subagent_type="creview:review-helper", prompt=...)` で `templates/final-report-compile.md`（`template_id`: `4f8a2d1c-9b35-4e67-a2c1-8b5d3f9e7a16`）のサブエージェントを起動する。
   - 変数:
     - `round_doc_paths`: Round 1 → {round1_doc_path}, Round 2 → {round2_doc_path}, ...
     - `round_stats`: Round 1: findings=N, will_fix=N, flipped=N, maintain=N, alternative=N, downgrade=N, fixed=N, wontfix=N, feedback_attempts=N, unresolved=N, code_changed=<bool>, docs_only=<bool>, ...（workflow_warning が非 null のラウンドは末尾に workflow_warning="..." を、prompt_warning が非 null のラウンドは末尾に prompt_warning="..." を付す）
     - `template_path`: {template_path}
     - `report_path`: {report_path}
     - `language`: ユーザーのチャット言語
     - `end_reason`: `{end_reason}`
     - `divergence_report_path`: `{divergence_report_path}`。null の場合は `(該当なし)`
   - オーバーライド: (該当なし)
2. オーケストレーターは戻り値（`{report_path, template_id}`）を受け取り、`report_path` のみを context に保持する。

### 最終レポート形式

テンプレート: `${CLAUDE_PLUGIN_ROOT}/skills/rounds/templates/final-report.md`（最終レポート編纂 Sub が Read して骨組みを把握する。リーダーは Sub プロンプトの `{template_path}` にこのパスを埋める）。

## ステップ 4 — 完了報告

1. `--worktree` 指定時は § ワークツリー のティアダウンを実行する。
2. `--result` 指定時は結果ファイルを書く（§ 結果ファイル）。
3. `{end_reason}` が `error` の場合は、その `error`、中断したラウンドとフェーズ、各ラウンドのレビュードキュメントのパス（レビューフェーズが返した非 null の `doc_path` すべて）と、2.3 / 2.5 で各ラウンドの記録用に保持した `workflow_warning` / `prompt_warning` すべて（中断したラウンドの分を含め、それぞれにラウンドを、`prompt_warning` には出所も付ける）をユーザーに報告する。それ以外の場合は、`{end_reason}`（`divergence` では `{divergence_report_path}` を添える）と最終レポートのパスをユーザーに報告し、主要な統計（総指摘数、解決数、未解決数）を簡潔に伝える。どちらの場合も、次を加える:
   - `{docs_divergence_rounds}` のうち、2.3 が null の `error` を返し、ステップ 2.5 での 2.3 の再実行があればその各回も null の `error` を返したラウンドについて: そのドキュメントの発散でループを止めずにそのラウンドの中で扱ったことと、その `{docs_report_path}`。`{docs_report_path}` が null の場合は、調査レポートが返らなかったため、そのラウンドの修正が発散の修正方針なしで行われたこと。混在の発散のラウンドでは、その 2.4 が null の `error` を返したとき、さらにその修正の後でループを止めたこと。
   - `{docs_divergence_rounds}` のうち、2.3 が実行されなかったか、2.3 またはステップ 2.5 での 2.3 の再実行が非 null の `error` を返したラウンドについて: そのラウンドの修正が完了する前に実行が止まったことと、その `{docs_report_path}`。`{docs_report_path}` が null の場合は、調査レポートが返らなかったこと。
   - `--worktree` 指定時はブランチと、ティアダウンで残したワークツリーがあればそれ。
   - `--result` 指定時は結果ファイルのパス（書き出しに失敗した場合はその旨）。
