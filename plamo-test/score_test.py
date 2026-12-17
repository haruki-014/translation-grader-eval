#!/usr/bin/env python3
"""
PLaMo 3 Translate 0.8B 採点テスト（Apple Silicon の Mac 用）

やること
  1. 学習者の訳（candidate）を PLaMo で原文の言語に「逆翻訳」する
  2. 意図の一致度   : 原文 と 逆翻訳 の意味の近さ（多言語埋め込みのコサイン類似度）
  3. 原作表現の近さ : 学習者の訳 と 公式訳（reference）の chrF（文字 n-gram の一致率）
  4. 速度とメモリ   : 1文あたりの逆翻訳時間、トークン/秒、MLX のピークメモリ

使い方
  python score_test.py samples.csv            # 結果を results.csv に保存
  python score_test.py samples.csv --model pfnet/plamo-3-translate-2b-MLX-4bit   # 2B と比較

CSV の列
  id, src_lang, tgt_lang, source, reference, candidate, label
  label の例: reference_copy（公式訳そのまま）/ correct_variant（正しいが言い回しが違う）/ mistranslation（誤訳）
"""
import argparse
import csv
import statistics
import time
from collections import defaultdict

import mlx.core as mx
from mlx_lm import generate, load
from sacrebleu.metrics import CHRF
from sentence_transformers import SentenceTransformer

DEFAULT_MODEL = "pfnet/plamo-3-translate-0.8b-MLX-4bit"
EMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
STOP_TOKENS = ("<|plamo:tag|>", "<|plamo:bos|>")


def build_prompt(text: str, target_lang: str) -> str:
    """モデルカードの PFML3 形式。BOS は mlx-lm が自動で付ける。"""
    return (
        "<|plamo:tag|>dataset<|plamo:msg|>translation"
        f"<|plamo:tag|>input<|plamo:msg|>{text}"
        f"<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>{target_lang}<|plamo:msg|>"
    )


def translate(model, tokenizer, text: str, target_lang: str, max_tokens: int = 256):
    """貪欲デコード（mlx-lm の既定）で翻訳し、所要時間と生成トークン数も返す。"""
    prompt = build_prompt(text, target_lang)
    t0 = time.perf_counter()
    out = generate(model, tokenizer, prompt=prompt, max_tokens=max_tokens, verbose=False)
    elapsed = time.perf_counter() - t0
    for stop in STOP_TOKENS:
        out = out.split(stop)[0]
    out = out.strip()
    n_tokens = len(tokenizer.encode(out))
    return out, elapsed, n_tokens


def peak_memory_gb() -> float:
    fn = getattr(mx, "get_peak_memory", None) or getattr(mx.metal, "get_peak_memory", None)
    return fn() / 1024**3 if fn else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_path")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--out", default="results.csv")
    args = ap.parse_args()

    with open(args.csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit("CSV にデータがありません")

    print(f"モデル読み込み中: {args.model}")
    model, tokenizer = load(
        args.model,
        tokenizer_config={"trust_remote_code": True},  # トークナイザー用（そのまま残す）
        trust_remote_code=True,                        # モデル構造用（追加）
    )
    embedder = SentenceTransformer(EMBED_MODEL)
    chrf = CHRF()

    # 1回目はコンパイル等で遅いので計測から外す
    translate(model, tokenizer, "Hello.", "ja")

    results = []
    for r in rows:
        back, sec, ntok = translate(model, tokenizer, r["candidate"], r["src_lang"])
        emb = embedder.encode([r["source"], back], normalize_embeddings=True)
        intent = float(emb[0] @ emb[1])
        chrf_ref = chrf.sentence_score(r["candidate"], [r["reference"]]).score
        chrf_back = chrf.sentence_score(back, [r["source"]]).score
        results.append({
            **r,
            "back_translation": back,
            "intent_sim": round(intent, 3),
            "chrf_vs_reference": round(chrf_ref, 1),
            "chrf_back_vs_source": round(chrf_back, 1),
            "seconds": round(sec, 2),
            "tokens_per_sec": round(ntok / sec, 1) if sec > 0 else 0,
        })
        print(f"[{r['id']}:{r['label']}] 意図={intent:.3f} 原作近さ={chrf_ref:.1f} "
              f"{sec:.2f}秒  逆翻訳: {back}")

    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)

    print("\n=== ラベル別の平均 ===")
    by_label = defaultdict(list)
    for x in results:
        by_label[x["label"]].append(x)
    for label, xs in by_label.items():
        print(f"{label:16s} n={len(xs):3d}  意図の一致度={statistics.mean(x['intent_sim'] for x in xs):.3f}  "
              f"原作表現の近さ(chrF)={statistics.mean(x['chrf_vs_reference'] for x in xs):.1f}")

    secs = [x["seconds"] for x in results]
    print("\n=== 速度・メモリ（Mac 上の値。iPhone ではこれより遅くなる）===")
    print(f"1文あたり 平均 {statistics.mean(secs):.2f}秒 / 最大 {max(secs):.2f}秒")
    print(f"平均 {statistics.mean(x['tokens_per_sec'] for x in results):.1f} トークン/秒")
    print(f"MLX ピークメモリ: {peak_memory_gb():.2f} GB（埋め込みモデル分は含まない）")
    print(f"\n詳細: {args.out}")


if __name__ == "__main__":
    main()
