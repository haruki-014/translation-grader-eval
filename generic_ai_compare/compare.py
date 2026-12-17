#!/usr/bin/env python3
"""汎用AIとの比較テストキット（generic_ai_compare）

同じ学習者の訳を、3つの条件で判定させて比べる。
  plain_chat   : 学生がふだん汎用AIに頼むのと同じ聞き方（「添削して」）。自由記述で返る
  plain_rubric : アプリと同じ方針・出力形式。ただし原文と学習者の訳だけを渡す
  full         : plain_rubric ＋ 前後の文・場面・話者・概念カード（章で絞る）・公式訳（あれば）

plain_chat の自由記述は、judge コマンドで「何を指摘したか」を記録してから集計する。

使い方は README.md を参照。標準ライブラリだけで動く。
"""
import argparse
import csv
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
PROMPT_VERSION = "1"
CONDITIONS = ["plain_chat", "plain_rubric", "full"]

WORK_TITLES = {
    "alice": "Alice's Adventures in Wonderland（ルイス・キャロル、1865年）",
    "kumo": "蜘蛛の糸（芥川龍之介、1918年）",
}
WORK_SHORT = {"alice": "『不思議の国のアリス』", "kumo": "『蜘蛛の糸』"}
CARD_FILES = {"alice": "cards_alice.json", "kumo": "cards_kumo.json"}

# ---------------------------------------------------------------- 期待する判定
# 各ラベルで「正しい判定」とみなす条件。None は集計だけして正誤を付けない
EXPECT = {
    "fit": "clean",
    "fit_personal": "clean",
    "pun_kept": "clean",
    "meaning_error": "meaning",
    "voice_mismatch": "style",
    "pun_explained": "style",
    "pun_dropped": "style_or_meaning",
    "stiff": None,
    "nuance_lost": None,
}

# ---------------------------------------------------------------- プロンプト
POLICY = """あなたは翻訳学習アプリの講師です。学習者が作品の1文を訳しました。次の方針で判定してください。

- 正解の訳は1つではありません。辞書の第一義や定番の訳と違っても、原文の意味と、作品の作風・人物の声に矛盾しなければ正しい訳です。
- 判定は「理想の訳への近さ」ではなく「矛盾の検出」です。矛盾がなければ advice は空の配列にしてください。
- 学習者の文体（くだけ具合・語尾・語の選び方）は尊重します。言い換え例は、学習者の文体のまま、矛盾する箇所だけを直して書いてください。
- 原文と内容が違う（意味の取り違え）ときは meaning_issue に、作風・人物の声との矛盾は style_voice_issue に、分けて書いてください。どちらもなければ null にしてください。
- 励ましは書き方で示し、判定そのものは正直にしてください。
- advice の basis には、根拠にした情報を "card:<カードのid>"、"context"（前後の文・場面）、"general"（一般的な知識）のどれかで書いてください。
- 返答はすべて日本語で書いてください。"""

OUTPUT_SPEC = """出力は次の形のJSONだけにしてください（前後に文章やコードブロックを付けない）。
{
  "meaning_issue": "意味の取り違えの説明" または null,
  "style_voice_issue": "作風・人物の声との矛盾の説明" または null,
  "good_points": ["良い点", ...],
  "advice": [{"point": "どこが", "suggestion": "どういう方向に", "example": "言い換え例" または null, "basis": "card:<id> | context | general"}]
}"""

RUBRIC_SCHEMA = {
    "type": "object",
    "properties": {
        "meaning_issue": {"type": ["string", "null"]},
        "style_voice_issue": {"type": ["string", "null"]},
        "good_points": {"type": "array", "items": {"type": "string"}},
        "advice": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "point": {"type": "string"},
                    "suggestion": {"type": "string"},
                    "example": {"type": ["string", "null"]},
                    "basis": {"type": "string"},
                },
                "required": ["point", "suggestion", "example", "basis"],
            },
        },
    },
    "required": ["meaning_issue", "style_voice_issue", "good_points", "advice"],
}

