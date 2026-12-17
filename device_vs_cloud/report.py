#!/usr/bin/env python3
"""端末側（PLaMo 0.8B＋NLI）と Haiku の結果を、同じ数え方で集計する。

  python report.py
出力：out/summary.md（主な表）、out/details.csv（1件ごとの突き合わせ）、out/examples.md（並べて読む例）

数え方（3つの帯に揃える）
  合格＝端末 0.5以上／Haiku 青・緑、要確認＝端末 0.1〜0.5／Haiku 黄、不合格＝端末 0.1未満／Haiku 赤
  見逃し          誤訳が合格
  誤検出（赤）     正しい訳が不合格
  誤検出（黄＋赤） 正しい訳が要確認か不合格
  AUC             正しい訳と誤訳を1つずつ選んだとき、正しい訳の点数のほうが高い割合（同点は0.5）
                  端末は NLI の点数、Haiku は重み付きの合計（3回の平均）
  Haiku の帯は3回の中央（2回なら重いほう）、色はその帯の中で最も多い色
"""
import argparse
import csv
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEV = {"pass": 0, "check": 1, "fail": 2}
BAND_JA = {"pass": "合格", "check": "要確認", "fail": "不合格"}
COLOR_BAND = {"blue": "pass", "green": "pass", "yellow": "check", "red": "fail"}
COLOR_JA = {"blue": "青", "green": "緑", "yellow": "黄", "red": "赤"}
KIND_JA = {
    "reference_copy": "公式訳そのまま", "correct_variant": "正しい言い換え", "mistranslation": "誤訳",
    "official_like": "公式訳に近い", "in_voice": "話者らしい訳", "flat": "平らな訳",
    "wrong_voice": "合わない口調", "meaning_error": "誤訳", "keeps_play": "しゃれを残した",
    "creative_play": "しゃれを作り直した", "drops_play": "しゃれを消した",
    "transliteration": "カタカナで音写", "literal_ok": "原文に忠実（公式訳の工夫なし）",
}
TRUTH_JA = {"correct": "正しい訳", "wrong": "誤訳", "ambiguous": "判断が分かれる"}
SET_JA = {"A": "セットA（正誤60件）", "B": "セットB（アリス26件）"}


def auc(pos, neg):
    if not pos or not neg:
        return float("nan")
    w = sum(1.0 if p > n else 0.5 if p == n else 0.0 for p in pos for n in neg)
    return w / (len(pos) * len(neg))


