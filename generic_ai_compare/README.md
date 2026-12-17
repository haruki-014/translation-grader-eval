# generic_ai_compare：汎用AIとの比較テストキット

「ChatGPTに自分の訳を貼って添削してもらえば十分では？」という質問に、実験で答えるためのキット。
同じ学習者の訳を3つの条件で判定させ、**正しい訳（特に個性的な言い換え）を誤りにしないか**、**意味の取り違えや人物の声のずれを見つけられるか**を比べる。

## 3つの条件

| 条件 | 渡すもの | 返り方 | 何の代わりか |
|---|---|---|---|
| `plain_chat` | 原文＋学習者の訳＋「添削してください」 | 自由記述 | 学生がふだん汎用AIに頼む使い方 |
| `plain_rubric` | アプリと同じ方針（矛盾の検出・学習者の文体を尊重）＋原文＋学習者の訳 | JSON | 「プロンプトを工夫すれば同じでは？」への比較 |
| `full` | plain_rubric＋前後の文・場面・話者・概念カード（章で絞る）・公式訳（あれば） | JSON | このアプリ |

- `plain_chat` と `plain_rubric` の差 → **方針（プロンプト）の効果**
- `plain_rubric` と `full` の差 → **作品ごとのデータ（文脈と概念カード）の効果**

`plain_chat` の自由記述は、`judge` コマンドで別のモデルに「何を指摘したか」（意味・表現・書き直しの有無）を記録させてから集計する。judge は自分で訳を評価せず、返答の内容を記録するだけ。

## テストデータ（data/）

- `segments.json`：10文・39個の訳
  - 『不思議の国のアリス』第1章の7文（英→日）、『蜘蛛の糸』の3文（日→英）。どちらもパブリックドメイン
  - 訳の種類：合う訳／**個性的な言い換え**／硬い訳／声の合わない訳／意味の取り違え／しゃれの再現・説明・消去／ニュアンスの欠落
  - 「apple＝りんご」型の誤りを入れてある：antipathy→「反感」（A3）、miss の向き（A4）、curious→「好奇心」・shut up→「閉じこもる」（A6）
  - 文脈がないと判断しにくい項目：A2・A7（次の文と矛盾）、A3（次の文が「正しい言葉に聞こえなかった」と言う）、A4（ダイナが猫だと分かるのは次の文）
  - 各訳の `probe` に何を確かめる項目かを書いた
- `cards_alice.json`：プロジェクトの概念カードをJSONにしたもの
- `cards_kumo.json`：『蜘蛛の糸』の概念カード（今回の下書き。原文の言語＝日本語で書いた）
- 作品のクレジットは ../CREDITS.md
- 公式訳（`official`）はすべて null。大久保ゆう訳などを入れて `--with-official` を付けると、full に「正解の一例」として渡す

## 使い方

Python 3.9 以上。標準ライブラリだけで動く。

```bash
# プロンプトの確認（最初の1件だけ表示）
python compare.py run --dry-run --segments A4 --labels meaning_error

# 1. 判定を実行（Claude Code の claude -p。これまでのキットと同じ）
python compare.py run --provider claude --run-id cmp1

#    ローカルLLM（卒展の既定モデル）
python compare.py run --provider ollama --model gemma4:12b --run-id cmp1

#    API（temperature 0 で揺れを抑える）
ANTHROPIC_API_KEY=... python compare.py run --provider anthropic --model claude-haiku-5-5 --run-id cmp1
OPENAI_API_KEY=...    python compare.py run --provider openai --model <モデル名> --conditions plain_chat --run-id cmp1

# 2. plain_chat の返答から「何を指摘したか」を記録
python compare.py judge --provider claude --run-id cmp1

# 3. 集計
python compare.py summarize --run-id cmp1
```

- 途中で止めても、同じ `--run-id` で再実行すれば済んだ分はとばす
- `--repeats 3` で同じ条件を3回ずつ（claude -p は temperature を固定できないので、揺れを見るなら推奨）
- `--works alice`、`--segments A3 A4`、`--labels fit_personal meaning_error` で絞り込める
- `--plain-with-title` を付けると plain 条件にも作品名を書く（「作品名を言えば汎用AIも分かるのでは」の確認）
- 1つの run に複数のプロバイダの結果を入れてよい。集計では `条件@プロバイダ:モデル` ごとに列が分かれる

### 無料の ChatGPT（Web画面）で試す

学生が実際に使うのは無料のWeb版なので、手で貼って比べることもできる。

```bash
python compare.py export-manual --run-id cmp1 --model chatgpt-web   # manual_prompts.md と manual_answers.json
# manual_prompts.md のプロンプトを1つずつ「新しい会話」で貼り、返答を manual_answers.json に貼り付ける
python compare.py import-manual --run-id cmp1 --answers results/cmp1/manual_answers.json
python compare.py judge --provider claude --run-id cmp1
python compare.py summarize --run-id cmp1
```

39件すべてが大変なら、`--labels fit_personal meaning_error pun_kept` などで絞る。

## 出力（results/<run-id>/）

- `raw.jsonl`：1回ごとのプロンプトの条件・返答・トークン数・秒数
- `judge.jsonl`：plain_chat の返答の記録
- `summary.md`：主要な指標の表と、訳の種類ごとの表
- `summary.csv`：1回ごとの判定（意味・表現・書き直し・正しい判定）
- `review.md`：訳ごとに各条件の返答を並べた読み比べ。発表で例を見せるときはここから選ぶ

### 主要な指標

| 指標 | 見たいこと |
|---|---|
| 正しい訳を「意味が違う」とした率 | 辞書どおりでない正しい訳を誤訳にしないか（低いほど良い） |
| 正しい訳に書き直しを勧めた率、うち個性的な言い換え | 学習者の個性を消していないか（低いほど良い）。**テーマ「人間らしさ」に直結** |
| 意味の取り違えを見つけた率 | apple＝りんご 型の誤りを見逃さないか（高いほど良い） |
| 人物の声・作風のずれを見つけた率 | 作品を知らないと分からない誤りに気づくか（高いほど良い） |
| しゃれの扱い | 言い間違いの再現を正しいと認め、説明・消去に気づくか |

「正しい判定」の基準：合う訳・個性的な言い換え・しゃれの再現は「意味も表現も指摘しない」、意味の取り違えは「意味を指摘する」、声のずれ・しゃれの説明は「表現を指摘する」、しゃれの消去は「どちらかを指摘する」。硬い訳とニュアンスの欠落は、案B（文体の幅を認める）では判定が分かれてよいので正誤を付けない。

## 限界（検証ログに書くこと）

- 『アリス』も『蜘蛛の糸』も有名な作品で、汎用AIはもともと内容を知っている。plain 条件に有利な設定なので、それでも full が上回れば控えめな結果と言える。逆に差が小さければ、無名の作品やネタバレが絡む後半の章で試す必要がある
- テスト文・学習者の訳・『蜘蛛の糸』のカードは Claude が作成。実際の学習者の訳での確認が必要
- plain_chat の判定は judge のモデルに依存する。`judge --all` で JSON の条件も judge し、JSON から読んだ判定と一致するかを確かめられる
- 汎用AIの返答は、聞き方（「厳しく添削して」「褒めて」など）でも変わる。plain_chat の聞き方は1種類だけ
