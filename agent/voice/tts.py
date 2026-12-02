"""语音合成（TTS）—— 让 agent "开口说话"。

阶段三第一刀。基于阿里 CosyVoice（DashScope），用 pyaudio 实时播放。

核心能力:
1. **speak()**: 非流式整段合成播放。适合短文本、/say 命令验证。
2. **stream_speak()**: 流式合成播放。配合 LLM 文本流（第三刀），
   边生成边合成边播放，实现"贾维斯式"低延迟语音。

设计要点:
- **回调驱动**: CosyVoice SDK 用 ResultCallback 回调推送音频数据（on_data），
  我们在回调里用 pyaudio 实时写扬声器，实现"收到一块播一块"。
- **线程模型**: SDK 的回调在子线程触发，pyaudio 播放也在该线程。
  speak()/stream_speak() 阻塞主线程直到合成完成（streaming_complete 阻塞）。
- **中断支持**: 提供 stop() 方法，设置中断标志，回调里检查后停止播放。
  （第三刀打断功能的基础。）

依赖: pip install dashscope pyaudio
API: DashScope WebSocket（wss://dashscope.aliyuncs.com/api-ws/v1/inference）
key: DASHSCOPE_API_KEY 环境变量（复用已有配置）
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any, Iterator

from agent.core.result import ToolResult


def _import_tts_deps():
    """延迟导入 dashscope TTS 相关依赖。未装时抛 ImportError。"""
    import dashscope
    from dashscope.audio.tts_v2 import (
        AudioFormat,
        ResultCallback,
        SpeechSynthesizer,
    )
    return dashscope, AudioFormat, ResultCallback, SpeechSynthesizer


def _import_pyaudio():
    """延迟导入 pyaudio。"""
    import pyaudio
    return pyaudio


# PCM 播放参数（与 AudioFormat.PCM_22050HZ_MONO_16BIT 对应）
_PCM_RATE = 22050
_PCM_CHANNELS = 1
_PCM_WIDTH = 2  # 16-bit = 2 bytes

# 每秒字节数（音频时长换算的唯一口径）
_BYTES_PER_SEC = _PCM_RATE * _PCM_CHANNELS * _PCM_WIDTH

# 输出流环形缓冲深度（帧）。必须显式传入 pa.open，否则 PortAudio 用平台默认值，
# 收尾排空的“缓冲滞后”就无从估算。1024 帧 ≈ 46ms，足够平滑又不会延迟过高。
_PCM_FRAMES_PER_BUFFER = 1024
_OUTPUT_BUFFER_SECONDS = _PCM_FRAMES_PER_BUFFER / _PCM_RATE

# 收尾排空上限（秒）：finish()/speak() 返回前，扬声器缓冲里可能还有未播完的
# 音频，最多再等这么久，防止异常情况下无上限阻塞。
_DRAIN_MAX_SECONDS = 20.0
# 合成停滞判定（秒）：长时间既收不到新音频、也未收到完成/关闭信号 → 判 WS 卡死
_STALL_SECONDS = 15.0
# 合成总时长绝对上限（秒）：兜底，防止死等
_SYNTH_TOTAL_CAP_SECONDS = 300.0


class _PlaybackCallback:
    """CosyVoice 回调实现：收到音频数据用 pyaudio 实时播放。

    dashscope SDK 的 ResultCallback 是抽象基类，子类需实现 6 个方法。
    音频数据通过 on_data 回调分块推送，这里直接写 pyaudio 流实现实时播放。
    """

    def __init__(self, *, on_first_data=None) -> None:
        self._stream = None
        self._stream_lock = threading.Lock()   # 保护 open/release 与 on_data 写入
        self._stop_flag = threading.Event()
        self._on_first_data = on_first_data
        self._first_data_fired = False
        self._play_start: float | None = None   # 首块音频到达时刻（仅统计用）
        # 收尾排空的依据：最后一次收到音频的时刻与那一块的字节数。
        # 不能用“首块至今”算——中间 LLM 吐字/网络停顿那段时间声卡是静音的，
        # 算作“已播时长”会把剩余量严重低估（见 remaining_play_seconds）。
        self._last_data_time: float | None = None
        self._last_chunk_bytes: int = 0
        self._error: str | None = None
        self._data_chunks: int = 0
        self._total_bytes: int = 0
        self._closed = threading.Event()       # WS closed (normal or RST)
        self._completed = threading.Event()    # server confirmed synthesis complete

    # ---- ResultCallback 实现 ----

    def on_open(self) -> None:
        """WebSocket 连接建立。初始化 pyaudio 播放流。"""
        try:
            from agent.audio.device import get_pyaudio
            pa = get_pyaudio()
        except ImportError as e:
            self._error = f"pyaudio 未安装: {e}"
            return
        stream = pa.open(
            format=pa.get_format_from_width(2),  # paInt16
            channels=_PCM_CHANNELS,
            rate=_PCM_RATE,
            output=True,
            # 显式定缓冲深度：收尾排空按它估算“还有多久播完”
            frames_per_buffer=_PCM_FRAMES_PER_BUFFER,
        )
        with self._stream_lock:
            self._stream = stream

    def on_event(self, message: str) -> None:
        """合成事件回调（句子开始/合成中/结束）。当前仅记录，不处理。"""
        # 可扩展: 用于显示"正在说第几句"等 UI 反馈
        pass

    def on_data(self, data: bytes) -> None:
        """收到一块音频数据。用 pyaudio 实时播放。"""
        if self._stop_flag.is_set():
            return
        # 先取本地引用再写：stop() / on_close() 可能在另一个线程把 _stream 置 None
        # 并 close()，直接 self._stream.write 会撞 None 或已关闭的流。
        stream = self._stream
        if stream is None:
            # 流已释放却还在收音频：WS 关得比合成早，或收到的是上一轮会话的尾巴。
            # 旧实现这里静默 return，上层完全看不出“音频被丢了”，表现就是
            # “文字都出来了、语音没了”。这里至少把原因记下来供降级判断。
            if self._error is None:
                self._error = "TTS 播放流已关闭，音频被丢弃"
            return
        if not self._first_data_fired:
            self._first_data_fired = True
            self._play_start = time.time()
            if self._on_first_data:
                try:
                    self._on_first_data()
                except Exception:
                    pass
        try:
            # 把实际播放的 PCM 喂给 /voice barge-in 的 AEC 参考（无 watcher 时空操作）
            from agent.voice import voice_barge
            voice_barge.feed_playback(data)
        except Exception:
            pass
        # 播报电平：反应炉粒子随声音波动（托盘宿主读 level_hub；无窗口时只写一个 float）
        try:
            from agent.audio import level_hub
            level_hub.feed(level_hub.rms16(data))
        except Exception:
            pass
        try:
            stream.write(data)
        except Exception as e:
            self._error = f"TTS 写入扬声器失败: {type(e).__name__}: {e}"
            return
        self._data_chunks += 1
        self._total_bytes += len(data)
        self._last_data_time = time.time()
        self._last_chunk_bytes = len(data)

    def remaining_play_seconds(self) -> float:
        """最后一次收到音频之后，扬声器还需要多久才真正静音。

        ⚠️ **旧实现有数学缺陷**：它算 ``total_bytes/每秒字节 - (now - _play_start)``，
        把“从首块音频至今”整段时间当成已播时长。可 LLM 吐字是有间隙的
        （深度思考、工具调用动辄数秒，声卡那段时间是静音的），停顿被算进
        “已播”，剩余量就被严重低估。实测：累计 3s 音频 + 中间停 6s
        → 估算 **0.00s**，而真实还有 **1.00s** 没播完。后果是 ``on_close`` /
        ``_wait_for_playback`` 立即 ``stop_stream()``，把最后一句掐断——
        表现正是“话说到一半断了”。

        正确口径只看“最后一次写入之后”：``stream.write()`` 阻塞写环形缓冲，
        缓冲深度只有 ``frames_per_buffer`` 帧，所以最后一块写完后最多再播
        ``最后一块时长 + 缓冲深度`` 这么点时间，与之前停顿多久无关。
        """
        if self._last_data_time is None:
            return 0.0
        tail = self._last_chunk_bytes / _BYTES_PER_SEC + _OUTPUT_BUFFER_SECONDS
        rem = (self._last_data_time + tail) - time.time()
        return rem if rem > 0 else 0.0

    def _release_stream(self) -> None:
        """幂等释放 pyaudio 输出流（stop / on_close 都可能先到）。

        旧实现的致命缺口：**打断时只置 ``_stop_flag``，从不释放流**。
        ``on_close`` 只有等 SDK 自己回才触发，而打断后 ``finish()`` 提前返回、
        ``_synthesizer`` 被置 None，再没人能关它——于是每打断一次就泄漏
        一个输出流（以及一条 DashScope WS 连接）。下一轮在同一 PyAudio 上
        再开一个流，两个流并存就是“新旧语音混在一起”。
        """
        with self._stream_lock:
            stream = self._stream
            self._stream = None
        if stream is None:
            return
        for method in ("stop_stream", "close"):
            try:
                getattr(stream, method)()
            except Exception:
                pass

    def on_complete(self) -> None:
        """所有文本合成完成且音频全部返回。"""
        self._completed.set()

    def on_error(self, message: str) -> None:
        """合成异常。记录错误，连接将自动关闭。"""
        self._error = message

    def on_close(self) -> None:
        """WebSocket 连接关闭。排空扬声器缓冲后释放播放流。

        WS 关闭通常紧跟合成完成，此刻扬声器缓冲里可能仍有未播完的音频。
        若立即 stop_stream() 会截断尾音——表现为“贾维斯话没说完， STT 已在
        录音”。因此先按剩余播放时长排空（被打断时跳过），再释放。
        """
        if self._stream is not None and not self._stop_flag.is_set():
            rem = self.remaining_play_seconds()
            if rem > 0:
                time.sleep(min(rem + 0.15, _DRAIN_MAX_SECONDS))
        self._release_stream()
        self._closed.set()

    # ---- 外部控制 ----

    def stop(self) -> None:
        """请求中断播放：置位标志，并**立刻释放输出流**真正闭嘴。

        只置标志只能拦住**后续**写入，已经进环形缓冲的那一段仍会继续出声；
        把流直接关掉销毁缓冲，才是打断应有的“立即安静”。释放是幂等的，
        所以后续 ``on_close`` 再调一次也不会出错。
        """
        self._stop_flag.set()
        self._release_stream()

    @property
    def error(self) -> str | None:
        return self._error

    @property
    def is_closed(self) -> bool:
        return self._closed.is_set()

    @property
    def stats(self) -> dict[str, Any]:
        return {
            "data_chunks": self._data_chunks,
            "total_bytes": self._total_bytes,
            "total_seconds": round(self._total_bytes / (_PCM_RATE * _PCM_CHANNELS * _PCM_WIDTH), 2),
        }


class CosyVoiceTTS:
    """语音合成器。封装阿里 CosyVoice，提供同步播放接口。

    用法::

        tts = CosyVoiceTTS(voice="longanlang_v3")
        tts.speak("你好，我是贾维斯。")  # 阻塞播放，播完返回

    流式（配合 LLM 文本流，第三刀用）::

        async for chunk in llm_stream():
            tts.feed(chunk)  # 分片喂文本
        tts.finish()  # 结束，阻塞到合成播完
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = "cosyvoice-v3-flash",
        voice: str = "longanlang_v3",
        volume: int = 50,
        speech_rate: float = 1.0,
        pitch_rate: float = 1.0,
    ) -> None:
        self._api_key = api_key or os.environ.get("DASHSCOPE_API_KEY", "")
        self._model = model
        self._voice = voice
        self._volume = volume
        self._speech_rate = speech_rate
        self._pitch_rate = pitch_rate
        self._callback: _PlaybackCallback | None = None
        self._synthesizer: Any = None

    # ---- 同步整段播放（/say 命令、短文本）----

    def speak(
        self,
        text: str,
        *,
        on_first_data=None,
    ) -> dict[str, Any]:
        """合成并播放一段文本。阻塞直到播放结束。

        Args:
            text: 要朗读的文本（≤20000 字符）。
            on_first_data: 收到首块音频时的回调（可用于 UI 显示"开始说话"）。

        Returns:
            统计字典: {data_chunks, total_bytes, total_seconds, first_package_delay_ms, error?}

        Note:
            CosyVoice SDK 设置 callback 时 call() 不阻塞（走流式模式），
            所以这里用 streaming_call + streaming_complete 实现整段阻塞播放。
            streaming_complete() 阻塞直到所有文本合成播放完毕。
        """
        if not text.strip():
            return {"error": "文本为空", "data_chunks": 0, "total_bytes": 0, "total_seconds": 0}

        callback = _PlaybackCallback(on_first_data=on_first_data)
        self._callback = callback
        synth = self._create_synthesizer(callback)
        if synth is None:
            return {**callback.stats, "error": callback.error or "创建合成器失败"}

        try:
            synth.streaming_call(text)
            # streaming_complete() 可能因 WS RST 永久阻塞。
            # 双信号并发等待：_completed（正常完成）或 _closed（WS异常关闭）
            # 任一触发即解除阻塞，最多等 30 秒。
            import threading as _th
            sc_error: list[str] = []
            def _do_complete():
                try:
                    synth.streaming_complete()
                except Exception as e:
                    sc_error.append(str(e))
            t = _th.Thread(target=_do_complete, daemon=True)
            t.start()

            # 并发等两个事件，谁先到谁解除
            done = _th.Event()
            def _wait_evt(evt):
                evt.wait()
                done.set()
            _th.Thread(target=_wait_evt, args=(callback._completed,), daemon=True).start()
            _th.Thread(target=_wait_evt, args=(callback._closed,), daemon=True).start()

            self._wait_for_playback(done, sc_error)
            t.join(timeout=3)
        except Exception as e:
            try:
                synth.close()
            except Exception:
                pass
            return {**callback.stats, "error": f"合成失败: {type(e).__name__}: {e}"}

        delay = self._safe_get_delay(synth)
        # 整段播放同样要关 WS：不断开同样会累积连接
        try:
            synth.close()
        except Exception:
            pass

        result = {
            **callback.stats,
            "first_package_delay_ms": delay,
        }
        if callback.error:
            result["error"] = callback.error
        return result

    # ---- 流式播放（配合 LLM 文本流，第三刀用）----

    def start_stream(self, *, on_first_data=None) -> bool:
        """开始一次流式合成会话。后续用 feed() 分片喂文本。

        Returns: True 成功，False 失败（见 error 属性）。
        """
        callback = _PlaybackCallback(on_first_data=on_first_data)
        self._callback = callback
        synth = self._create_synthesizer(callback)
        if synth is None:
            self._last_error = callback.error or "创建合成器失败"
            return False
        self._synthesizer = synth
        self._last_error = None
        return True

    def feed(self, text: str) -> None:
        """流式喂入一段文本（LLM 吐的一个 chunk）。

        可多次调用。服务端自动分句合成。
        """
        if self._synthesizer is None or not text:
            return
        self._synthesizer.streaming_call(text)

    def finish(self) -> dict[str, Any]:
        """结束流式合成，阻塞直到所有文本合成**播放**完毕。

        stop()（ESC 打断）/ WS 关闭 / 合成停滞或超时任一发生时提前返回，
        避免朗读中打断后仍长时间阻塞；正常完成时额外排空扬声器缓冲，
        确保返回时物理层已播完（否则下一轮 STT 会录到本轮尾音）。

        Returns: 统计字典。
        """
        if self._synthesizer is None:
            return {"error": "未开始流式合成"}

        try:
            import threading as _th
            import time as _time

            sc_error: list[str] = []

            def _do_complete():
                try:
                    self._synthesizer.streaming_complete()
                except Exception as e:
                    sc_error.append(str(e))
            t = _th.Thread(target=_do_complete, daemon=True)
            t.start()

            # 并发等三个信号：正常完成 / WS 关闭 / 收到 stop() 请求。
            # 任一触发即解除阻塞（streaming_complete 可能因 WS RST 永久阻塞），
            # 停滞 / 总量双上限由 _wait_for_playback 兜底，并在返回前排空音频。
            done = _th.Event()

            def _wait_evt(evt):
                evt.wait()
                done.set()

            _th.Thread(target=_wait_evt, args=(self._callback._completed,), daemon=True).start()
            _th.Thread(target=_wait_evt, args=(self._callback._closed,), daemon=True).start()

            def _watch_stop():
                cb = self._callback
                while not done.is_set():
                    if cb._stop_flag.is_set():
                        done.set()
                        break
                    _time.sleep(0.05)
            _th.Thread(target=_watch_stop, daemon=True).start()

            self._wait_for_playback(done, sc_error)
            t.join(timeout=3)
        except Exception as e:
            self._close_synthesizer()
            return {**self._callback.stats, "error": f"结束合成失败: {type(e).__name__}: {e}"}

        # 首包延迟要在 close 之前取（关闭后 SDK 可能取不到）
        delay = self._safe_get_delay(self._synthesizer)
        # 无论正常完成 / 被打断 / WS 异常，都要把 WS 关掉，不留连接
        self._close_synthesizer()

        result = {
            **self._callback.stats,
            "first_package_delay_ms": delay,
        }
        if self._callback.error:
            result["error"] = self._callback.error
        return result

    def stop(self) -> None:
        """中断当前播放/合成，并**彻底收尾**（释放扬声器流 + 关闭 WS）。

        旧实现只置 ``_stop_flag``：``finish()`` 随即提前返回并把
        ``_synthesizer`` 置 None，此后再没有对象能关闭这条 DashScope WS——
        每打断一次泄漏一条连接。攒多之后 ``start_stream()`` 会因配额拒绝，
        表现就是“用得越久越容易没声音”。这里主动 cancel + close。
        """
        if self._callback:
            self._callback.stop()
        self._close_synthesizer(cancel=True)

    # ---- 内部 ----

    def _close_synthesizer(self, *, cancel: bool = False) -> None:
        """关闭并丢弃当前合成器（幂等）。

        Args:
            cancel: True 时先 ``streaming_cancel()``（告诉服务端本次合成作废，
                不要再推音频），再 ``close()`` 断开 WS。打断路径用 True，
                正常收尾用 False。
        """
        synth = self._synthesizer
        self._synthesizer = None
        if synth is None:
            return
        if cancel:
            try:
                synth.streaming_cancel()
            except Exception:
                pass
        try:
            synth.close()
        except Exception:
            pass

    def _wait_for_playback(self, done: threading.Event, sc_error: list) -> None:
        """等待合成播完（停滞 / 总量双上限），返回前排空扬声器缓冲。

        原实现用 ``done.wait(timeout=30)`` 一刀切：长回复（音频 >30s）会在
        播到一半时提前返回，voice_loop 随即进入下一轮聆听，STT 便录到了
        贾维斯自己的尾音。改为：

        - 长时间（>_STALL_SECONDS）既无新音频、也无完成 / 关闭信号 → 判 WS
          卡死，追加错误并放弃；
        - 总时长超过 _SYNTH_TOTAL_CAP_SECONDS → 放弃（绝对兜底）；
        - 正常返回前按 ``remaining_play_seconds()`` 排空扬声器缓冲，确保物理
          层真的播完（``on_complete`` 只代表服务端发完了音频）。
        """
        start = time.time()
        cb = self._callback
        last_bytes = cb._total_bytes if cb else 0
        last_progress = start
        while not done.is_set():
            done.wait(0.2)
            if done.is_set():
                break
            now = time.time()
            cur_bytes = cb._total_bytes if cb else 0
            if cur_bytes != last_bytes:
                last_bytes = cur_bytes
                last_progress = now
            if now - last_progress > _STALL_SECONDS:
                sc_error.append(f"TTS 合成停滞 {_STALL_SECONDS:.0f}s")
                return
            if now - start > _SYNTH_TOTAL_CAP_SECONDS:
                sc_error.append("TTS 合成超时")
                return
        # 排空扬声器缓冲（被打断时不排空，保证 barge-in 即时响应）
        if cb is not None and not cb._stop_flag.is_set():
            rem = cb.remaining_play_seconds()
            if rem > 0:
                time.sleep(min(rem + 0.15, _DRAIN_MAX_SECONDS))

    def _create_synthesizer(self, callback: _PlaybackCallback) -> Any:
        """创建 SpeechSynthesizer 实例。失败时设置 callback.error 并返回 None。"""
        try:
            dashscope, AudioFormat, ResultCallback, SpeechSynthesizer = _import_tts_deps()
        except ImportError as e:
            callback._error = f"dashscope 未安装: {e}"
            return None

        if not self._api_key:
            callback._error = "DASHSCOPE_API_KEY 未配置"
            return None

        dashscope.api_key = self._api_key
        dashscope.base_websocket_api_url = (
            "wss://dashscope.aliyuncs.com/api-ws/v1/inference"
        )

        try:
            synth = SpeechSynthesizer(
                model=self._model,
                voice=self._voice,
                format=AudioFormat.PCM_22050HZ_MONO_16BIT,
                volume=self._volume,
                speech_rate=self._speech_rate,
                pitch_rate=self._pitch_rate,
                callback=callback,
            )
            return synth
        except Exception as e:
            callback._error = f"创建 SpeechSynthesizer 失败: {type(e).__name__}: {e}"
            return None

    @staticmethod
    def _safe_get_delay(synth: Any) -> int | None:
        """安全获取首包延迟（可能抛异常）。"""
        try:
            return synth.get_first_package_delay()
        except Exception:
            return None

    @property
    def error(self) -> str | None:
        return getattr(self, "_last_error", None) or (self._callback.error if self._callback else None)

    @property
    def voice(self) -> str:
        return self._voice

    @property
    def model(self) -> str:
        return self._model