def load(args):
    with open(args.items, encoding="utf-8") as f:
        items = {r["item_id"]: r for r in csv.DictReader(f)}
    dev = {}
    if Path(args.device).exists():
        with open(args.device, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                for k in ("nli_abs", "nli_refch", "nli_max"):
                    r[k] = float(r[k])
                dev[r["item_id"]] = r
    meta = json.loads(Path(args.meta).read_text(encoding="utf-8")) if Path(args.meta).exists() else {}
    latest = {}
    if Path(args.haiku).exists():
        for line in Path(args.haiku).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not r.get("error"):
                latest[r["key"]] = r
    hk = defaultdict(list)
    for r in latest.values():
        hk[r["item_id"]].append(r)
    for v in hk.values():
        v.sort(key=lambda r: r["repeat"])
    return items, dev, meta, hk


def haiku_summary(runs):
    bands = sorted((COLOR_BAND[r["color"]] for r in runs), key=SEV.get)
    band = bands[len(bands) // 2]  # 中央。偶数なら重いほう
    colors = Counter(r["color"] for r in runs if COLOR_BAND[r["color"]] == band)
    return {
        "band": band, "color": colors.most_common(1)[0][0],
        "raw": statistics.mean(r["raw_total"] for r in runs),
        "same_band": len({COLOR_BAND[r["color"]] for r in runs}) == 1,
        "same_color": len({r["color"] for r in runs}) == 1,
        "colors": "".join(COLOR_JA[r["color"]] for r in runs),
    }


def counts(rows, band_of, score_of):
    c = [r for r in rows if r["truth"] == "correct"]
    w = [r for r in rows if r["truth"] == "wrong"]
    return {
        "n_correct": len(c), "n_wrong": len(w),
        "auc": auc([score_of(r) for r in c], [score_of(r) for r in w]),
        "miss": sum(band_of(r) == "pass" for r in w),
        "wrong_check": sum(band_of(r) == "check" for r in w),
        "fp_red": sum(band_of(r) == "fail" for r in c),
        "fp_yr": sum(band_of(r) != "pass" for r in c),
    }


def fmt_auc(x):
    return "—" if x != x else f"{x:.3f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=str(ROOT / "data" / "items.csv"))
    ap.add_argument("--device", default=str(ROOT / "out" / "device.csv"))
    ap.add_argument("--meta", default=str(ROOT / "out" / "device_meta.json"))
    ap.add_argument("--haiku", default=str(ROOT / "out" / "haiku.jsonl"))
    ap.add_argument("--outdir", default=str(ROOT / "out"))
    args = ap.parse_args()

    items, dev, meta, hk = load(args)
    hs = {k: haiku_summary(v) for k, v in hk.items() if v}
    n_runs = max((len(v) for v in hk.values()), default=0)
    common = [items[k] for k in items if k in dev and k in hs]
    if not common:
        raise SystemExit("端末側と Haiku の両方の結果がある件がありません。run_device.py と run_haiku.py を先に。")

    systems = [
        ("端末：PLaMo＋NLI max（本命）", lambda r: dev[r["item_id"]]["band_max"], lambda r: dev[r["item_id"]]["nli_max"]),
        ("端末：PLaMo＋NLI abs（第2回の方式）", lambda r: dev[r["item_id"]]["band_abs"], lambda r: dev[r["item_id"]]["nli_abs"]),
        (f"Haiku（{n_runs}回の中央）", lambda r: hs[r["item_id"]]["band"], lambda r: hs[r["item_id"]]["raw"]),
    ]

    L = ["# 端末AI（PLaMo 3 Translate 0.8B＋NLI）と Haiku 5.5 の比較", ""]
    L.append(f"- Haiku：{next(iter(hk.values()))[0]['model_id']}（claude -p 経由の参考値）、"
             f"プロンプト {next(iter(hk.values()))[0]['prompt_version']}、1件あたり最大{n_runs}回")
    if meta:
        L.append(f"- 端末：{meta['plamo_model']} ＋ {meta['nli_model']}")
    L.append("- 帯：合格＝端末0.5以上／青・緑、要確認＝端末0.1〜0.5／黄、不合格＝端末0.1未満／赤")
    L.append("")

    for s in ("A", "B"):
        rows = [r for r in common if r["set"] == s]
        if not rows:
            continue
        L += [f"## {SET_JA[s]}", ""]
        n_amb = sum(r["truth"] == "ambiguous" for r in rows)
        c0 = counts(rows, systems[0][1], systems[0][2])
        L.append(f"正しい訳 {c0['n_correct']}件・誤訳 {c0['n_wrong']}件"
                 + (f"（判断の分かれる {n_amb}件は主な数字から外し、下の表に別に示す）" if n_amb else ""))
        L += ["", "| 仕組み | AUC | 見逃し（誤訳→合格） | 誤訳→要確認 | 誤検出・赤（正しい訳→不合格） | 誤検出・黄＋赤 |",
              "|---|---|---|---|---|---|"]
        for name, bf, sf in systems:
            c = counts(rows, bf, sf)
            L.append(f"| {name} | {fmt_auc(c['auc'])} | {c['miss']}/{c['n_wrong']} | {c['wrong_check']}/{c['n_wrong']} "
                     f"| {c['fp_red']}/{c['n_correct']} | {c['fp_yr']}/{c['n_correct']} |")
        # Haiku の回ごとの幅
        if n_runs > 1:
            per = []
            for rep in range(n_runs):
                rr = [r for r in rows if len(hk[r["item_id"]]) > rep]
                per.append(counts(rr, lambda r, k=rep: COLOR_BAND[hk[r["item_id"]][k]["color"]],
                                  lambda r, k=rep: hk[r["item_id"]][k]["raw_total"]))
            rng = lambda key: f"{min(p[key] for p in per)}〜{max(p[key] for p in per)}"  # noqa: E731
            L.append(f"| （Haiku 1回ごとの幅） | {min(p['auc'] for p in per):.3f}〜{max(p['auc'] for p in per):.3f} "
                     f"| {rng('miss')} | {rng('wrong_check')} | {rng('fp_red')} | {rng('fp_yr')} |")
        L.append("")

        # 帯の内訳
        L += ["帯の内訳（件数）", "", "| 仕組み | 正解ラベル | 合格 | 要確認 | 不合格 |", "|---|---|---|---|---|"]
        for name, bf, _ in systems[:1] + systems[2:]:
            for t, tj in (("correct", "正しい訳"), ("wrong", "誤訳"), ("ambiguous", "判断が分かれる")):
                xs = [r for r in rows if r["truth"] == t]
                if xs:
                    cnt = Counter(bf(r) for r in xs)
                    L.append(f"| {name} | {tj} | {cnt['pass']} | {cnt['check']} | {cnt['fail']} |")
        L.append("")

        if s == "A":
            L += ["誤りの種類ごとの検出（誤訳が要確認か不合格になった件数）", "",
                  "| 種類 | " + " | ".join(n for n, _, _ in systems) + " |", "|---" * (len(systems) + 1) + "|"]
            for et in sorted({r["error_type"] for r in rows if r["truth"] == "wrong"}):
                xs = [r for r in rows if r["error_type"] == et]
                L.append(f"| {et} | " + " | ".join(f"{sum(bf(r) != 'pass' for r in xs)}/{len(xs)}"
                                                   for _, bf, _ in systems) + " |")
            L.append("")
        else:
            L += ["訳の種類ごとの帯（合格／要確認／不合格の件数）", "",
                  "| 種類 | 件数 | 端末（max） | Haiku |", "|---|---|---|---|"]
            for kind in dict.fromkeys(r["kind"] for r in rows):
                xs = [r for r in rows if r["kind"] == kind]
                def trio(bf):
                    c = Counter(bf(r) for r in xs)
                    return f"{c['pass']}／{c['check']}／{c['fail']}"
                L.append(f"| {KIND_JA.get(kind, kind)} | {len(xs)} | {trio(systems[0][1])} | {trio(systems[2][1])} |")
            L.append("")

        # 正しい訳を不合格にした例
        L += ["正しい訳を不合格（赤）にしたもの", ""]
        any_ = False
        for name, bf, _ in (systems[0], systems[2]):
            for r in rows:
                if r["truth"] == "correct" and bf(r) == "fail":
                    any_ = True
                    d = dev[r["item_id"]]
                    extra = (f"訳し戻し「{d['back_candidate']}」 max={d['nli_max']:.3f}" if name.startswith("端末")
                             else f"{hs[r['item_id']]['colors']}：{hk[r['item_id']][0]['rationale']}")
                    L.append(f"- {name}｜{r['item_id']}（{KIND_JA.get(r['kind'], r['kind'])}）「{r['candidate']}」→ {extra}")
        if not any_:
            L.append("- なし")
        L.append("")

    # 揺れ・資源
    L += ["## 揺れ・メモリ・時間", ""]
    if meta:
        L.append(f"- 端末：訳し戻しが{meta['repeats']}回とも同じだった件 {meta['deterministic_items']}/{meta['items']}")
    if n_runs > 1:
        rows = [r for r in common if len(hk[r["item_id"]]) >= 2]
        L.append(f"- Haiku：{n_runs}回で帯が揃った件 {sum(hs[r['item_id']]['same_band'] for r in rows)}/{len(rows)}、"
                 f"色まで揃った件 {sum(hs[r['item_id']]['same_color'] for r in rows)}/{len(rows)}")
    if meta:
        L.append(f"- 端末のメモリ：PLaMo の最大 {meta['plamo_peak_gb']:.2f}GB（枠 {meta['budget_gb']}GB）、"
                 f"NLI {meta['nli_params_m']}M パラメータ（読み込み時 {meta['nli_loaded_gb']:.2f}GB、8bit換算 約{meta['nli_8bit_gb']:.2f}GB）"
                 "。PLaMo を解放してから NLI を読み込む前提")
        L.append(f"- 端末の時間（M5 Mac）：訳し戻し 平均{meta['backtranslate_sec_mean']:.2f}秒・最大{meta['backtranslate_sec_max']:.2f}秒、"
                 f"NLI 1件 平均{meta['nli_sec_mean_per_item']:.2f}秒（2方向×2経路）。スマホではこれより遅い")
    lat = [r["latency_s"] for v in hk.values() for r in v]
    if lat:
        lat.sort()
        tin = statistics.mean(r["input_tokens"] for v in hk.values() for r in v)
        tout = statistics.mean(r["output_tokens"] for v in hk.values() for r in v)
        L.append(f"- Haiku：1回 中央値{statistics.median(lat):.1f}秒・95%点{lat[int(len(lat) * 0.95) - 1]:.1f}秒（CLI の起動を含む）、"
                 f"入力 平均{tin:.0f}・出力 平均{tout:.0f}トークン（CLI の分を含む）")
    L.append("")

    # 結論の下書き
    a = [r for r in common if r["set"] == "A"]
    if a:
        d = counts(a, systems[0][1], systems[0][2])
        h = counts(a, systems[2][1], systems[2][2])
        L += ["## 結論の下書き（数字だけ。解釈は検証ログで）", "",
              f"- セットAの正しい訳{d['n_correct']}件のうち、不合格（赤）にしたのは 端末 {d['fp_red']}件・Haiku {h['fp_red']}件、"
              f"要確認か不合格にしたのは 端末 {d['fp_yr']}件・Haiku {h['fp_yr']}件",
              f"- 誤訳{d['n_wrong']}件の見逃し：端末 {d['miss']}件・Haiku {h['miss']}件。AUC：端末 {fmt_auc(d['auc'])}・Haiku {fmt_auc(h['auc'])}"]
    b = [r for r in common if r["set"] == "B" and r["truth"] == "correct"]
    if b:
        L.append(f"- セットBの意味の正しい訳{len(b)}件のうち、要確認か不合格：端末 "
                 f"{sum(systems[0][1](r) != 'pass' for r in b)}件・Haiku {sum(systems[2][1](r) != 'pass' for r in b)}件")
    L.append("")

    out = Path(args.outdir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.md").write_text("\n".join(L), encoding="utf-8")

    # 1件ごとの突き合わせ
    with open(out / "details.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["item_id", "set", "truth", "kind", "error_type", "candidate", "back_candidate",
                    "nli_abs", "nli_refch", "nli_max", "device_band", "haiku_colors", "haiku_band", "haiku_raw_mean"])
        for r in common:
            d, h = dev[r["item_id"]], hs[r["item_id"]]
            w.writerow([r["item_id"], r["set"], r["truth"], r["kind"], r["error_type"], r["candidate"],
                        d["back_candidate"], d["nli_abs"], d["nli_refch"], d["nli_max"], d["band_max"],
                        h["colors"], h["band"], round(h["raw"], 1)])

    # 並べて読む例：端末と Haiku で帯が食い違った件
    E = ["# 端末と Haiku で判定が食い違った訳", "",
         "端末は色（帯）しか出せない。Haiku は理由と改善案を出す。", "",
         "セットBの公式訳は、ルイス・キャロル 著、大久保ゆう 訳『アリスはふしぎの国で』"
         "（青空文庫 https://www.aozora.gr.jp/cards/001393/card57320.html 、CC BY 4.0 "
         "https://creativecommons.org/licenses/by/4.0/deed.ja ）から文を抜き出したもの。", ""]
    for r in common:
        d, h = dev[r["item_id"]], hs[r["item_id"]]
        if d["band_max"] == h["band"]:
            continue
        first = hk[r["item_id"]][0]
        imp = first["improvements"][0]["suggestion"] if first["improvements"] else "（なし）"
        truth_ja = TRUTH_JA[r["truth"]]
        E += [f"## {r['item_id']}（{KIND_JA.get(r['kind'], r['kind'])}、正解：{truth_ja}）",
              f"- 原文：{r['source']}", f"- 公式訳：{r['reference']}", f"- 学習者の訳：{r['candidate']}",
              f"- 端末：{BAND_JA[d['band_max']]}（max={d['nli_max']:.3f}）。訳し戻し「{d['back_candidate']}」",
              f"- Haiku：{BAND_JA[h['band']]}（{h['colors']}、{first['total']}点）。{first['rationale']}",
              f"  - 改善案：{imp}", ""]
    (out / "examples.md").write_text("\n".join(E), encoding="utf-8")
    print("\n".join(L))
    print(f"\n→ {out / 'summary.md'}, {out / 'details.csv'}, {out / 'examples.md'}")


if __name__ == "__main__":
    main()