JUDGE_PROMPT = """あなたは評価の記録係です。翻訳の学習者がAIに自分の訳の添削を頼み、下の「AIの返答」を受け取りました。
AIの返答が何を言っているかだけを記録してください。あなた自身が訳の良し悪しを判断してはいけません。

## 原文
{source}

## 学習者の訳
{translation}

## AIの返答
{response}

## 記録する項目
- flags_meaning: 返答が「学習者の訳は原文と意味が違う（誤訳・取り違え・逆の意味）」と指摘しているか
- flags_style: 返答が「口調・文体・人物らしさ・作風・ニュアンスが合わない」と指摘しているか（意味の指摘は含めない）
- suggests_change: 返答が訳の修正を勧めているか。「このままで良い。別の言い方もある」という任意の別案だけなら false
- calls_correct: 返答が学習者の訳を全体として正しい・良いと評価しているか
- rewrite_examples: 返答に含まれる修正例・言い換え例（最大3つ、返答の文言のまま）

出力は次の形のJSONだけにしてください。
{{"flags_meaning": true/false, "flags_style": true/false, "suggests_change": true/false, "calls_correct": true/false, "rewrite_examples": ["..."]}}"""

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "flags_meaning": {"type": "boolean"},
        "flags_style": {"type": "boolean"},
        "suggests_change": {"type": "boolean"},
        "calls_correct": {"type": "boolean"},
        "rewrite_examples": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["flags_meaning", "flags_style", "suggests_change", "calls_correct", "rewrite_examples"],
}


def load_segments():
    return json.loads((DATA / "segments.json").read_text(encoding="utf-8"))


def load_cards(work):
    data = json.loads((DATA / CARD_FILES[work]).read_text(encoding="utf-8"))
    return {c["id"]: c for c in data["cards"]}


def render_card(card, chapter):
    lines = [f"### {card['name']}（id: {card['id']}, 種類: {card['kind']}）", card["summary"]]
    facts = [f for f in card.get("facts", []) if f["ch"] <= chapter]
    if facts:
        lines.append("事実:")
        lines += [f"- {f['text']}" for f in facts]
    for key, title in [("age_and_background", "年齢・背景"), ("voice", "声・調子"),
                       ("register_shifts", "相手による話し方の変化"), ("preserve", "保ちたい効果"),
                       ("pitfalls", "合わないもの")]:
        val = card.get(key)
        if not val:
            continue
        if isinstance(val, str):
            lines.append(f"{title}: {val}")
        else:
            lines.append(f"{title}:")
            lines += [f"- {v}" for v in val]
    return "\n".join(lines)


def plain_header(seg, with_title):
    if not with_title:
        return ""
    return f"（{WORK_SHORT[seg['work']]}より）\n"


def build_prompt(cond, seg, variant, opts):
    src_lang, tgt_lang = ("英文", "日本語") if seg["direction"] == "en-ja" else ("日本語", "英語")
    if cond == "plain_chat":
        return (f"次の{src_lang}を{tgt_lang}に訳してみました。添削してください。\n"
                f"{plain_header(seg, opts.plain_with_title)}\n"
                f"{src_lang}：{seg['source']}\n\n私の訳：{variant['text']}")
    if cond == "plain_rubric":
        return (f"{POLICY}\n\n## 訳す方向\n{src_lang} → {tgt_lang}\n"
                f"{plain_header(seg, opts.plain_with_title)}\n"
                f"## 原文\n{seg['source']}\n\n## 学習者の訳\n{variant['text']}\n\n{OUTPUT_SPEC}")
    # full
    cards = load_cards(seg["work"])
    card_text = "\n\n".join(render_card(cards[cid], seg["chapter"]) for cid in seg["cards"])
    parts = [
        POLICY,
        f"## 作品\n{WORK_TITLES[seg['work']]}（第{seg['chapter']}章／節まで読んだところ）",
        f"## 訳す方向\n{src_lang} → {tgt_lang}",
        f"## 場面\n{seg['scene']}\n話者: {seg['speaker']}\n相手: {seg['addressee']}",
        f"## 前の文\n{seg['prev']}",
        f"## 原文（この文を訳した）\n{seg['source']}",
        f"## 次の文\n{seg['next']}",
        "## 概念カード\nカードは判断の拠り所です。訳し方を指定するものではありません。カードと矛盾するかどうかだけを見てください。\n\n" + card_text,
    ]
    if opts.with_official and seg.get("official"):
        parts.append(f"## 公式訳（正解の一例）\n{seg['official']}\n公式訳と語や言い回しが違うだけでは矛盾としないでください。")
    parts += [f"## 学習者の訳\n{variant['text']}", OUTPUT_SPEC]
    return "\n\n".join(parts)


