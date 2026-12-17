"""クラウド採点（公式訳あり）：ルーブリック・JSON Schema・点数と色の計算。

要件定義書の G-03・G-04 と企画骨子の色の決め方に沿って作り直したもの。
以前の feedback_client.py は見つからなかったため、次から再構成した。
  - ルーブリックの観点：accuracy・completeness・fluency（0〜4）、closeness（close／distinct）
  - 色：accuracy と completeness がともに3以上 → 青（close）／緑（distinct）、ともに2以上 → 黄、それ以外 → 赤
  - 点数の重み：accuracy 0.5・completeness 0.25・fluency 0.25（過去の出力 4,4,4=100、1,4,4=62、4,4,3=94 などを再現）
  - 表示の点数は色の帯に収める（赤0〜59・黄60〜79・緑と青80〜100）
  - 文字数の制限：reason 60字、rationale 120字、改善点は各100字・最大3件

LLM は段階だけを返し、点数と色はこのコードで計算する。呼び出しは Bedrock の Converse と同じ形の
client.converse(**params) で行い、送り先は差し替える（claude_cli_adapter.py など）。
"""
from __future__ import annotations

import time

PROMPT_VERSION = "1"
TOOL_NAME = "submit_assessment"
LANG_NAMES = {"ja": "日本語", "en": "英語"}
WEIGHTS = {"accuracy": 0.5, "completeness": 0.25, "fluency": 0.25}
BANDS = {"red": (0, 59), "yellow": (60, 79), "green": (80, 100), "blue": (80, 100)}

RUBRIC = """あなたは翻訳学習アプリの採点者です。学習者が文学作品や文章の1文を訳しました。
原文・公式訳・学習者の訳を読み、下のルーブリックで段階を判定して、submit_assessment で返してください。

# 前提
- 公式訳は「正解の一例」です。唯一の正解ではありません。公式訳と語や語順が違うだけでは減点しないでください。
- 意味の正しさは「原文」と比べて判断します。公式訳は、原文の意味を確かめる手がかりとして使います。
- 点数や色はアプリが計算します。あなたは段階だけを返してください。

# ルーブリック
## accuracy（意味の正しさ：原文の内容が正しく伝わっているか）
- 4：原文の意味が正しく伝わっている
- 3：意味は正しい。ニュアンスにごく小さな差があるだけ
- 2：大筋は合っているが、一部に意味のずれがある
- 1：主要な意味がずれている（否定・主語・数・時制・意味の反転など）
- 0：原文とほぼ関係がない

## completeness（漏れのなさ：原文の情報が過不足なく入っているか）
- 4：漏れも付け足しもない
- 3：意味に影響しない、ごく小さな省略や補い（語順の都合など）だけ
- 2：意味に関わる情報の一部が抜けている、または原文にない情報が足されている
- 1：重要な部分が抜けている、または大きく付け足されている
- 0：大半が抜けている

## fluency（自然さ：訳した先の言語として自然に読めるか）
- 4：自然に読める
- 3：ほぼ自然
- 2：ぎこちない箇所がある
- 1：不自然で読みにくい
- 0：文として成り立っていない

## closeness（公式訳への近さ。正誤とは無関係。訳者の個性を示すための判定）
- close：語の選び方や構文が公式訳に近い
- distinct：公式訳とは違う言い回しを選んでいる

# 書き方
- すべての文章はフィードバックの言語で書く
- 各観点の reason は60字以内
- rationale は採点全体の根拠を120字以内で
- improvements は具体的な直し方を最大3件、各100字以内。誤りがない場合は、表現をさらに良くする提案を1件まで（なければ空でよい）
- 公式訳と語が違うだけのことを改善点に挙げない。一般的な心がけ（「辞書を引きましょう」など）を改善点に入れない
- 公式訳の丸写しは勧めない。学習者の言葉を活かした直し方を示す
- 励ます調子で書き、人格を否定するような表現は使わない
"""

_LEVEL = {"type": "integer", "enum": [0, 1, 2, 3, 4]}
_CRITERION = {
    "type": "object",
    "properties": {"level": _LEVEL, "reason": {"type": "string"}},
    "required": ["level", "reason"],
}
TOOL_SCHEMA = {
    "type": "object",
    "properties": {
        "accuracy": _CRITERION,
        "completeness": _CRITERION,
        "fluency": _CRITERION,
        "closeness": {
            "type": "object",
            "properties": {
                "value": {"type": "string", "enum": ["close", "distinct"]},
                "note": {"type": "string"},
            },
            "required": ["value", "note"],
        },
        "rationale": {"type": "string"},
        "improvements": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {"issue": {"type": "string"}, "suggestion": {"type": "string"}},
                "required": ["issue", "suggestion"],
            },
        },
    },
    "required": ["accuracy", "completeness", "fluency", "closeness", "rationale", "improvements"],
}


