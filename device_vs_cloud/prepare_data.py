#!/usr/bin/env python3
"""比較に使う例文を1つの CSV（data/items.csv）にまとめる。

  セットA：正誤の60件。plamo-test/samples_v2.csv の2か所を直したもの（下の FIXES）
  セットB：アリス第1章の26件（英→日、公式訳は大久保ゆう訳）。data/alice_items.json から

  python prepare_data.py
  python prepare_data.py --set-a ../plamo-test/samples_v2.csv --set-b data/alice_items.json

出力の列
  item_id   訳ごとのID（A01-1、B-T1a など）
  set       A / B
  sentence  文ごとのID（同じ原文・公式訳を共有する単位。公式訳の訳し戻しはこの単位で1回）
  src_lang, tgt_lang, source, reference, candidate
  truth     correct（意味が正しい）／wrong（誤訳）／ambiguous（判断が分かれる。主な数字から外す）
  kind      訳の種類（reference_copy・correct_variant・mistranslation・in_voice など）
  error_type  誤訳の種類（セットAのみ）
"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# 例文側の問題だった2か所（検証ログ第4回）。どちらも正しい訳として扱うため、文を直す
FIXES = [
    # 「十分遅れて」は じゅっぷん／じゅうぶん の両方に読める → 数字で書く
    {"field": "source", "id": "12",
     "old": "彼は約束の時間に十分遅れて、謝りもしなかった。",
     "new": "彼は約束の時間に10分遅れて、謝りもしなかった。"},
    # 「古書店」は中古本の店の意味で old bookstore とずれる → 正しい言い換えに直す
    {"field": "candidate", "id": "7",
     "old": "半世紀続いた古書店が、昨年の冬に店を閉じた。",
     "new": "半世紀続いた老舗の本屋が、昨年の冬に店を閉じた。"},
]

# セットBの訳の種類 → 意味の正誤
B_TRUTH = {
    "meaning_error": "wrong",
    "drops_play": "ambiguous",       # しゃれを消し、前後の文と食い違う（意味の誤りとも言える）
    "transliteration": "ambiguous",  # カタカナの音写（意味が伝わらないとも言える）
}

FIELDS = ["item_id", "set", "sentence", "src_lang", "tgt_lang", "source", "reference",
          "candidate", "truth", "kind", "error_type"]


def load_set_a(path):
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    applied = [0] * len(FIXES)
    for r in rows:
        for i, fx in enumerate(FIXES):
            if r["id"] == fx["id"] and r[fx["field"]] == fx["old"]:
                r[fx["field"]] = fx["new"]
                applied[i] += 1
    for fx, n in zip(FIXES, applied):
        if n == 0:
            raise SystemExit(f"修正が当たりませんでした（元のファイルが想定と違う）: id{fx['id']} {fx['old']}")

    out, seq = [], {}
    for r in rows:
        sid = f"A{int(r['id']):02d}"
        seq[sid] = seq.get(sid, 0) + 1
        out.append({
            "item_id": f"{sid}-{seq[sid]}", "set": "A", "sentence": sid,
            "src_lang": r["src_lang"], "tgt_lang": r["tgt_lang"],
            "source": r["source"], "reference": r["reference"], "candidate": r["candidate"],
            "truth": "correct" if r["label"] in ("reference_copy", "correct_variant") else "wrong",
            "kind": r["label"], "error_type": r.get("error_type") or "",
        })
    return out


def load_set_b(path):
    meta = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for it in meta["items"]:
        for v in it["variants"]:
            out.append({
                "item_id": f"B-{v['id']}", "set": "B", "sentence": f"B-{it['id']}",
                "src_lang": "en", "tgt_lang": "ja",
                "source": it["source"], "reference": it["official"], "candidate": v["text"],
                "truth": B_TRUTH.get(v["label"], "correct"),
                "kind": v["label"], "error_type": "",
            })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set-a", default=str(ROOT.parent / "plamo-test" / "samples_v2.csv"))
    ap.add_argument("--set-b", default=str(ROOT / "data" / "alice_items.json"))
    ap.add_argument("--out", default=str(ROOT / "data" / "items.csv"))
    args = ap.parse_args()

    rows = load_set_a(args.set_a) + load_set_b(args.set_b)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    for s in ("A", "B"):
        xs = [r for r in rows if r["set"] == s]
        counts = {t: sum(1 for r in xs if r["truth"] == t) for t in ("correct", "wrong", "ambiguous")}
        print(f"セット{s}: {len(xs)}件 {counts}")
    print(f"→ {args.out}")


if __name__ == "__main__":
    main()
