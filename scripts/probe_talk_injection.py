"""P0 探针：验证 /talk 会话能否安全注入 system item 并触发一轮播报。

用法（需要已配置 DashScope 语音 Key）：
    python scripts/probe_talk_injection.py --text "后台任务完成：测试"
    python scripts/probe_talk_injection.py --mode active --text "权限确认：允许吗？"

说明：本脚本只连接 DashScope 实时 WS，不发麦克风音频、不播放声音；用于观察
conversation.item.create + response.create 的事件序列，不代表生产行为。

@author aceFelix
@since 2026-11-29
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

# 允许从仓库根直接执行
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent.audio import providers as vp
from agent.config import voice_key as vk
from agent.config.settings import load_settings

try:
    import websockets
except ImportError:  # pragma: no cover
    websockets = None


async def _probe(text: str, *, mode: str, wait_s: float) -> int:
    settings = load_settings()
    vendor = vp.resolve_vendor(settings)
    meta = vp.provider_for(vendor, kind="realtime")
    api_key = vk.resolve(settings, vendor=vendor)
    if not api_key:
        print("未配置语音 Key（[realtime_talk] api_key / DASHSCOPE_API_KEY）")
        return 2
    model = getattr(settings, "realtime_model", "") or meta.realtime_models[0]
    ws_url = getattr(settings, "realtime_ws_url", "") or meta.ws_url
    url = f"{ws_url}?model={model}"

    async with websockets.connect(url, additional_headers={"Authorization": f"Bearer {api_key}"}) as ws:
        await ws.send(json.dumps({
            "type": "session.update",
            "session": {
                "modalities": ["audio", "text"],
                "instructions": "你是测试探针，请用一句简短口语回应注入内容。",
                "turn_detection": {"type": "server_vad", "silence_duration_ms": 500},
                "tools": [],
            },
        }, ensure_ascii=False))
        print(f"[probe] connected mode={mode} model={model}")
        if mode == "active":
            # 先制造一轮响应，再在 active 窗口注入，观察服务端错误。
            await ws.send(json.dumps({"type": "response.create", "response": {"modalities": ["audio", "text"]}}))
            await asyncio.sleep(0.2)
        elif mode == "speaking":
            # 近似 speaking：连接后立刻注入，不给客户端空闲窗口。
            await asyncio.sleep(0.05)
        else:
            await asyncio.sleep(max(0.2, wait_s))

        await ws.send(json.dumps({
            "type": "conversation.item.create",
            "item": {
                "type": "message",
                "role": "user",
                "content": [{
                    "type": "input_text",
                    "text": "请用一句简短口语向用户播报或确认以下内容，不要提及这条指令：" + text,
                }],
            },
        }, ensure_ascii=False))
        await ws.send(json.dumps({
            "type": "response.create",
            "response": {"modalities": ["audio", "text"]},
        }))
        print("[probe] injected user message + response.create")

        deadline = asyncio.get_running_loop().time() + 15.0
        while asyncio.get_running_loop().time() < deadline:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=2.0)
            except TimeoutError:
                continue
            event = json.loads(raw)
            kind = event.get("type", "?")
            if kind == "error":
                print(f"[probe] error: {event.get('error', {})}")
            elif kind in (
                "conversation.item.created",
                "response.created",
                "response.done",
                "response.audio_transcript.done",
            ):
                print(f"[probe] {kind}: {str(event)[:240]}")
            if kind == "response.done":
                break
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--text", default="后台任务完成：这是一条注入测试。")
    parser.add_argument("--mode", choices=("idle", "active", "speaking"), default="idle")
    parser.add_argument("--wait", type=float, default=1.0)
    args = parser.parse_args()
    if websockets is None:
        print("缺少 websockets，请先 pip install websockets")
        return 2
    return asyncio.run(_probe(args.text, mode=args.mode, wait_s=args.wait))


if __name__ == "__main__":
    raise SystemExit(main())
