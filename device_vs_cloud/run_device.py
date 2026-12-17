#!/usr/bin/env python3
"""端末側（当時の案）：PLaMo 3 Translate 0.8B で訳し戻し → NLI で意味を比べる。Apple Silicon の Mac で実行。

訳し戻しと NLI の中身は ../plamo-test/score_test_v2.py をそのまま使う（第2・3回と同じコード）。
  1. PLaMo を読み込み、全件を訳し戻す（学習者の訳と公式訳。公式訳は文ごとに1回）→ 解放
     --repeats 2 なら2回訳し戻し、同じ結果になるか（決定的か）を確かめる
  2. NLI（mDeBERTa-v3）を読み込み、両方向の含意の小さい方を点数にする
       abs   : 原文 ↔ 学習者の訳の訳し戻し（第2回の方式）
       refch : 公式訳の訳し戻し ↔ 学習者の訳の訳し戻し（第3回で追加）
       max   : abs と refch の大きい方（本命）
  3. 点数を帯に分ける：0.5以上＝合格、0.1以上0.5未満＝要確認、0.1未満＝不合格

  source ~/Desktop/test/.venv/bin/activate      # mlx-lm・torch・transformers 入りの環境
  python run_device.py                          # data/items.csv の全件（セットA・B）
  python run_device.py --sets A --limit 10      # 一部だけ

出力：out/device.csv（1件ごと）、out/device_meta.json（メモリ・時間・モデル）
"""
import argparse
import csv
import gc
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LO, HI = 0.1, 0.5


def band(score: float) -> str:
    return "pass" if score >= HI else "check" if score >= LO else "fail"


def load_items(path, sets, limit):
    with open(path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["set"] in sets]
    return rows[:limit] if limit else rows


def to_plamo_rows(items):
    """score_test_v2.back_translate_all が読む形に直す（id は公式訳を共有する単位）。"""
    return [{"id": r["sentence"], "reference": r["reference"], "candidate": r["candidate"],
             "src_lang": r["src_lang"], "label": r["kind"], "error_type": r["error_type"],
             "item_id": r["item_id"]} for r in items]


def run(items, model_id, repeats, back_translate_all, nli_factory):
    """訳し戻し（repeats 回）→ NLI。関数を引数で受け取り、テストでは偽物に差し替える。"""
    runs, bt_stats = [], []
    for i in range(repeats):
        print(f"\n=== 訳し戻し {i + 1}/{repeats} ===")
        rows = to_plamo_rows(items)
        bt_stats.append(back_translate_all(rows, model_id))
        runs.append(rows)
        gc.collect()

    first = runs[0]
    same = [all(run[k]["back_candidate"] == first[k]["back_candidate"] for run in runs)
            for k in range(len(first))]

    print("\nNLI 読み込み中")
    nli = nli_factory()
    nli_times = []
    out = []
    for it, pr, ok in zip(items, first, same):
        t0 = time.perf_counter()
        s_abs = nli.score(it["source"], pr["back_candidate"])
        s_refch = nli.score(pr["back_reference"], pr["back_candidate"])
        nli_times.append(time.perf_counter() - t0)
        s_max = max(s_abs, s_refch)
        out.append({
            "item_id": it["item_id"], "set": it["set"], "sentence": it["sentence"],
            "truth": it["truth"], "kind": it["kind"], "error_type": it["error_type"],
            "candidate": it["candidate"],
            "back_reference": pr["back_reference"], "back_candidate": pr["back_candidate"],
            "deterministic": ok,
            "nli_abs": round(s_abs, 4), "nli_refch": round(s_refch, 4), "nli_max": round(s_max, 4),
            "band_abs": band(s_abs), "band_refch": band(s_refch), "band_max": band(s_max),
        })

    meta = {
        "plamo_model": model_id,
        "nli_model": getattr(nli, "model_name", "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"),
        "repeats": repeats,
        "plamo_peak_gb": max(s["plamo_peak_gb"] for s in bt_stats),
        "backtranslate_sec_mean": statistics.mean(s["sec_mean"] for s in bt_stats),
        "backtranslate_sec_max": max(s["sec_max"] for s in bt_stats),
        "nli_sec_mean_per_item": statistics.mean(nli_times),   # 2方向×2経路＝NLI 4回分
        "nli_sec_max_per_item": max(nli_times),
        "nli_params_m": round(getattr(nli, "n_params", 0) / 1e6),
        "nli_loaded_gb": round(getattr(nli, "loaded_gb", 0.0), 3),
        "nli_8bit_gb": round(getattr(nli, "n_params", 0) / 1024**3, 3),
        "deterministic_items": sum(same),
        "items": len(same),
        "budget_gb": 1.0,
    }
    return out, meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=str(ROOT / "data" / "items.csv"))
    ap.add_argument("--sets", nargs="+", default=["A", "B"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--repeats", type=int, default=2, help="訳し戻しを何回して、同じ結果か確かめるか")
    ap.add_argument("--model", default="pfnet/plamo-3-translate-0.8b-MLX-4bit")
    ap.add_argument("--plamo-test", default=str(ROOT.parent / "plamo-test"))
    ap.add_argument("--out", default=str(ROOT / "out" / "device.csv"))
    ap.add_argument("--meta", default=str(ROOT / "out" / "device_meta.json"))
    args = ap.parse_args()

    sys.path.insert(0, args.plamo_test)
    from score_test_v2 import NLI_MODEL, NLIComparator, back_translate_all  # noqa: E402

    def nli_factory():
        c = NLIComparator()
        c.model_name = NLI_MODEL
        return c

    items = load_items(args.items, args.sets, args.limit)
    print(f"{len(items)}件（セット {' '.join(args.sets)}）")
    out, meta = run(items, args.model, args.repeats, back_translate_all, nli_factory)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    Path(args.meta).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nPLaMo ピークメモリ {meta['plamo_peak_gb']:.2f}GB（枠 {meta['budget_gb']}GB）"
          f" / 訳し戻し 平均{meta['backtranslate_sec_mean']:.2f}秒 / NLI 1件 平均{meta['nli_sec_mean_per_item']:.2f}秒"
          f" / 訳し戻しが毎回同じ {meta['deterministic_items']}/{meta['items']}件")
    print(f"→ {args.out}, {args.meta}")


if __name__ == "__main__":
    main()
