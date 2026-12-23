# ルールを編集する

以下のMarkdownが、4つのドラフトのルールと補助文書の編集正本です。**「編集」を開き、本文を直して「Preview」で確認し、「Commit changes」でmainへ保存**すると、Webのルールページを自動生成・公開します。Cube Builderは、公開を確認できた同じ版を次の定期同期で取り込みます。

| ドラフト | 文書 | 編集する | 原稿プレビュー | 公開ページ |
|---|---|---|---|---|
| メタキューブ | ルール | [編集](https://github.com/Baku49/cube-site/edit/main/src/metacube/rule.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/metacube/rule.md) | [Web](https://baku49.github.io/cube-site/metacube/rules.html) |
| メタキューブ | フロアルール | [編集](https://github.com/Baku49/cube-site/edit/main/src/metacube/floor.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/metacube/floor.md) | [Web](https://baku49.github.io/cube-site/metacube/floor.html) |
| メタキューブ | 用語集 | [編集](https://github.com/Baku49/cube-site/edit/main/src/metacube/glossary.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/metacube/glossary.md) | [Web](https://baku49.github.io/cube-site/metacube/glossary.html) |
| メタキューブ | ルールサマリー | [編集](https://github.com/Baku49/cube-site/edit/main/src/metacube/summary.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/metacube/summary.md) | [Web](https://baku49.github.io/cube-site/metacube/summary.html) |
| デュエマパワドラ | ルール | [編集](https://github.com/Baku49/cube-site/edit/main/src/dm-powdra/rule.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/dm-powdra/rule.md) | [Web](https://baku49.github.io/cube-site/dm-powdra/rules.html) |
| デュエマパワドラ | 用語集 | [編集](https://github.com/Baku49/cube-site/edit/main/src/dm-powdra/glossary.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/dm-powdra/glossary.md) | [Web](https://baku49.github.io/cube-site/dm-powdra/glossary.html) |
| デュエマパワドラ | ルールエイドとヒント | [編集](https://github.com/Baku49/cube-site/edit/main/src/dm-powdra/aid.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/dm-powdra/aid.md) | [Web](https://baku49.github.io/cube-site/dm-powdra/aid.html) |
| オールイン | ルール | [編集](https://github.com/Baku49/cube-site/edit/main/src/all-in/rule.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/all-in/rule.md) | [Web](https://baku49.github.io/cube-site/all-in/rules.html) |
| オールイン | ヒント | [編集](https://github.com/Baku49/cube-site/edit/main/src/all-in/hint.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/all-in/hint.md) | [Web](https://baku49.github.io/cube-site/all-in/hint.html) |
| オーキドドラフト | ルール | [編集](https://github.com/Baku49/cube-site/edit/main/src/okido/rule.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/okido/rule.md) | [Web](https://baku49.github.io/cube-site/okido/rules.html) |
| オーキドドラフト | ルールエイドとヒント | [編集](https://github.com/Baku49/cube-site/edit/main/src/okido/aid.md) | [原稿](https://github.com/Baku49/cube-site/blob/main/src/okido/aid.md) | [Web](https://baku49.github.io/cube-site/okido/aid.html) |

## 保存と公開の確認

GitHubへのログインと、このリポジトリを編集する権限が必要です。編集画面の「Preview」はMarkdown本文の確認に使えます。Webの色・目次・カード画像は、公開ページで確認してください。

保存後は[ルールの検証と公開](https://github.com/Baku49/cube-site/actions/workflows/rules-publish.yml)を開きます。成功すると、実際に公開されたコミットと11文書の一致まで確認済みです。生成エラーやPagesの失敗はこの画面に表示されます。mainへ保存した本文がWebに届くまで、さらにCube Builderの次回同期まで、それぞれ少し時間がかかります。

Cube Builderへの反映結果は、管理者用の[正本同期の実行一覧](https://github.com/Baku49/vr-card/actions/workflows/canonical-sync.yml)で確認できます（privateリポジトリの閲覧権限が必要です）。同期は5分間隔で起動しますが、GitHubの混雑や進行中のカード更新によって遅れることがあります。[Cube Builder](https://vr-card-cube.web.app/)を開いたままなら、「最新の運用版を確認」を押してから「ルール文書」を開いてください。

まとめて複数の文書を直すときは、[ブラウザのエディタ（github.dev）](https://github.dev/Baku49/cube-site)を使い、`src`の対象ファイルを編集して一度にコミットできます。公開前に下書きしたい場合は、新しいブランチに保存してPull requestを作成します。Pull requestでは検証だけを行い、mainへマージした時点で自動公開します。

## 原稿の書き方

通常の文書は、`# 見出し`、`## 小見出し`、`- 箇条書き`、`**強調**`などのMarkdownで書けます。HTMLを書く必要はありません。リンクは `[表示名](https://...)` の形にします。

用語集は、既存の項目に合わせて次の書式を使います。

- メタキューブ: `・キーワード能力`などの分類見出し、空行、`用語　説明`（全角スペース区切り）。
- デュエマパワドラ: `◯分類名`の見出し、空行、`用語：説明`。

メタキューブのサマリーは、`summary.md`の4つの`##`見出しがWebの4パネルになります。最後のパネルの`###`見出しは手順ごとの枠になります。本文・数値はこのMarkdownだけを更新します。カード画像とパネルのデザインは、生成プログラムが既存のものを組み合わせます。

`docs/`は生成物です。また、`src/metacube/summary_content.html`は移行前の表示テンプレートとして残している参照用ファイルで、現在の生成には使いません。編集は上の表にあるMarkdownで行ってください。カード一覧やドラフトアプリの設定は、このルール本文の更新では変更しません。

## ローカルで生成を確認する場合

Python 3.12で、Gitに保存済みの原稿を対象に実行します。

```sh
python3 -m pip install -r requirements-rules.txt
python3 -m unittest discover -s tests -p 'test_*.py' -v
python3 scripts/build_rules.py
```

最後のコマンドは差分の確認だけを行い、ファイルを変更しません。`--apply`を付けると、11文書のHTMLと`docs/rules-manifest.json`だけを保存します。原稿のbytesが指定コミットと異なる場合は停止します。未コミットの原稿は先にブランチへ保存してください。

manifestには公開原稿のパス・コミット・SHA-256・UTF-8のバイト数だけを記録します。公開確認後の同期は、manifestが指すコミットの原稿を取得するため、編集中の版が途中で混ざりません。
