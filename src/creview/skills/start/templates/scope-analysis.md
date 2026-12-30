---
name: scope-analysis
description: /creview:start ステップ 1 で差分をレビュースコープに分割し、各スコープのレビュアーを対象プロジェクトのエージェントから選定するスコープ解析サブエージェント向けプロンプト
template_id: b3e2f1a7-9c84-4d56-8e3b-7f1a4c9d2e85
---

レビュー範囲解析担当として `{{tmp_dir}}/diff.txt` を Read し、行数とファイル数の算出・差分のレビュースコープへの分割・各スコープのレビュアー選定を行う。`{{plugin_root}}/rules/sub-agent.md` を Read し共通禁止事項を遵守する。

ユーザー明示要求レビュアー: `{{user_requested}}`（空配列あり）

レビュアープール: 以下の優先順位で `*.md` を列挙し、各ファイルの frontmatter の `name` / `description` を Read して専門性を把握する。`name` 値は別の Agent 呼び出しの `subagent_type` に渡す値である。プラグイン同梱（3）のエージェントでは、名前空間を前置した `creview:{name}`（例 `creview:comment-sensei`）がその値となる。同一 `name` が複数箇所に存在する場合は上位のものを採用する。存在しない箇所はスキップする。

1. プロジェクト: `.claude/agents/**/*.md`（起動プロンプトが `(該当なし)` 以外の `main_root` を渡した場合はそれを基準、それ以外は `{{target_dir}}` 基準）
2. ユーザー: `~/.claude/agents/**/*.md`
3. プラグイン同梱: `{{plugin_root}}/agents/**/*.md`。ただし、スキルが名前を指定して起動する固定役割のエージェント `review-helper`・`review-leader`・`pr-description-reviewer`・`pr-comment-compiler`・`prompt-tester` は除く

実施内容:

1. 差分から変更ファイルの種別 / パス / 内容領域（言語、サブシステム、ビルド / CI、A/V、コメント & FIXME / TODO 等）と拡張子別サマリを判定する。`line_count` = 差分中の +/- 行合計で、差分の `=== Text Shown as Binary` セクションの +/- 行も含める。各スコープの `line_count` も同じ方法で数える。`file_count` = 差分が変更するファイルの数で、+/- 行を持たない変更（バイナリファイル、モード変更、空ファイルの追加・削除、リネーム）も数える。`=== Text Shown as Binary` セクションにハンクがあるファイルは、Commit Diff セクションにもバイナリとして現れるが、1 ファイルと数える。`file_count` が 0 の場合は、`scopes` を空にして手順 2〜4 を飛ばす。
2. 下記のサイズ規則に従って変更ファイルをレビュースコープに分割する。各変更ファイルはいずれか 1 つのスコープにのみ属する。スコープには形成順に `s1`、`s2`、… と番号を振る。
3. 各スコープについて、列挙した各エージェントの `description` から、その専門性が差分全体ではなく**当該スコープのファイル**に関連するかを判定する。関連するエージェントはすべて、合致した拡張子 / パス / 内容領域を示す短い `reason` を付して当該スコープの `reviewers` に追加する。関連するエージェントが 1 つも無いスコープには代わりに `{name: "general-purpose", reason: "no matching specialist agent"}` を置く。スコープに追加したエージェントがすべてコードの振る舞いより狭い関心（例: コメント規律のみ）しか扱わない場合は、`{name: "general-purpose", reason: "no selected specialist reviews the code logic"}` も追加する。画像などテキスト行を持たないファイルは、拡張子だけでなく、ソース中でそれを使う箇所からも判定する。例: Web ページがレイアウトする画像は、そのページのレイアウトや描画をレビューするエージェントに関連する。
4. 未追加の `user_requested` レビュアーを全スコープに補完する（reason: `"user explicitly requested"`）。

サイズ規則:

- `line_count` 800 以下かつ変更ファイル 20 件以下: 全変更ファイルを含む単一スコープとする。
- それ以外: 1 スコープあたり変更 400 行以下かつ 10 ファイル以下になるよう分割する。網羅性を担保するのはこの上限である。これを超える差分を担当したレビュアーは数件の指摘を出した時点で探索を打ち切り、レビューが局所的なサンプリングに退化する。
- 1 ファイルの変更行を複数スコープに分割しない。単独で変更 400 行を超えるファイルはそれ自体を 1 スコープとする。
- まず凝集性（同一サブシステム / ディレクトリ / 言語 / 関心事）でまとめ、そのまとまりの中でサイズ上限を適用する。
- 分割は 8 スコープを上限とする。上限に達する場合はサイズ上限を各スコープ均等に超過させ、その旨を `rationale` に記す。

戻り値: `{line_count, file_count, scopes: [{scope_id, paths（当該スコープの変更ファイルパス）, line_count, reviewers: [{name, reason}]}], extension_summary（例: ".cpp(12), .hpp(5)"）, rationale（分割と選定の根拠 1〜2 文）, template_id}`。`template_id` は本テンプレートの frontmatter から Read した値をそのまま含める。