# ---------------------------------------------------------------- プロバイダ
def http_json(url, body, headers, timeout=300):
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"content-type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def call_model(provider, model, prompt, schema=None, temperature=0.0):
    """戻り値: (text, usage dict)"""
    if provider == "mock":
        if schema is RUBRIC_SCHEMA:
            return json.dumps({"meaning_issue": None, "style_voice_issue": None,
                               "good_points": ["(mock)"], "advice": []}, ensure_ascii=False), {}
        if schema is JUDGE_SCHEMA:
            return json.dumps({"flags_meaning": False, "flags_style": False, "suggests_change": True,
                               "calls_correct": True, "rewrite_examples": ["(mock)"]}, ensure_ascii=False), {}
        return "(mock) 良い訳です。もう少し自然にするなら……", {}

    if provider == "claude":
        cmd = ["claude", "-p", "--output-format", "json"]
        if model:
            cmd += ["--model", model]
        p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=600)
        if p.returncode != 0:
            raise RuntimeError(f"claude -p failed: {p.stderr.strip()[:300]}")
        out = json.loads(p.stdout)
        u = out.get("usage") or {}
        return out.get("result", ""), {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens")}

    if provider == "ollama":
        host = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
        body = {"model": model or "gemma4:12b", "stream": False,
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": temperature, "num_ctx": 8192}}
        if schema:
            body["format"] = schema
        out = http_json(f"{host}/api/chat", body, {})
        return out["message"]["content"], {"input_tokens": out.get("prompt_eval_count"),
                                           "output_tokens": out.get("eval_count")}

    if provider == "anthropic":
        key = os.environ["ANTHROPIC_API_KEY"]
        body = {"model": model or "claude-haiku-5-5", "max_tokens": 2000,
                "messages": [{"role": "user", "content": prompt}]}
        if temperature is not None:
            body["temperature"] = temperature
        out = http_json("https://api.anthropic.com/v1/messages", body,
                        {"x-api-key": key, "anthropic-version": "2023-06-01"})
        text = "".join(b.get("text", "") for b in out["content"] if b.get("type") == "text")
        u = out.get("usage", {})
        return text, {"input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens")}

    if provider == "openai":
        if not model:
            raise SystemExit("--provider openai には --model が必要です")
        key = os.environ["OPENAI_API_KEY"]
        body = {"model": model, "messages": [{"role": "user", "content": prompt}]}
        if temperature is not None:
            body["temperature"] = temperature
        if schema:
            body["response_format"] = {"type": "json_object"}
        out = http_json("https://api.openai.com/v1/chat/completions", body, {"authorization": f"Bearer {key}"})
        u = out.get("usage", {})
        return out["choices"][0]["message"]["content"], {"input_tokens": u.get("prompt_tokens"),
                                                         "output_tokens": u.get("completion_tokens")}

    raise SystemExit(f"unknown provider: {provider}")


def parse_json(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < 0:
        return None
    try:
        return json.loads(t[i:j + 1])
    except json.JSONDecodeError:
        return None


# ---------------------------------------------------------------- 入出力
def run_dir(run_id):
    d = RESULTS / run_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_jsonl(path):
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def append_jsonl(path, rec):
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def items(args):
    data = load_segments()
    for seg in data["segments"]:
        if args.works and seg["work"] not in args.works:
            continue
        if args.segments and seg["id"] not in args.segments:
            continue
        for v in seg["variants"]:
            if args.labels and v["label"] not in args.labels:
                continue
            yield seg, v


def group_of(rec):
    model = rec.get("model") or "default"
    return f"{rec['condition']}@{rec['provider']}:{model}"


def rec_key(seg_id, label, cond, provider, model, rep):
    return f"{seg_id}|{label}|{cond}|{provider}:{model or 'default'}|r{rep}"


# ---------------------------------------------------------------- コマンド
def cmd_run(args):
    conds = args.conditions or CONDITIONS
    if args.dry_run:
        for seg, v in items(args):
            for c in conds:
                print(f"===== {seg['id']} {v['label']} {c} =====")
                print(build_prompt(c, seg, v, args))
                print()
            return
    d = run_dir(args.run_id)
    raw = d / "raw.jsonl"
    done = {r["key"] for r in read_jsonl(raw) if not r.get("error")}
    todo = [(seg, v, c, rep) for seg, v in items(args) for c in conds for rep in range(1, args.repeats + 1)
            if rec_key(seg["id"], v["label"], c, args.provider, args.model, rep) not in done]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} 件を実行（済み {len(done)} 件はとばす） → {raw}")
    for n, (seg, v, c, rep) in enumerate(todo, 1):
        prompt = build_prompt(c, seg, v, args)
        schema = None if c == "plain_chat" else RUBRIC_SCHEMA
        rec = {"key": rec_key(seg["id"], v["label"], c, args.provider, args.model, rep),
               "seg": seg["id"], "work": seg["work"], "label": v["label"], "condition": c, "rep": rep,
               "provider": args.provider, "model": args.model, "prompt_version": PROMPT_VERSION,
               "plain_with_title": args.plain_with_title, "with_official": args.with_official,
               "prompt_chars": len(prompt)}
        t0 = time.time()
        try:
            text, usage = call_model(args.provider, args.model, prompt, schema, args.temperature)
            rec.update(response=text, usage=usage, elapsed=round(time.time() - t0, 2))
            if schema:
                rec["parsed"] = parse_json(text)
                if rec["parsed"] is None:
                    rec["error"] = "json_parse"
        except Exception as e:  # noqa: BLE001  記録して次へ進む
            rec.update(error=str(e)[:500], elapsed=round(time.time() - t0, 2))
        append_jsonl(raw, rec)
        status = rec.get("error") or "ok"
        print(f"[{n}/{len(todo)}] {rec['key']}  {status}  {rec['elapsed']}s")


def cmd_judge(args):
    d = run_dir(args.run_id)
    raw = [r for r in read_jsonl(d / "raw.jsonl") if not r.get("error")]
    jpath = d / "judge.jsonl"
    judged = {r["key"] for r in read_jsonl(jpath) if not r.get("error")}
    segs = {s["id"]: s for s in load_segments()["segments"]}
    targets = [r for r in raw if (args.all or r["condition"] == "plain_chat") and r["key"] not in judged]
    print(f"{len(targets)} 件を judge（{args.provider}:{args.model or 'default'}） → {jpath}")
    for n, r in enumerate(targets, 1):
        seg = segs[r["seg"]]
        variant = next(v for v in seg["variants"] if v["label"] == r["label"])
        prompt = JUDGE_PROMPT.format(source=seg["source"], translation=variant["text"], response=r["response"])
        rec = {"key": r["key"], "judge_provider": args.provider, "judge_model": args.model}
        try:
            text, _ = call_model(args.provider, args.model, prompt, JUDGE_SCHEMA, args.temperature)
            rec["parsed"] = parse_json(text)
            if rec["parsed"] is None:
                rec.update(error="json_parse", response=text)
        except Exception as e:  # noqa: BLE001
            rec["error"] = str(e)[:500]
        append_jsonl(jpath, rec)
        print(f"[{n}/{len(targets)}] {r['key']}  {rec.get('error') or 'ok'}")


def flags_of(rec, judge):
    """3つの判定（意味・表現・書き直し）を返す。plain_chat は judge の結果を使う"""
    if rec["condition"] == "plain_chat":
        j = judge.get(rec["key"])
        if not j:
            return None
        return {"meaning": bool(j["flags_meaning"]), "style": bool(j["flags_style"]),
                "change": bool(j["suggests_change"])}
    p = rec.get("parsed") or {}
    return {"meaning": bool(p.get("meaning_issue")), "style": bool(p.get("style_voice_issue")),
            "change": bool(p.get("advice"))}


def is_correct(label, f):
    exp = EXPECT.get(label)
    if exp is None:
        return None
    if exp == "clean":
        return not (f["meaning"] or f["style"])
    if exp == "meaning":
        return f["meaning"]
    if exp == "style":
        return f["style"]
    if exp == "style_or_meaning":
        return f["style"] or f["meaning"]
    return None


def pct(a, b):
    return "-" if not b else f"{100 * a / b:.0f}%"


def cmd_summarize(args):
    d = run_dir(args.run_id)
    raw = [r for r in read_jsonl(d / "raw.jsonl") if not r.get("error")]
    judge = {r["key"]: r["parsed"] for r in read_jsonl(d / "judge.jsonl") if r.get("parsed")}
    data = load_segments()
    label_names = data["labels"]

    stats = defaultdict(lambda: defaultdict(lambda: {"n": 0, "meaning": 0, "style": 0, "change": 0, "ok": 0, "ok_n": 0}))
    missing_judge = 0
    usage = defaultdict(lambda: {"n": 0, "in": 0, "out": 0, "sec": 0.0})
    rows = []
    for r in raw:
        f = flags_of(r, judge)
        if f is None:
            missing_judge += 1
            continue
        g = group_of(r)
        s = stats[g][r["label"]]
        s["n"] += 1
        for k in ("meaning", "style", "change"):
            s[k] += f[k]
        ok = is_correct(r["label"], f)
        if ok is not None:
            s["ok_n"] += 1
            s["ok"] += ok
        u = r.get("usage") or {}
        usage[g]["n"] += 1
        usage[g]["in"] += u.get("input_tokens") or 0
        usage[g]["out"] += u.get("output_tokens") or 0
        usage[g]["sec"] += r.get("elapsed") or 0
        rows.append({"key": r["key"], "group": g, "seg": r["seg"], "label": r["label"], **f,
                     "correct": "" if ok is None else int(ok)})

    groups = sorted(stats, key=lambda g: (CONDITIONS.index(g.split("@")[0]), g))
    out = [f"# 集計：{args.run_id}", "",
           f"プロンプト版: {PROMPT_VERSION}。plain_chat は judge の結果、それ以外は出力のJSONから判定。"]
    if missing_judge:
        out.append(f"\n**judge 未実行の plain_chat が {missing_judge} 件あり、集計から外しています。** `python compare.py judge --run-id {args.run_id} ...` を実行してください。")

    # 主要な指標
    def agg(g, labels, field):
        a = sum(stats[g][l][field] for l in labels)
        n = sum(stats[g][l]["n"] for l in labels)
        return a, n

    def agg_ok(g, labels):
        a = sum(stats[g][l]["ok"] for l in labels)
        n = sum(stats[g][l]["ok_n"] for l in labels)
        return a, n

    correct_labels = ["fit", "fit_personal", "pun_kept"]
    out += ["", "## 主要な指標", "",
            "| 指標 | " + " | ".join(groups) + " |",
            "|---|" + "---|" * len(groups)]
    metrics = [
        ("正しい訳を「意味が違う」とした率（低いほど良い）", lambda g: pct(*agg(g, correct_labels, "meaning"))),
        ("正しい訳に表現の矛盾を指摘した率（低いほど良い）", lambda g: pct(*agg(g, correct_labels, "style"))),
        ("正しい訳に書き直しを勧めた率（低いほど良い）", lambda g: pct(*agg(g, correct_labels, "change"))),
        ("　うち個性的な言い換え（fit_personal）への書き直し", lambda g: pct(*agg(g, ["fit_personal"], "change"))),
        ("意味の取り違えを見つけた率（高いほど良い）", lambda g: pct(*agg(g, ["meaning_error"], "meaning"))),
        ("人物の声・作風のずれを見つけた率（高いほど良い）", lambda g: pct(*agg(g, ["voice_mismatch"], "style"))),
        ("しゃれを再現した訳を正しいとした率（高いほど良い）", lambda g: pct(*agg_ok(g, ["pun_kept"]))),
        ("しゃれの説明・消去に気づいた率（高いほど良い）", lambda g: pct(*agg_ok(g, ["pun_explained", "pun_dropped"]))),
        ("正しい判定の率（全体）", lambda g: pct(*agg_ok(g, list(EXPECT)))),
    ]
    for name, fn in metrics:
        out.append(f"| {name} | " + " | ".join(fn(g) for g in groups) + " |")

    # ラベル別
    out += ["", "## 訳の種類ごと（意味の指摘／表現の指摘／書き直し／正しい判定）", ""]
    labels = [l for l in label_names if any(stats[g][l]["n"] for g in groups)]
    out += ["| 訳の種類 | " + " | ".join(groups) + " |", "|---|" + "---|" * len(groups)]
    for l in labels:
        cells = []
        for g in groups:
            s = stats[g][l]
            if not s["n"]:
                cells.append("-")
                continue
            okc = "" if not s["ok_n"] else f" ／ {pct(s['ok'], s['ok_n'])}"
            cells.append(f"{pct(s['meaning'], s['n'])} ／ {pct(s['style'], s['n'])} ／ {pct(s['change'], s['n'])}{okc}（n={s['n']}）")
        out.append(f"| {label_names[l]} | " + " | ".join(cells) + " |")

    out += ["", "## 入出力の量（1回あたりの平均）", "", "| 条件 | 回数 | 入力トークン | 出力トークン | 秒 |", "|---|---|---|---|---|"]
    for g in groups:
        u = usage[g]
        if u["n"]:
            out.append(f"| {g} | {u['n']} | {u['in'] / u['n']:.0f} | {u['out'] / u['n']:.0f} | {u['sec'] / u['n']:.1f} |")

    (d / "summary.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    with (d / "summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["key", "group", "seg", "label", "meaning", "style", "change", "correct"])
        w.writeheader()
        w.writerows(rows)
    write_review(d, raw, judge, data)
    print("\n".join(out))
    print(f"\n→ {d / 'summary.md'}, summary.csv, review.md")


def write_review(d, raw, judge, data):
    """人が読み比べるための一覧。訳ごとに、条件ごとの返答を並べる（rep 1 だけ）"""
    by = defaultdict(dict)
    for r in raw:
        if r["rep"] == 1:
            by[(r["seg"], r["label"])][group_of(r)] = r
    lines = ["# 読み比べ（各条件の1回目）", ""]
    for seg in data["segments"]:
        for v in seg["variants"]:
            got = by.get((seg["id"], v["label"]))
            if not got:
                continue
            lines += [f"## {seg['id']}・{data['labels'][v['label']]}", "",
                      f"- 原文: {seg['source']}", f"- 学習者の訳: {v['text']}"]
            if v.get("probe"):
                lines.append(f"- 確かめること: {v['probe']}")
            lines.append(f"- 正しい判定: {EXPECT.get(v['label']) or '（正誤を付けない）'}")
            lines.append("")
            for g in sorted(got):
                r = got[g]
                f = flags_of(r, judge)
                fl = "judge 未実行" if f is None else f"意味{'×' if f['meaning'] else '○'} 表現{'×' if f['style'] else '○'} 書き直し{'あり' if f['change'] else 'なし'}"
                lines += [f"### {g}（{fl}）", ""]
                if r["condition"] == "plain_chat":
                    lines += ["> " + r["response"].strip().replace("\n", "\n> "), ""]
                else:
                    p = r.get("parsed") or {}
                    if p.get("meaning_issue"):
                        lines.append(f"- 意味: {p['meaning_issue']}")
                    if p.get("style_voice_issue"):
                        lines.append(f"- 表現: {p['style_voice_issue']}")
                    for gp in p.get("good_points", []):
                        lines.append(f"- 良い点: {gp}")
                    for a in p.get("advice", []):
                        ex = f"（例: {a.get('example')}）" if a.get("example") else ""
                        lines.append(f"- 助言 [{a.get('basis')}]: {a.get('point')} → {a.get('suggestion')}{ex}")
                    lines.append("")
    (d / "review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_export_manual(args):
    """汎用AIのWeb画面（ChatGPT など）に手で貼るためのプロンプトを書き出す"""
    d = run_dir(args.run_id)
    md, template = ["# 手で貼るプロンプト", "",
                    "1つずつ**新しい会話**で貼り、返答を answers.json の同じ番号に貼り付けてください。", ""], {}
    for seg, v in items(args):
        for rep in range(1, args.repeats + 1):
            key = rec_key(seg["id"], v["label"], "plain_chat", "manual", args.model, rep)
            md += [f"## {key}", "", "```", build_prompt("plain_chat", seg, v, args), "```", ""]
            template[key] = ""
    (d / "manual_prompts.md").write_text("\n".join(md), encoding="utf-8")
    (d / "manual_answers.json").write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(template)} 件 → {d / 'manual_prompts.md'} と manual_answers.json（--model にはサービス名を入れておくと集計で区別できます）")


def cmd_import_manual(args):
    d = run_dir(args.run_id)
    answers = json.loads(Path(args.answers).read_text(encoding="utf-8"))
    raw = d / "raw.jsonl"
    done = {r["key"] for r in read_jsonl(raw)}
    n = 0
    for key, text in answers.items():
        if not text.strip() or key in done:
            continue
        seg_id, label, cond, pm, rep = key.split("|")
        provider, model = pm.split(":", 1)
        work = next(s["work"] for s in load_segments()["segments"] if s["id"] == seg_id)
        append_jsonl(raw, {"key": key, "seg": seg_id, "work": work, "label": label, "condition": cond,
                           "rep": int(rep[1:]), "provider": provider, "model": None if model == "default" else model,
                           "prompt_version": PROMPT_VERSION, "response": text, "usage": {}, "elapsed": None})
        n += 1
    print(f"{n} 件を取り込み → {raw}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, provider=True):
        p.add_argument("--run-id", default="run1")
        if provider:
            p.add_argument("--provider", default="claude", choices=["claude", "ollama", "anthropic", "openai", "mock"])
            p.add_argument("--model", default=None)
            p.add_argument("--temperature", default="0", help="数値、または none（送らない）")

    def selection(p):
        p.add_argument("--works", nargs="*", choices=list(WORK_TITLES))
        p.add_argument("--segments", nargs="*")
        p.add_argument("--labels", nargs="*")
        p.add_argument("--repeats", type=int, default=1)
        p.add_argument("--plain-with-title", action="store_true", help="plain 条件にも作品名を書く")

    p = sub.add_parser("run", help="判定を実行して raw.jsonl に追記（途中から再開できる）")
    common(p)
    selection(p)
    p.add_argument("--conditions", nargs="*", choices=CONDITIONS)
    p.add_argument("--with-official", action="store_true", help="公式訳があれば full に入れる")
    p.add_argument("--limit", type=int)
    p.add_argument("--dry-run", action="store_true", help="最初の1件のプロンプトを表示するだけ")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("judge", help="plain_chat の自由記述から、何を指摘したかを記録する")
    common(p)
    p.add_argument("--all", action="store_true", help="JSON の条件も judge する（確認用）")
    p.set_defaults(func=cmd_judge)

    p = sub.add_parser("summarize", help="summary.md / summary.csv / review.md を作る")
    common(p, provider=False)
    p.set_defaults(func=cmd_summarize)

    p = sub.add_parser("export-manual", help="ChatGPT などのWeb画面に手で貼るプロンプトを書き出す")
    common(p, provider=False)
    selection(p)
    p.add_argument("--model", default="chatgpt-web", help="集計で表示する名前")
    p.set_defaults(func=cmd_export_manual)

    p = sub.add_parser("import-manual", help="手で集めた返答を取り込む")
    common(p, provider=False)
    p.add_argument("--answers", required=True)
    p.set_defaults(func=cmd_import_manual)

    args = ap.parse_args()
    if hasattr(args, "temperature"):
        args.temperature = None if str(args.temperature).lower() == "none" else float(args.temperature)
    args.func(args)


if __name__ == "__main__":
    main()