class AssessmentError(Exception):
    """LLM の応答が想定した形でなかったとき（1回だけ再試行したあと）。"""


# ------------------------------------------------------------------ 点数と色（決定的）
def compute_raw(levels: dict) -> float:
    """重み付きの合計（0〜100、丸めない）。AUC にはこれを使う。"""
    return sum(levels[k] * w for k, w in WEIGHTS.items()) / (4 * sum(WEIGHTS.values())) * 100


def compute_color(levels: dict, closeness: str) -> str:
    a, c = levels["accuracy"], levels["completeness"]
    if a >= 3 and c >= 3:
        return "blue" if closeness == "close" else "green"
    if a >= 2 and c >= 2:
        return "yellow"
    return "red"


def compute_display_total(raw: float, color: str) -> int:
    """表示用の点数：色の帯の中に収める。"""
    lo, hi = BANDS[color]
    return int(min(max(round(raw), lo), hi))


# ------------------------------------------------------------------ 依頼の組み立て
def build_user_message(source, reference, candidate, src_lang, tgt_lang, feedback_lang="ja") -> str:
    return "\n".join([
        "<task>",
        f"原文の言語: {LANG_NAMES.get(src_lang, src_lang)}",
        f"訳文の言語: {LANG_NAMES.get(tgt_lang, tgt_lang)}",
        f"フィードバックの言語: {LANG_NAMES.get(feedback_lang, feedback_lang)}",
        f"<source>{source}</source>",
        f"<official_translation>{reference}</official_translation>",
        f"<learner_translation>{candidate}</learner_translation>",
        "</task>",
    ])


def build_params(model_id, user_text) -> dict:
    """Bedrock の Converse API と同じ形の引数。"""
    return {
        "modelId": model_id,
        "system": [{"text": RUBRIC}],
        "messages": [{"role": "user", "content": [{"text": user_text}]}],
        "inferenceConfig": {"maxTokens": 2000, "temperature": 0},
        "toolConfig": {
            "tools": [{"toolSpec": {"name": TOOL_NAME, "description": "採点結果を返す",
                                    "inputSchema": {"json": TOOL_SCHEMA}}}],
            "toolChoice": {"tool": {"name": TOOL_NAME}},
        },
    }


def _validate(d) -> str | None:
    if not isinstance(d, dict):
        return "JSON オブジェクトではない"
    for k in ("accuracy", "completeness", "fluency"):
        v = d.get(k)
        if not isinstance(v, dict) or v.get("level") not in (0, 1, 2, 3, 4):
            return f"{k}.level が 0〜4 ではない"
    cl = d.get("closeness")
    if not isinstance(cl, dict) or cl.get("value") not in ("close", "distinct"):
        return "closeness.value が close／distinct ではない"
    if not isinstance(d.get("improvements", []), list):
        return "improvements が配列ではない"
    return None


def assess(client, model_id, source, reference, candidate, src_lang, tgt_lang, feedback_lang="ja") -> dict:
    """1件を採点する。応答が崩れていたら1回だけ再試行し、だめなら AssessmentError。"""
    params = build_params(model_id, build_user_message(source, reference, candidate,
                                                       src_lang, tgt_lang, feedback_lang))
    last = "応答なし"
    tin = tout = 0
    t0 = time.perf_counter()
    for _ in range(2):
        resp = client.converse(**params)
        usage = resp.get("usage") or {}
        tin += usage.get("inputTokens", 0)
        tout += usage.get("outputTokens", 0)
        content = (resp.get("output") or {}).get("message", {}).get("content", [])
        tool = next((c["toolUse"] for c in content if "toolUse" in c), None)
        if tool is None:
            last = "ツールの呼び出しがない: " + " ".join(c.get("text", "") for c in content)[:200]
            continue
        err = _validate(tool["input"])
        if err:
            last = err
            continue
        d = tool["input"]
        levels = {k: d[k]["level"] for k in ("accuracy", "completeness", "fluency")}
        raw = compute_raw(levels)
        color = compute_color(levels, d["closeness"]["value"])
        return {
            "levels": levels,
            "reasons": {k: d[k].get("reason", "") for k in levels},
            "closeness": d["closeness"]["value"],
            "closeness_note": d["closeness"].get("note", ""),
            "raw_total": round(raw, 2),
            "total": compute_display_total(raw, color),
            "color": color,
            "rationale": d.get("rationale", ""),
            "improvements": d.get("improvements", []),
            "input_tokens": tin,
            "output_tokens": tout,
            "latency_s": round(time.perf_counter() - t0, 2),
        }
    raise AssessmentError(last)
