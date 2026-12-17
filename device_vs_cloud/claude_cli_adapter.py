"""
Claude Code のヘッドレスモード（claude -p）で採点するための変換役（Pro / Max プランの範囲で使う）
（alice_concept_test の claude_cli_adapter.py と同じもの）

Bedrock の Converse と同じ形で依頼を受け取り、プロンプトに直して claude -p に渡し、
返ってきた JSON を Bedrock の応答の形に戻す。点数と色の計算は本番と同じコードを通る。

本番（Bedrock / API）との違い ── 結果を読むときの注意
  - temperature を 0 に固定できない → 安定性（毎回同じ結果になるか）は本番より悪く出やすい
  - ツールの使用を強制できない → 「JSONだけを返して」とプロンプトで頼む。形が崩れたら1回だけ再試行
  - --system-prompt で Claude Code 既定の指示を置き換えているが、完全に同じ条件にはならない
  → この版で確かめるのは主に「フィードバック文の質」と「正誤の大まかな判別」

準備
  Claude Code をインストールし、Pro プランのアカウントでログイン済みであること（claude を一度起動して確認）
  ANTHROPIC_API_KEY が設定されていると、サブスクではなく API 課金になるので外しておく
  思考（thinking）は MAX_THINKING_TOKENS=0 で切って呼ぶ（CLAUDE_CLI_THINKING=1 で有効のまま）
"""
import json
import os
import subprocess
import tempfile

FLAG_SETS = {
    # 既定：Claude Code の既定のシステムプロンプトを採点用に置き換え、1ターンで終える
    # --tools "" と --strict-mcp-config で、Claude Code の道具（Bash・Read など）や MCP の説明を送らない。
    # これがないと、使わない道具の説明だけで1回あたり約1.8万トークン増え、Pro の利用枠を早く消費する
    "full": lambda system, model: ["--model", model, "--output-format", "json",
                                   "--system-prompt", system, "--max-turns", "1",
                                   "--tools", "", "--strict-mcp-config"],
    # 上の2つのオプションでエラーになる場合の予備
    "notools-off": lambda system, model: ["--model", model, "--output-format", "json",
                                          "--system-prompt", system, "--max-turns", "1"],
    # 古い版などで上のオプションが使えないとき：システムプロンプトも本文に含める
    "minimal": lambda system, model: ["--model", model, "--output-format", "json"],
}

JSON_INSTRUCTION = """
# 出力形式（厳守）
ツールは使わず、次の JSON Schema に従う JSON オブジェクトを1つだけ出力してください。
前後に説明文やコードブロックの記号（```）を付けないでください。

{schema}
"""


def extract_json(text: str):
    """応答の文字列から JSON オブジェクトを取り出す。コードブロックや前置きがあっても拾う。"""
    if not text:
        return None
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    start, end = t.find("{"), t.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(t[start:end + 1])
    except json.JSONDecodeError:
        return None


def _run_cli(args, prompt, timeout):
    # プロジェクトの CLAUDE.md などを読み込ませないよう、空の作業フォルダで実行する
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    # 思考（thinking）を切る。本番の Converse 呼び出しも思考なしで、利用枠の消費も大きく減る
    # 思考ありで試したいときは CLAUDE_CLI_THINKING=1 を付けて実行する
    if os.environ.get("CLAUDE_CLI_THINKING") != "1":
        env["MAX_THINKING_TOKENS"] = "0"
    with tempfile.TemporaryDirectory() as cwd:
        return subprocess.run(["claude", "-p", *args], input=prompt, capture_output=True,
                              text=True, timeout=timeout, cwd=cwd, env=env)


class ClaudeCliConverseAdapter:
    def __init__(self, flags: str = os.environ.get("CLAUDE_CLI_FLAGS", "full"),
                 timeout: int = 180, runner=_run_cli):
        self.flags = flags
        self.timeout = timeout
        self.runner = runner

    def converse(self, modelId, system, messages, inferenceConfig=None, toolConfig=None, **_):
        system_text = "\n\n".join(b["text"] for b in system)
        if toolConfig:
            schema = toolConfig["tools"][0]["toolSpec"]["inputSchema"]["json"]
            system_text += JSON_INSTRUCTION.format(schema=json.dumps(schema, ensure_ascii=False, indent=2))
        user_text = "\n\n".join(c["text"] for m in messages for c in m["content"])
        model = modelId.split("anthropic.", 1)[1] if "anthropic." in modelId else modelId

        if self.flags == "minimal":
            prompt = f"{system_text}\n\n---\n\n{user_text}"
        else:
            prompt = user_text
        try:
            proc = self.runner(FLAG_SETS[self.flags](system_text, model), prompt, self.timeout)
        except subprocess.TimeoutExpired:
            return {"output": {"message": {"content": [{"text": "CLI timeout"}]}},
                    "stopReason": "cli_error", "usage": {}}

        if proc.returncode != 0:
            # 呼び出し自体の失敗：応答なしとして返し、上の層で「ツール呼び出しがない」扱い→再試行
            return {"output": {"message": {"content": [{"text": f"CLI error: {proc.stderr.strip()[:300]}"}]}},
                    "stopReason": "cli_error", "usage": {}}

        try:
            wrapper = json.loads(proc.stdout)
        except json.JSONDecodeError:
            wrapper = {"result": proc.stdout}
        text = wrapper.get("result", "")
        usage = wrapper.get("usage") or {}
        data = None if wrapper.get("is_error") else extract_json(text)

        content = []
        if data is not None and toolConfig:
            content.append({"toolUse": {"toolUseId": wrapper.get("session_id", "cli"),
                                        "name": toolConfig["tools"][0]["toolSpec"]["name"],
                                        "input": data}})
        else:
            content.append({"text": text})
        return {
            "output": {"message": {"role": "assistant", "content": content}},
            "stopReason": "tool_use" if data is not None else "end_turn",
            "usage": {"inputTokens": usage.get("input_tokens", 0)
                      + usage.get("cache_read_input_tokens", 0)
                      + usage.get("cache_creation_input_tokens", 0),
                      "outputTokens": usage.get("output_tokens", 0)},
        }
