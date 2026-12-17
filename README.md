# ai_test：採点AIの検証キット

| フォルダ | 何を確かめるか | 対応する検証ログ |
|---|---|---|
| `plamo-test/` | 端末で動く採点の案：PLaMo 3 Translate で訳し戻し、埋め込み類似度・NLI・chrF で原文と比べる | 第1〜2回（score_test.py・score_test_v2.py）、第3回の再採点（rescore_v3.py） |
| `generic_ai_compare/` | 汎用AIに「添削して」と頼む使い方と、このアプリのプロンプト・概念カードを比べる（アリス・蜘蛛の糸） | 市場調査「残る課題：汎用AIとの比較実験」 |
| `device_vs_cloud/` | 端末AI（PLaMo 0.8B＋NLI）と Haiku 5.5 を同じ例文・同じ数え方で比べる | 第6回（「端末にAIを入れない」の根拠） |


作品のクレジット（『不思議の国のアリス』の原文と大久保ゆう訳）は [CREDITS.md](CREDITS.md)。

## 環境（uv、3つのフォルダで共通）
```bash
cd ~/Projects/卒展用/ai_test
uv sync
cd plamo-test && uv run python score_test_v2.py samples_v2.csv   # 例：各フォルダの中で uv run
```

