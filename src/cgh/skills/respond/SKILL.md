---
name: respond
description: URL で指定された GitHub プルリクエストに人間や AI が投稿したレビューを /creview:triage でトリアージし、ユーザーの確認後に /creview:respond で修正して、ユーザーが修正を push して指示した後に、対応内容とコミットをレビューコメントへ返信する。プルリクエストのレビューコメントへの対応を求められたときに使う。
allowed-tools: Skill, Agent, ExitWorktree, Read, Write, Edit, Glob, Grep, Bash(cd:*), Bash(mkdir:*), Bash(git rev-parse:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gh-review.py:*), Bash(${CLAUDE_PLUGIN_ROOT}/scripts/del-tmp.sh:*), Bash(python3 ${CLAUDE_PLUGIN_ROOT}/scripts/lib/scratch-guard.py --main-root)
---

# プルリクエストレビューへの対応

誰が投稿したかを問わずプルリクエストのレビューをトリアージし、ユーザーの確認後に未対応のものを修正し、修正がプルリクエストに載ってユーザーが指示した後に返信する。

引数が `$ARGUMENTS` なら、プルリクエスト URL（`{pr_url}`）とオプションとして解釈する。

`--no-confirm`（デフォルト OFF）— ユーザーの確認なしでトリアージから修正へ進む。返信はそれでもユーザーの指示を待つ（§ 確認と投稿）。

`--trust`（デフォルト OFF）— `/creview:triage` に `--trust` を渡し、プルリクエストの worktree がエージェントファイルを持つようにする。`/creview:respond` はこの設定をドキュメントから受け取る。

`--adr`（デフォルト OFF）— `/creview:triage` と `/creview:respond` に `--adr` を渡す。

`${CLAUDE_PLUGIN_ROOT}/rules/leader.md` に従う。その `plugin_root` 変数は `${CLAUDE_PLUGIN_ROOT}`、`{skill}` は `respond` とする。`{document_path}` はルールの値に代えて、`creview:triage` が報告するレビュードキュメントとする。

## Step 1 — トリアージと修正

1. `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gh-review.py participants '{pr_url}'` を実行する。`viewer`、`author`、`assignees` が出力される。`{deciders}` を `assignees` とし、`assignees` が空なら `author` とする: 両者が異なるときは `assignees` を優先する。§ 指摘 ID に従う。`path` が得られる。自分の指摘はドキュメントでも ID を保ち、それ以外の指摘は新しい ID を受け取り、その指摘に投稿する返信がそれを示す。`{pr_url} --finding-ids '{path}'` で `creview:triage` を実行する。`--trust` と `--adr` が指定されていれば追加する。オーバーライド:
   - すべての `pr-comment-compiler`: `返信の主張を、発言者の login とともに指摘の説明に書く。{viewer} のコメントが **Major M-1** のように指摘の ID を示しているときは、指摘の "id" にその ID も設定する。本文がマージゲートの判定の見出し（## Merge gate: か ## マージゲート: で始まる行。その後の文言は問わない）で始まるレビューには概要がある: 判定の見出しの後から、件数の行、小見出し、本文末のうち最初のものまでの文章である。概要は他で挙げた指摘をまとめるもので、指摘ではない。そのようなレビューで、小見出し ### Earlier findings か ### 前回までの指摘 の下、次の小見出しか本文末までの行は、他で挙げた指摘の状態の報告であって指摘ではない。ただし、修正が生んだと行が述べる問題は指摘とする。それは行が示す ID の指摘とは別の指摘なので、その ID を付けない。そのレビューへの返信など、そのレビュー以外の {viewer} のコメントがその問題自身に付けられた ID を示しているときは、"id" にその ID を設定し、"sources" にはその ID を示すコメントだけを入れ、そのレビューは入れない。示しているコメントがないときは、"id" を付けず、"sources" を空にする。### Findings outside the diff や ### 差分外の指摘 など他の小見出しの下にあるものは、そのレビュー自身の指摘である。`
   - トリアージサブエージェント: `指摘は人間や AI を問わず誰かのコメントに由来し、それぞれ返信が主張する内容と発言者を述べている。既に対応済みの指摘には 🚫 Won't Fix を設定する: (a) コードに問題がもうない: 理由を [resolved] で始める。(b) そのレビューが dismiss された。(c) {deciders} の誰かが理由を述べて変更しないと決めた。(d) 指摘したレビュアー本人が取り下げた。理由にはどう対応されたかを、そう述べた人の login とともに書く。それ以外の人の発言は判断基準にしない。ただし、プルリクエストの作者の質問に誰かが答え作者がそれを受けている場合のように、{deciders} の誰かかそのレビュアーが述べたと見なせるときは採用する。返信で判断を変えるときは必ず述べられた事実をコードで確認し、コードが否定するなら採用しない。コードの裏付けのない修正済みという主張は対応にならない。これらの理由には別 PR の推奨を付けない。`

   `creview:triage` を起動したときに Skill ツールが示したベースディレクトリの 2 階層上のディレクトリを `{creview_root}` として保持する。コメントに指摘がないと報告されたら、ユーザーに伝えて終了する。
