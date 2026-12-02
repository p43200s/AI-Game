import json
import threading
import urllib.request
import urllib.error
from typing import Callable


def estimate_tokens(port: int, text: str) -> int:
    """呼叫 llama-server 原生 /tokenize 端點精準計算 Token 數"""
    try:
        payload = json.dumps({"content": text}).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/tokenize",
            data=payload,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=2) as r:
            data = json.loads(r.read().decode("utf-8"))
            return len(data.get("tokens", []))
    except Exception:
        return int(len(text) * 1.5)


def build_prompt_messages(
    char: dict,
    player_name: str,
    summary: str,
    history: list[dict],
    max_hist_tokens: int,
    port: int
) -> tuple[list[dict], list[dict]]:
    sys_parts = [
        f"【角色設定】\n{char.get('persona', '')}",
        f"【世界觀背景】\n{char.get('world_setting', '')}",
        (
            f"【互動規則】\n"
            f"1. 玩家的名字是「{player_name}」。\n"
            f"2. 請以第一人稱沉浸式扮演「{char.get('name', '角色')}」，可搭配 *星號* 描寫神態與動作。\n"
            f"3. 絕對不要代替「{player_name}」說話或行動，不要跳出角色。"
        )
    ]
    if summary:
        sys_parts.append(f"【先前劇情記憶摘要】\n{summary}")

    system_msg = {"role": "system", "content": "\n\n".join(sys_parts)}

    kept_rev = []
    acc_tokens = 0
    for msg in reversed(history):
        t_cnt = msg.get("tokens")
        if t_cnt is None:
            t_cnt = estimate_tokens(port, msg["content"])
            msg["tokens"] = t_cnt
        if acc_tokens + t_cnt > max_hist_tokens and kept_rev:
            break
        kept_rev.append({"role": msg["role"], "content": msg["content"]})
        acc_tokens += t_cnt

    trimmed_history = list(reversed(kept_rev))
    return [system_msg] + trimmed_history, trimmed_history


def stream_chat_completion(
    port: int,
    messages: list[dict],
    game_cfg: dict,
    on_token: Callable[[str], None] | None = None,
    on_thinking: Callable[[str], None] | None = None,
    on_error: Callable[[str], None] | None = None,
    stop_event: threading.Event | None = None
) -> str:
    """發送 SSE 串流請求，透過 callback 即時回傳文字片段"""
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    show_thinking = game_cfg.get("ShowThinking", False)

    payload = {
        "messages": messages,
        "stream": True,
        "temperature": game_cfg.get("Temperature", 0.85),
        "top_p": game_cfg.get("TopP", 0.92),
        "min_p": game_cfg.get("MinP", 0.05),
        "repeat_penalty": game_cfg.get("RepeatPenalty", 1.12),
        "max_tokens": game_cfg.get("MaxTokens", 1536)
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}
    )

    full_reply = []

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            for raw_line in resp:
                if stop_event and stop_event.is_set():
                    break
                line = raw_line.decode("utf-8", errors="ignore").strip()
                if not line or not line.startswith("data:"):
                    continue
                data_str = line[5:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    chunk = json.loads(data_str)
                    choices = chunk.get("choices", [])
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {})

                    reasoning = delta.get("reasoning_content", "")
                    if reasoning and show_thinking and on_thinking:
                        on_thinking(reasoning)

                    token_text = delta.get("content", "")
                    if token_text:
                        full_reply.append(token_text)
                        if on_token:
                            on_token(token_text)

                except json.JSONDecodeError:
                    continue
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="ignore")
        if on_error:
            on_error(f"推論請求被拒絕 HTTP {e.code}：{err_body}")
    except Exception as e:
        if on_error:
            on_error(f"推論中斷：{e}")

    return "".join(full_reply).strip()