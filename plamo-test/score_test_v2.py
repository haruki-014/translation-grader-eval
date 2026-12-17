#!/usr/bin/env python3
"""
PLaMo 3 Translate 採点テスト v2（Apple Silicon の Mac 用）

v1 からの変更点
  - 比較器（逆翻訳と原文を比べる部分）を複数試して比べる
      minilm : paraphrase-multilingual-MiniLM-L12-v2（v1 と同じ埋め込み）
      e5     : multilingual-e5-small（小型の埋め込み）
      bge-m3 : BAAI/bge-m3（大型の埋め込み。ダウンロード約2GB）
      nli    : mDeBERTa-v3 多言語 NLI による「双方向の含意」判定
               原文→逆翻訳、逆翻訳→原文の両方で「含意」の確率を出し、小さい方を採用
  - 相対スコア：公式訳も逆翻訳し、「公式訳の点数」に対する比で判定（文ごとの基準値のずれ対策）
  - 評価：正しい訳と誤訳を分ける力（AUC）、最適な閾値での正解率、誤りの種類別の検出率
  - メモリ：PLaMo のピークと、比較器ごとのパラメータサイズ
  - 端末を想定し、PLaMo を解放してから比較器を読み込む（順番に載せる）

使い方
  pip install -U mlx-lm sacrebleu sentence-transformers transformers sentencepiece protobuf
  python score_test_v2.py samples_v2.csv
  python score_test_v2.py samples_v2.csv --comparators minilm e5 nli bge-m3
  python score_test_v2.py samples_v2.csv --model pfnet/plamo-3-translate-2b-MLX-4bit
"""
import argparse
import csv
import gc
import statistics
import time
from collections import defaultdict

DEFAULT_MODEL = "pfnet/plamo-3-translate-0.8b-MLX-4bit"
STOP_TOKENS = ("<|plamo:tag|>", "<|plamo:bos|>")

EMBEDDERS = {
    "minilm": ("sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", ""),
    "e5": ("intfloat/multilingual-e5-small", "query: "),
    "bge-m3": ("BAAI/bge-m3", ""),
}
NLI_MODEL = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
CORRECT_LABELS = {"reference_copy", "correct_variant"}


# ---------------------------------------------------------------- 翻訳（PLaMo）
def build_prompt(text, target_lang):
    """モデルカードの PFML3 形式。BOS は mlx-lm が自動で付ける。"""
    return (
        "<|plamo:tag|>dataset<|plamo:msg|>translation"
        f"<|plamo:tag|>input<|plamo:msg|>{text}"
        f"<|plamo:tag|>output<|plamo:key|>lang<|plamo:val|>{target_lang}<|plamo:msg|>"
    )


def back_translate_all(rows, model_id):
    import mlx.core as mx
    from mlx_lm import generate, load

    print(f"PLaMo 読み込み中: {model_id}")
    model, tok = load(
        model_id,
        tokenizer_config={"trust_remote_code": True},  # トークナイザー用（そのまま残す）
        trust_remote_code=True,                        # モデル構造用（追加）
    )
    reset = getattr(mx, "reset_peak_memory", None) or getattr(mx.metal, "reset_peak_memory", None)
    peak = getattr(mx, "get_peak_memory", None) or getattr(mx.metal, "get_peak_memory", None)

    def tr(text, lang):
        t0 = time.perf_counter()
        out = generate(model, tok, prompt=build_prompt(text, lang), max_tokens=256, verbose=False)
        dt = time.perf_counter() - t0
        for s in STOP_TOKENS:
            out = out.split(s)[0]
        return out.strip(), dt

    tr("Hello.", "ja")  # ウォームアップ（計測から外す）
    if reset:
        reset()

    ref_cache, times = {}, []
    for r in rows:
        key = (r["id"], r["reference"])
        if key not in ref_cache:
            ref_cache[key], _ = tr(r["reference"], r["src_lang"])
        r["back_reference"] = ref_cache[key]
        r["back_candidate"], dt = tr(r["candidate"], r["src_lang"])
        times.append(dt)
        print(f"  [{r['id']}:{r['label']}:{r.get('error_type') or '-'}] {r['back_candidate']}")

    stats = {
        "plamo_peak_gb": peak() / 1024**3 if peak else float("nan"),
        "sec_mean": statistics.mean(times),
        "sec_max": max(times),
    }
    del model, tok
    gc.collect()
    clear = getattr(mx, "clear_cache", None) or getattr(mx.metal, "clear_cache", None)
    if clear:
        clear()
    return stats