2. `--no-confirm` が指定されていない限り、修正を確認する:
   - `{document_path}` を Read し、各指摘の ID、場所、作者（その reviewers の項目。ラベルはドキュメントの言語による）、`Triage:` / `Estimate:` 行を、`Cost:`、`Future:`、`Signals:` を除いてユーザーに示す。トリアージが報告した ADR ファイルを挙げる（ユーザーは修正の前に編集できる）。トリアージの compile 結果の `maintain` と `alternative` がともに 0 なら、修正する指摘がないことを示し、このまま返信へ進むか、修正したい指摘を指定するかを尋ねる。それ以外なら修正してよいか尋ねる。どの指摘の判断も変更できることを添え、ターンを終える。
   - ユーザーは、🚫 Won't Fix や 🔻 Downgrade の指摘も含めどの指摘でも、判断を修正しない、修正する（▶️ Maintain）、修正に代えて FIXME を残す（🚧 Alternative）のいずれかに変え、方法（修正方法か FIXME に書く内容）を述べ、修正するエージェントを指定できる。`/creview:respond` が修正するのは、最後の `Triage:` が `🔧 Will Fix (assignee: …)`、最後の `Estimate:` が `▶️ Maintain` か `🚧 Alternative` で、`Status:` のない指摘だけである。ユーザーが判断かエージェントを変更した各指摘のメタデータを、以下に定める状態にする。行は追記せず置き換える。理由や方法にはユーザーが述べたことだけを使う: 返信が理由を引用し、修正は方法を見積のプランと FIXME 付与、ADR の Decision より優先する。指摘の判断、つまり修正するか、修正に代えて FIXME を残すか、修正しないかは、その `Triage:` 行と `Estimate:` 行だけが持つ: それらの行と異なる判断をユーザーが求めたことは、言い方を問わず判断の変更であり、以下の項目で行に反映する。一方、行が持つ判断をなぞっただけの言葉は、行もその理由も変えない。方法が述べるのは、それらの行が修正対象に残す指摘の修正のやり方か、その FIXME に書く内容だけである。
     - 修正しない: `Triage:` 行を `- **Triage:** 🚫 Won't Fix — {ユーザーの理由。なければユーザーが除外した旨}` に置き換え、`Estimate:` 行を削除する。
     - 修正する、または FIXME を残す: 修正対象でなかったとき、またはユーザーが修正と FIXME を入れ替えたときは、`Estimate:` 行を `- **Estimate:** ▶️ Maintain — {ユーザーが修正を指示した旨}` か `- **Estimate:** 🚧 Alternative — FIXME 付与: {ユーザーが FIXME を指示した旨}` に置き換える。行がなければ追加する。ユーザーが方法を述べたときも、行には何も付け加えない。置き換える行からは何も引き継がない: そのプランや ADR が修正を以前の判断の方へ引っ張る。置き換える行が ADR ファイルを挙げていたときは、修正がそれを読まなくなることをユーザーに伝える。`Triage:` が `🔧 Will Fix` でなければ、その行を `- **Triage:** 🔧 Will Fix (assignee: {assignee}) — {ユーザーの理由。なければユーザーが指示した旨}` に置き換える。
     - エージェントの指定: 上の項目が `Triage:` 行をそのまま残すときは、その行の `(assignee: …)` の部分だけを置き換える。
   - ユーザーが述べた方法は、その指摘の判断を変えたかどうかを問わず、ユーザーの言葉のまま ID ごとに `{methods_path}` に Write する。`{methods_path}` は `{tmp_dir}/methods.jsonl` の絶対パスで、`creview:respond` の実行中もこの値を保つ。1 行の `{"methods": [{"id": "{id}", "method": "{ユーザーが述べたこと}"}, ...]}` とし、方法が変わるたびにファイル全体を書き直す。方法はドキュメントには書かない: 修正は各方法を修正方針として受け取り、修正方針は `Estimate:` 行のプランと FIXME 付与、ADR の Decision に優先するが、`Estimate:` 行に書いた方法は、それらと並ぶか、それらに負けるにとどまる。
   - 担当は、ユーザーが指定したエージェント、なければその `Triage:` 行にある担当、それもなければ `{creview_root}/rules/agents-detection.md` に従って選んだエージェントとする。そのルールの `plugin_root` 変数は `{creview_root}`、`main_root` は `(該当なし)`、`target_dir` はリポジトリのルートとし、マッチ対象は指摘の内容とユーザーがその指摘について述べた方法、記録先は `(assignee: …)` に書く値とする: 担当を選ぶのは書き換える `Triage:` 行についてだけであり、その行は改めて尋ねる際にユーザーに示すので、ユーザーは別のものを指定できる。
   - ユーザーのメッセージがドキュメントか `{methods_path}` の変更につながるとき、またはユーザーの言葉からどの判断を求めているか決められない指摘（修正対象でなく、方法だけが述べられた指摘など）に触れているときは、そのメッセージによる変更を済ませてから、確認を始めて以降に行を書き換えたすべての指摘と `{methods_path}` に方法のある指摘のそれぞれについて、現在の `Triage:` / `Estimate:` 行を、`{methods_path}` から Read したその方法と並べて ID ごとにユーザーに示す。判断を決められない指摘を挙げて改めて尋ね、ターンを終える: ユーザーのどの言葉が判断を求めるかは自分の読みであり、ユーザーがここで確かめる。また、方法は指摘を修正対象にしない。ユーザーが先へ進むよう指示してから先へ進む: そうしたメッセージは、先へ進む指示を含んでいてもその指示ではない。
   - ユーザーが断ったら終了する。
