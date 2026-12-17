#!/usr/bin/env python3
"""
v3: NLI の比べ方を変えて再採点する（PLaMo は再実行しない。results_v2.csv を読み直すだけ）

v2 の NLI は「原文 ↔ 学習者の訳の逆翻訳」を比べていた。
この方式だと、PLaMo の逆翻訳の揺れ（favor→kindness など）や、原文自体のあいまいさ
（「十分遅れて」＝じゅっぷん／じゅうぶん、主語の省略）まで減点してしまい、
公式訳そのままの訳が不合格になる例が出た。

v3 で追加する比べ方
  nli_refch : 「公式訳の逆翻訳 ↔ 学習者の訳の逆翻訳」の双方向含意
              → 両方とも同じ PLaMo を通っているので、逆翻訳の揺れが打ち消し合う
              → 公式訳が原文のあいまいさを解消した「基準」になる
  nli_max   : nli_abs と nli_refch の大きい方（どちらかの経路で含意が成り立てば正しいとみなす）

あわせて、点数を3つの帯（合格／要確認／不合格）に分けたときの内訳を出す。
「要確認」はクラウドのフィードバックAIに最終判断を任せる想定。

使い方（score_test_v2.py と同じフォルダで）
  python rescore_v3.py results_v2.csv
  python rescore_v3.py results_v2.csv --lo 0.1 --hi 0.5
"""
import argparse
import csv

from score_test_v2 import CORRECT_LABELS, NLIComparator, evaluate

NUMERIC = ["chrf_vs_reference", "minilm_abs", "minilm_rel", "e5_abs", "e5_rel", "nli_abs", "nli_rel"]


def zone_report(rows, key, lo, hi):
    lines = [f"\n[{key}] 帯の内訳（不合格 < {lo} ≦ 要確認 < {hi} ≦ 合格）"]
    for zone, test in (("合格", lambda v: v >= hi),
                       ("要確認", lambda v: lo <= v < hi),
                       ("不合格", lambda v: v < lo)):
        ok = [r for r in rows if r["label"] in CORRECT_LABELS and test(r[key])]
        ng = [r for r in rows if r["label"] not in CORRECT_LABELS and test(r[key])]
        lines.append(f"  {zone:4s} 正しい訳 {len(ok):2d}件 / 誤訳 {len(ng):2d}件")
        # 問題になる組み合わせだけ中身を出す
        if zone == "合格" and ng:
            lines += [f"      ⚠ 誤訳が合格: id{r['id']} {r['error_type']} {r[key]:.3f} {r['candidate']}" for r in ng]
        if zone == "不合格" and ok:
            lines += [f"      ⚠ 正しい訳が不合格: id{r['id']} {r['label']} {r[key]:.3f} {r['candidate']}" for r in ok]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_path")
    ap.add_argument("--lo", type=float, default=0.1)
    ap.add_argument("--hi", type=float, default=0.5)
    ap.add_argument("--out", default="results_v3.csv")
    ap.add_argument("--summary", default="summary_v3.txt")
    args = ap.parse_args()

    with open(args.csv_path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["error_type"] = r.get("error_type") or ""
        for k in NUMERIC:
            if k in r and r[k] != "":
                r[k] = float(r[k])

    print("NLI 読み込み中")
    nli = NLIComparator()
    for r in rows:
        r["nli_refch"] = round(nli.score(r["back_reference"], r["back_candidate"]), 4)
        r["nli_max"] = round(max(r["nli_abs"], r["nli_refch"]), 4)

    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    keys = ["nli_abs", "nli_refch", "nli_max"]
    text = evaluate(rows, keys)
    for k in keys:
        text += "\n" + zone_report(rows, k, args.lo, args.hi)
    print("\n" + text)
    with open(args.summary, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"\n詳細: {args.out} / 要約: {args.summary}")


if __name__ == "__main__":
    main()
