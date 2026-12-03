import json
import threading
import urllib.request
import urllib.error
from typing import Callable

from data_schema import (
    load_scenario_schema_char,
    load_scenario_schema_scene,
    load_effective_prompts,
    build_template_variables,
    render_system_prompt,
    get_available_variable_names,
)


def estimate_tokens(port: int, text: str) -> int:
    """呼叫 llama-server 原生 /tokenize 端點精準計算 Token 數"""
    if not text:
        return 0
    try:
        payload = json.dumps({"content": text}).encode("utf-8")
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/tokenize",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=2) as r:
            data = json.loads(r.read().decode("utf-8"))
            return len(data.get("tokens", []))
    except Exception:
        return int(len(text) * 1.5)


def build_prompt_messages(
    npc_char: dict,
    player_char: dict | None,
    player_name: str,
    scene: dict | None,
    nsfw_mode: bool,
    summary: str,
    history: list[dict],
    max_hist_tokens: int,
    port: int,
    scenario_id: str = "gray_harbor",
) -> tuple[list[dict], list[dict], dict]:
    """
    熱重載指定劇本的 Schema 與有效 Prompt 模板，渲染完整 System Prompt 與滑動歷史視窗。
    回傳 (messages, trimmed_history, debug_info_dict)
    """
    sid = str((scene or {}).get("id") or scenario_id or "gray_harbor")
    schema_char = load_scenario_schema_char(sid)
    schema_scene = load_scenario_schema_scene(sid)
    prompts = load_effective_prompts(sid)

    variables = build_template_variables(
        npc_char=npc_char,
        player_char=player_char,
        player_name=player_name,
        scene=scene,
        nsfw_mode=nsfw_mode,
        summary=summary,
        schema_char=schema_char,
        schema_scene=schema_scene,
        prompts=prompts,
    )

    system_prompt = render_system_prompt(prompts, variables)
    system_msg = {"role": "system", "content": system_prompt}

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

    npc_block_text = variables.get("npc_fields_block", "")
    scene_block_text = variables.get("scene_fields_block", "")
    player_sec_text = variables.get("player_section", "")
    rules_nsfw_text = f"{variables.get('rules_text', '')}\n\n{variables.get('nsfw_text', '')}".strip()
    summary_sec_text = variables.get("summary_section", "").strip()

    token_breakdown = {
        "system_total": estimate_tokens(port, system_prompt),
        "npc_fields": estimate_tokens(port, npc_block_text),
        "scene_fields": estimate_tokens(port, scene_block_text),
        "player_section": estimate_tokens(port, player_sec_text),
        "rules_and_nsfw": estimate_tokens(port, rules_nsfw_text),
        "summary": estimate_tokens(port, summary_sec_text),
        "history_kept": acc_tokens,
        "history_budget": max_hist_tokens,
    }
    token_breakdown["prompt_total"] = (
        token_breakdown["system_total"] + token_breakdown["history_kept"]
    )

    debug_info_dict = {
        "system_prompt": system_prompt,
        "token_breakdown": token_breakdown,
        "available_variables": get_available_variable_names(
            schema_char=schema_char,
            schema_scene=schema_scene,
            scenario_id=sid,
        ),
        "active_variables": variables,
        "nsfw_mode": nsfw_mode,
        "kept_turns": len(trimmed_history),
        "total_turns": len(history),
    }

    return [system_msg] + trimmed_history, trimmed_history, debug_info_dict


def stream_chat_completion(
    port: int,
    messages: list[dict],
    game_cfg: dict,
    on_token: Callable[[str], None] | None = None,
    on_thinking: Callable[[str], None] | None = None,
    on_error: Callable[[str], None] | None = None,
    stop_event: threading.Event | None = None,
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
        "max_tokens": game_cfg.get("MaxTokens", 1536),
    }

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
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