3. `{document_path} --commit` で `creview:respond` を実行する。Step 1.2 で `{methods_path}` を Write したときは、`creview:respond` が起動するすべてのサブエージェントへの次のオーバーライドを加える: `修正方針: 確認で、ユーザーが一部の指摘の修正方法または FIXME に書く内容を述べた。それらを {"methods": [{"id", "method"}]} として保持する {methods_path} を Read し、変更しない。各方法を、それが名指す id の修正に適用し、id の Triage の理由、Estimate のプランと FIXME 付与、ADR の Decision と食い違う点では、その id の意図とする。方法は、どの id が修正対象かも、id を修正する（▶️ Maintain）か FIXME だけを残す（🚧 Alternative）かも変えない: 🚧 Alternative では FIXME に書く内容を与える。方法が指示する FIXME / TODO は、id の見積を問わず、🚧 Alternative の見積が指示したものとみなす。` `--adr` が指定されていれば、`--adr` と、すべての fix サブエージェントへの次のオーバーライドを加える: `adr が null の id について、テンプレートの step 5 が Write する ADR ファイルが既にあれば、修正がもう従わない判断を記したそのファイルは Read も変更もせず、新しい ADR を同じディレクトリに、そのファイル名の .md の前に -fix を挿した名前で Write する。` `creview:respond` の警告と、それが修正しなかった指摘を Step 5 のために保持する。

## Step 2 — push

`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gh-review.py fixes '{pr_url}' '{tmp_dir}' '{document_path}'` を実行する。`{tmp_dir}/fix-commits.jsonl` が書き出され、`commits`、`branch`、`head_ref`、`head_repo` が出力される。

`commits` が 0 なら `{document_path}` を Read する: `Status: 🟢 Fixed` の指摘があればその修正は未コミットなので、ユーザーに伝えて何も投稿せず Step 5 に進み、なければ Step 3 に進む。`commits` が 1 以上なら、コミットを示し、`head_repo` の `head_ref` へ（`branch` が null でなければそこから）push して完了を知らせるようユーザーに依頼する。`head_ref` が null なら、ブランチ名もコマンドも示さず、push 先をプルリクエストのページで確認するよう伝える。ターンを終える。

ユーザーが完了を伝えたら、`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gh-review.py pushed '{pr_url}' '{tmp_dir}/fix-commits.jsonl'` を実行する。`pushed` が false なら、返信が引用するハッシュのコミットがプルリクエストに含まれていないこと（リベースするとハッシュが変わる）をユーザーに伝え、再びターンを終える。コミットをリベースまたはスカッシュしたとユーザーが伝えたら、`fixes` からこのステップをやり直す。やめるとユーザーが伝えたら、何も投稿せずに Step 5 に進む。

## Step 3 — 返信のドラフト

1. `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/gh-review.py comments '{pr_url}' '{tmp_dir}'` を実行する。`pr_body_path` が出力される。
2. `{document_path}`、`{tmp_dir}/comments.jsonl`、`{tmp_dir}/fix-commits.jsonl`、`{pr_body_path}`、`${CLAUDE_PLUGIN_ROOT}/rules/wording.md` を Read し、その § 起草する返信 のとおり `{tmp_dir}/replies.jsonl` を書く。

## Step 4 — 確認と投稿

返信がなければ Step 5 に進む。それ以外は `unmatched` と `unaddressed` をプレビューとともに示す。

`{json_path}` = `{tmp_dir}/replies.jsonl` で § 確認と投稿 に従い、`post` にオプション `--commits '{tmp_dir}/fix-commits.jsonl'` を渡す: プルリクエストがコミットを含むまで何も送らない。`{json_path}` の欠落または不正で `preview` が非ゼロ終了したとき、または `comment_lang` に null を出力したときは、ファイルを書き直して再度実行する。2 回目の失敗で中断する。

## Step 5 — 報告

Step 4 で投稿したときは `post` が出力した `review_url` と、`replies`（スレッドへの返信）と `body`（レビュー本文に入れた返信）の件数、Step 3 を実行したときはその `unmatched`（コメントを特定できなかった指摘）と `unaddressed`（まだ手作業での対応が必要な指摘）、Step 1 で `creview:respond` から保持した警告と未修正の指摘、`{document_path}` から各 `🚫 Won't Fix` の指摘の ID、場所、作者、理由を報告する。`recovered_from` が null でなければ、その呼び出しは失敗したがレビューは投稿されたとしてそのエラーを添える。その後終了する。
