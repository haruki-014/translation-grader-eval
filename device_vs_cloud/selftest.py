#!/usr/bin/env python3
"""偽の PLaMo・NLI・claude -p で、データ作成 → 端末側 → Haiku 側 → 集計 を通しで動かす（MLX も Claude も不要）。

  python selftest.py
数字は偽物なので意味はない。スクリプトがつながって最後まで動くかだけを確かめる。
結果は out_selftest/ に出し、本番の out/ には触らない。
"""
import csv
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as NS

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "out_selftest"
sys.path.insert(0, str(ROOT))

import grader  # noqa: E402
import report  # noqa: E402
import run_device  # noqa: E402
import run_haiku  # noqa: E402
from claude_cli_adapter import ClaudeCliConverseAdapter  # noqa: E402

random.seed(0)


# ---- 1. 点数と色の計算（過去の出力と同じになるか）
assert round(grader.compute_raw({"accuracy": 4, "completeness": 4, "fluency": 4})) == 100
assert round(grader.compute_raw({"accuracy": 4, "completeness": 4, "fluency": 3})) == 94
assert round(grader.compute_raw({"accuracy": 1, "completeness": 4, "fluency": 4})) == 62
assert grader.compute_color({"accuracy": 4, "completeness": 4}, "close") == "blue"
assert grader.compute_color({"accuracy": 3, "completeness": 3}, "distinct") == "green"
assert grader.compute_color({"accuracy": 2, "completeness": 4}, "close") == "yellow"
assert grader.compute_color({"accuracy": 1, "completeness": 4}, "close") == "red"
assert grader.compute_display_total(62.5, "red") == 59 and grader.compute_display_total(94, "green") == 94
print("1 点数と色 OK")

# ---- 2. データ
OUT.mkdir(exist_ok=True)
items_csv = OUT / "items.csv"
subprocess.run([sys.executable, str(ROOT / "prepare_data.py"), "--out", str(items_csv)], check=True)
items = run_device.load_items(items_csv, ["A", "B"], 0)
truth = {r["candidate"]: r["truth"] for r in items}
assert len(items) == 86
print("2 データ OK")


# ---- 3. 端末側（偽の訳し戻しと NLI）
def fake_back_translate_all(rows, model_id):
    for r in rows:
        r["back_reference"] = f"REF:{r['reference']}"
        t = truth[r["candidate"]]
        r["back_candidate"] = ("SAME" if t == "correct" and random.random() > 0.2 else f"DIFF:{r['candidate']}")
    return {"plamo_peak_gb": 0.98, "sec_mean": 0.1, "sec_max": 0.15}


class FakeNLI:
    n_params, loaded_gb, model_name = 279_000_000, 0.52, "fake-nli"

    def score(self, a, b):
        return 0.9 if b == "SAME" or a == b else random.choice([0.02, 0.3])


dev_rows, meta = run_device.run(items, "fake-plamo", 2, fake_back_translate_all, FakeNLI)
with open(OUT / "device.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(dev_rows[0].keys()))
    w.writeheader()
    w.writerows(dev_rows)
(OUT / "device_meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
assert {r["band_max"] for r in dev_rows} <= {"pass", "check", "fail"}
print("3 端末側 OK")


# ---- 4. Haiku 側（偽の claude -p。たまに崩れた応答を返し、再試行を通す）
def fake_cli(args, prompt, timeout):
    assert args[:2] == ["--model", "claude-haiku-5-5"] and "--system-prompt" in args
    sp = args[args.index("--system-prompt") + 1]
    assert "ルーブリック" in sp and '"accuracy"' in sp
    cand = prompt.split("<learner_translation>")[1].split("</learner_translation>")[0]
    t = truth[cand]
    lv = {"correct": (4, 4, random.choice([3, 4])), "wrong": (random.choice([1, 2]), 3, 4),
          "ambiguous": (2, 3, 3)}[t]
    d = {k: {"level": v, "reason": "テスト"} for k, v in zip(["accuracy", "completeness", "fluency"], lv)}
    d.update(closeness={"value": random.choice(["close", "distinct"]), "note": "テスト"},
             rationale="テストの根拠", improvements=[{"issue": "x", "suggestion": "テストの改善案"}])
    text = json.dumps(d, ensure_ascii=False) if random.random() > 0.1 else "すみません、採点できません"
    return NS(returncode=0, stdout=json.dumps({"result": text, "usage": {"input_tokens": 900, "output_tokens": 400}}),
              stderr="")


hk_path = OUT / "haiku.jsonl"
hk_path.unlink(missing_ok=True)
run_haiku.run_all(items, ClaudeCliConverseAdapter(runner=fake_cli), "jp.anthropic.claude-haiku-5-5", 3, hk_path)
run_haiku.run_all(items, ClaudeCliConverseAdapter(runner=fake_cli), "jp.anthropic.claude-haiku-5-5", 3, hk_path)  # 失敗分のやり直し
print("4 Haiku 側 OK")

# ---- 5. 集計
sys.argv = ["report.py", "--items", str(items_csv), "--device", str(OUT / "device.csv"),
            "--meta", str(OUT / "device_meta.json"), "--haiku", str(hk_path), "--outdir", str(OUT)]
report.main()
s = (OUT / "summary.md").read_text(encoding="utf-8")
assert "セットA" in s and "セットB" in s and "結論の下書き" in s
print("\n5 集計 OK → out_selftest/summary.md")
if "--keep" not in sys.argv:
    shutil.rmtree(OUT)