# ---------------------------------------------------------------- 比較器
def torch_device():
    import torch
    return "mps" if torch.backends.mps.is_available() else "cpu"


def param_stats(torch_model):
    n = sum(p.numel() for p in torch_model.parameters())
    size = sum(p.numel() * p.element_size() for p in torch_model.parameters())
    return n, size / 1024**3


class EmbeddingComparator:
    def __init__(self, name):
        from sentence_transformers import SentenceTransformer
        model_id, self.prefix = EMBEDDERS[name]
        self.name = name
        self.model = SentenceTransformer(model_id, device=torch_device())
        self.n_params, self.loaded_gb = param_stats(self.model)

    def score(self, a, b):
        e = self.model.encode([self.prefix + a, self.prefix + b], normalize_embeddings=True)
        return float(e[0] @ e[1])


class NLIComparator:
    name = "nli"

    def __init__(self):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self.torch = torch
        self.device = torch_device()
        self.tok = AutoTokenizer.from_pretrained(NLI_MODEL)
        self.model = AutoModelForSequenceClassification.from_pretrained(NLI_MODEL).to(self.device).eval()
        labels = {v.lower(): k for k, v in self.model.config.id2label.items()}
        self.entail_idx = labels["entailment"]
        self.n_params, self.loaded_gb = param_stats(self.model)

    def _entail(self, premise, hypothesis):
        x = self.tok(premise, hypothesis, return_tensors="pt", truncation=True).to(self.device)
        with self.torch.no_grad():
            probs = self.model(**x).logits.softmax(-1)[0]
        return float(probs[self.entail_idx])

    def score(self, a, b):
        return min(self._entail(a, b), self._entail(b, a))


def make_comparator(name):
    return NLIComparator() if name == "nli" else EmbeddingComparator(name)


# ---------------------------------------------------------------- 評価
def auc(correct_scores, wrong_scores):
    """正しい訳の点数が誤訳より高くなる確率（1.0 が理想、0.5 はでたらめ）。"""
    if not correct_scores or not wrong_scores:
        return float("nan")
    wins = 0.0
    for c in correct_scores:
        for w in wrong_scores:
            wins += 1.0 if c > w else 0.5 if c == w else 0.0
    return wins / (len(correct_scores) * len(wrong_scores))


def best_threshold(items, key):
    """「点数 < 閾値なら誤訳」と判定したときに正解率が最大になる閾値。"""
    values = sorted({x[key] for x in items})
    cands = [values[0] - 1e-9] + [(a + b) / 2 for a, b in zip(values, values[1:])] + [values[-1] + 1e-9]
    best = None
    for t in cands:
        miss = sum(1 for x in items if x["label"] not in CORRECT_LABELS and x[key] >= t)
        false_alarm = sum(1 for x in items if x["label"] in CORRECT_LABELS and x[key] < t)
        acc = 1 - (miss + false_alarm) / len(items)
        if best is None or acc > best["acc"]:
            best = {"t": t, "acc": acc, "miss": miss, "false_alarm": false_alarm}
    return best


