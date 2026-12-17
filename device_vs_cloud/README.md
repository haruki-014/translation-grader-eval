# device_vs_cloud：端末AI（PLaMo 0.8B＋NLI）と Haiku 5.5 の比較（検証ログ第6回）

「採点のAIを端末に入れない」という判断の根拠を、同じ例文・同じ数え方・同じ Mac で取り直す。

| | 端末側（当時の案） | クラウド側（擬似 Bedrock） |
|---|---|---|
| 中身 | PLaMo 3 Translate 0.8B（MLX 4bit）で訳し戻し → NLI（mDeBERTa-v3）で両方向の含意 | Haiku 5.5 にルーブリックで段階を返させ、点数と色はコードで計算 |
| 実行 | `run_device.py`（../plamo-test/score_test_v2.py の関数をそのまま使う） | `run_haiku.py`（claude -p。Bedrock の Converse と同じ形の依頼を変換して送る） |
| 出すもの | 点数（0〜1）→ 帯 | 段階・点数・色・理由・改善案 |

## ファイル
| ファイル | 役割 |
|---|---|
| `prepare_data.py` | 例文を `data/items.csv` にまとめる（実行済み。作り直すときだけ） |
| `data/items.csv` | セットA（正誤60件、samples_v2 の2か所を修正）＋セットB（アリス26件） |
| `data/alice_items.json` | セットBの元（声の検証の例文、公式訳は大久保ゆう訳『アリスはふしぎの国で』、CC BY 4.0。クレジットは ../CREDITS.md） |
| `run_device.py` | 端末側：訳し戻し（2回で同じか確認）→ NLI の abs・refch・max → 帯 |
| `grader.py` | クラウド側の採点：ルーブリック・JSON Schema・点数と色の計算（要件定義書 G-03・G-04 から再構成） |
| `claude_cli_adapter.py` | Converse の形 ⇄ claude -p の変換（alice_concept_test と同じ） |
| `run_haiku.py` | クラウド側：全件 × 3回。途中で止めても再実行で続きから |
| `report.py` | 同じ数え方で集計 → `out/summary.md`・`out/details.csv`・`out/examples.md` |
| `selftest.py` | 偽の PLaMo・NLI・claude で通しの動作確認（MLX も Claude も不要） |

## 実行（Mac、uv）
```bash
cd ~/Projects/卒展用/ai_test
uv sync                                    # 初回だけ：ai_test/.venv を作り、ai_test/pyproject.toml の版で入れる（uv.lock もできる）
cd device_vs_cloud
unset ANTHROPIC_API_KEY                    # 設定されているとサブスクではなく API 課金になる

uv run python selftest.py                  # 0. つながりの確認（数秒）

uv run python run_device.py                # 1. 端末側（86件 × 訳し戻し2回 → NLI。数分）

uv run python run_haiku.py --limit 4 --repeats 1   # 2. Haiku の疎通確認（4回）
uv run python run_haiku.py                         #    本番：86件 × 3回 = 258回（2件ずつ並行、20〜40分）

uv run python report.py                    # 3. 集計 → out/summary.md
```
- 環境は ai_test 直下の pyproject.toml で3つのフォルダ共通。uv run は今いるフォルダから親へさかのぼって pyproject.toml を探すので、device_vs_cloud の中から実行してよい
- 版は、第2・3回で動いていた ~/Desktop/test/.venv に合わせて固定している（mlx 0.32.4・mlx-lm 0.32.2・torch 2.15.0・transformers 5.24.0 など）
- `run_device.py` は ../plamo-test/score_test_v2.py の関数を読み込む
- claude -p でエラーになる場合は `CLAUDE_CLI_FLAGS=notools-off uv run python run_haiku.py`（それでもだめなら `minimal`）
- 初回の `run_device.py` で、PLaMo と NLI のモデルを Hugging Face から取ってくることがある（合わせて1GB前後。キャッシュにあれば不要）

## 数え方
3つの帯に揃えて比べる（端末は青と緑を区別できないため）。

| 帯 | 端末（NLI の点数） | Haiku（色） |
|---|---|---|
| 合格 | 0.5以上 | 青・緑 |
| 要確認 | 0.1以上0.5未満 | 黄 |
| 不合格 | 0.1未満 | 赤 |

| 指標 | 数え方 |
|---|---|
| 見逃し | 誤訳が合格 |
| 誤検出（赤） | 正しい訳が不合格 |
| 誤検出（黄＋赤） | 正しい訳が要確認か不合格 |
| AUC | 正しい訳と誤訳を1つずつ選んだとき、正しい訳の点数のほうが高い割合。端末は NLI の点数、Haiku は重み付きの合計（3回の平均） |
| 揺れ | 端末は訳し戻し2回が同じか、Haiku は3回で帯・色が揃ったか |
| メモリ | PLaMo の最大使用量（1GB の枠と比べる）、NLI の大きさ（8bit 換算） |

- 端末側の本命は `max`（abs と refch の大きい方）。第2回の方式 `abs` も参考に並べる
- Haiku の帯は3回の中央（2回しかない件は重いほう）
- セットBの「しゃれを消した訳」「カタカナで音写した訳」は意味の正誤が分かれるので、主な数字から外して別に示す
- 件数が少ない（正しい訳はセットAで24件）。1〜2件の差は「傾向」として扱う

## 結果を読むときの注意
- Haiku は claude -p 経由：temperature を固定できず、思考も入る。数字は本番（Bedrock）の参考値
- Haiku のプロンプトは版 1（grader.py の PROMPT_VERSION）。以前の版（feedback_client.py）が見つからなかったため、要件定義書・企画骨子・過去の出力から作り直した
- 端末の時間は M5 Mac の値。スマホではこれより遅い
- 例文は自作で、誤訳は「1か所だけ壊した」作り。実際の学習者の訳より見分けやすい
