#!/usr/bin/env python3
"""クラウド側（擬似 Bedrock）：Haiku 5.5 にルーブリックで採点させる。点数と色は grader.py が計算する。

送り先は claude -p（Claude Code のヘッドレスモード、Pro プランの利用枠）。
Bedrock の Converse と同じ形で依頼を組み、claude_cli_adapter.py が claude -p 用に変換する。

  python run_haiku.py                       # 全件 × 3回（セットA 60件・B 26件 → 258回）
  python run_haiku.py --limit 4 --repeats 1 # 疎通確認
  python run_haiku.py --sets A              # セットAだけ

途中で止めても、もう一度実行すれば済んだ分はとばす（out/haiku.jsonl に追記）。
"""
import argparse
import concurrent.futures as cf
import csv
import json
import threading
from pathlib import Path

import grader

ROOT = Path(__file__).resolve().parent


def load_items(path, sets, limit):
    with open(path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["set"] in sets]
    return rows[:limit] if limit else rows


def key_of(item_id, rep, model_id):
    return f"{item_id}|r{rep}|{model_id}|{grader.PROMPT_VERSION}"


def done_keys(path):
    keys = set()
    if Path(path).exists():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not r.get("error"):
                keys.add(r["key"])
    return keys


def run_all(items, client, model_id, repeats, out_path, workers=2, feedback_lang="ja"):
    done = done_keys(out_path)
    jobs = [(it, rep) for it in items for rep in range(repeats)
            if key_of(it["item_id"], rep, model_id) not in done]
    print(f"実行 {len(jobs)}件（済み {len(done)}件はとばす）")
    lock = threading.Lock()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)

    def one(job):
        it, rep = job
        rec = {"key": key_of(it["item_id"], rep, model_id), "item_id": it["item_id"],
               "repeat": rep, "model_id": model_id, "prompt_version": grader.PROMPT_VERSION}
        try:
            rec.update(grader.assess(client, model_id, it["source"], it["reference"], it["candidate"],
                                     it["src_lang"], it["tgt_lang"], feedback_lang))
        except Exception as e:  # noqa: BLE001  失敗も記録し、再実行でやり直す
            rec["error"] = f"{type(e).__name__}: {e}"
        with lock, open(out_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec

    errors = 0
    tin = tout = ok = 0
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        for i, rec in enumerate(ex.map(one, jobs), 1):
            if rec.get("error"):
                errors += 1
                print(f"[{i}/{len(jobs)}] {rec['item_id']} r{rec['repeat']} 失敗: {rec['error'][:150]}")
            else:
                ok += 1
                tin += rec["input_tokens"]
                tout += rec["output_tokens"]
                print(f"[{i}/{len(jobs)}] {rec['item_id']} r{rec['repeat']} {rec['color']:6s} {rec['total']:3d}点 "
                      f"({rec['latency_s']}秒, 入力{rec['input_tokens']}・出力{rec['output_tokens']}トークン)")
    print(f"終了。失敗 {errors}件（もう一度実行すると失敗分だけやり直す）")
    if ok:
        full = len(items) * repeats
        print(f"今回の使用：{ok}回で 入力 {tin:,}・出力 {tout:,} トークン"
              f"（1回あたり 入力 {tin // ok:,}・出力 {tout // ok:,}）")
        print(f"この割合で全{full}回なら：入力 約{tin * full // ok:,}・出力 約{tout * full // ok:,} トークン")
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default=str(ROOT / "data" / "items.csv"))
    ap.add_argument("--sets", nargs="+", default=["A", "B"])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--workers", type=int, default=2, help="同時に呼ぶ数（利用枠を考えて2まで）")
    ap.add_argument("--model", default="jp.anthropic.claude-haiku-5-5",
                    help="Bedrock の書き方。claude -p には claude-haiku-5-5 として渡る")
    ap.add_argument("--out", default=str(ROOT / "out" / "haiku.jsonl"))
    args = ap.parse_args()

    from claude_cli_adapter import ClaudeCliConverseAdapter
    items = load_items(args.items, args.sets, args.limit)
    run_all(items, ClaudeCliConverseAdapter(), args.model, args.repeats, args.out, min(args.workers, 2))


if __name__ == "__main__":
    main()