def evaluate(rows, score_keys):
    lines = []
    wrong_total = sum(1 for r in rows if r["label"] not in CORRECT_LABELS)
    correct_total = len(rows) - wrong_total
    lines.append(f"件数: 正しい訳 {correct_total} / 誤訳 {wrong_total}")
    lines.append(f"{'スコア':24s} {'AUC':>6s} {'閾値':>7s} {'正解率':>7s} {'見逃し':>6s} {'誤検出':>6s}")
    best_by_key = {}
    for key in score_keys:
        c = [r[key] for r in rows if r["label"] in CORRECT_LABELS]
        w = [r[key] for r in rows if r["label"] not in CORRECT_LABELS]
        b = best_threshold(rows, key)
        best_by_key[key] = b
        lines.append(f"{key:24s} {auc(c, w):6.3f} {b['t']:7.3f} {b['acc']:7.1%} "
                     f"{b['miss']:4d}/{wrong_total} {b['false_alarm']:4d}/{correct_total}")

    lines.append("\n誤りの種類別の検出率（各スコアの最適閾値で判定）")
    types = sorted({r["error_type"] for r in rows if r["label"] not in CORRECT_LABELS and r["error_type"]})
    lines.append(f"{'種類':12s} " + " ".join(f"{k[:14]:>14s}" for k in score_keys))
    for et in types:
        xs = [r for r in rows if r["error_type"] == et]
        cells = []
        for key in score_keys:
            hit = sum(1 for r in xs if r[key] < best_by_key[key]["t"])
            cells.append(f"{hit}/{len(xs)}".rjust(14))
        lines.append(f"{et:12s} " + " ".join(cells))
    return "\n".join(lines)


# ---------------------------------------------------------------- メイン
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_path")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--comparators", nargs="+", default=["minilm", "e5", "nli"],
                    choices=["minilm", "e5", "bge-m3", "nli"])
    ap.add_argument("--out", default="results_v2.csv")
    ap.add_argument("--summary", default="summary_v2.txt")
    args = ap.parse_args()

    with open(args.csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r.setdefault("error_type", "")
        r["error_type"] = r["error_type"] or ""

    plamo = back_translate_all(rows, args.model)

    from sacrebleu.metrics import CHRF
    chrf = CHRF()
    for r in rows:
        r["chrf_vs_reference"] = round(chrf.sentence_score(r["candidate"], [r["reference"]]).score, 1)

    score_keys, mem_lines = [], []
    for name in args.comparators:
        print(f"比較器 読み込み中: {name}")
        comp = make_comparator(name)
        mem_lines.append(f"{name:8s} パラメータ {comp.n_params/1e6:6.0f}M  "
                         f"読み込み時 {comp.loaded_gb:.2f}GB  8bit換算 約{comp.n_params/1024**3:.2f}GB")
        for r in rows:
            s_cand = comp.score(r["source"], r["back_candidate"])
            s_ref = comp.score(r["source"], r["back_reference"])
            r[f"{name}_abs"] = round(s_cand, 4)
            r[f"{name}_rel"] = round(s_cand / s_ref, 4) if s_ref > 1e-6 else 0.0
        score_keys += [f"{name}_abs", f"{name}_rel"]
        del comp
        gc.collect()

    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    summary = [
        f"モデル: {args.model}",
        f"PLaMo ピークメモリ: {plamo['plamo_peak_gb']:.2f}GB / 逆翻訳 1文 平均 {plamo['sec_mean']:.2f}秒・最大 {plamo['sec_max']:.2f}秒（Mac）",
        "",
        "比較器のサイズ（端末では 8bit 量子化を想定）",
        *mem_lines,
        "",
        evaluate(rows, score_keys),
        "",
        "参考: chrF（原作表現の近さ）は正誤判定ではなく『個性』の軸。正誤の判定力の比較用に載せる",
        evaluate(rows, ["chrf_vs_reference"]).split("\n誤りの種類別")[0],
    ]
    text = "\n".join(summary)
    print("\n" + text)
    with open(args.summary, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"\n詳細: {args.out} / 要約: {args.summary}")


if __name__ == "__main__":
    main()
