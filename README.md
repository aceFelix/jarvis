<div align="center">
  <img src="assets/jarvis-reactor-header.svg" alt="J.A.R.V.I.S." width="100%"/>
</div>

# J.A.R.V.I.S.

<div align="center">

<a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="License: Apache 2.0" /></a>
<a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-blue.svg" alt="Python 3.11-3.14" /></a>
<a href="https://pypi.org/project/jarvis-agent/"><img src="https://img.shields.io/pypi/v/jarvis-agent?logo=python&logoColor=white" alt="PyPI version" /></a>
<a href="https://pypi.org/project/jarvis-agent/"><img src="https://img.shields.io/pypi/dm/jarvis-agent?logo=python&logoColor=white&label=PyPI%20downloads" alt="PyPI downloads" /></a>
<a href="https://www.npmjs.com/package/@acefelix/jarvis"><img src="https://img.shields.io/npm/v/@acefelix/jarvis?logo=npm&logoColor=white" alt="npm version" /></a>
<a href="https://github.com/aceFelix/jarvis/actions"><img src="https://github.com/aceFelix/jarvis/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
<a href="docs/architecture/00-索引.md"><img src="https://img.shields.io/badge/JARVIS-Architecture%2021%20chapters-4b6fdd.svg?logo=github&logoColor=white" alt="JARVIS architecture" /></a>
<a href="https://github.com/aceFelix/jarvis-desktop"><img src="https://img.shields.io/badge/desktop-jarvis--desktop-4b6fdd.svg?logo=electron&logoColor=white" alt="jarvis-desktop" /></a>
<a href="https://www.deepseek.com"><img src="https://img.shields.io/badge/DeepSeek-API-4D6BFE.svg?logo=data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCIgZmlsbD0id2hpdGUiPjxwYXRoIGQ9Ik0xMiAyTDIgN2wxMCA1IDEwLTV6TTIgMTdsMTAgNSAxMC01TTIgMTJsMTAgNSAxMC01Ii8+PC9zdmc+" alt="DeepSeek" /></a>
<a href="https://bailian.console.aliyun.com"><img src="https://img.shields.io/badge/DashScope-Bailian-FF6A00.svg?logo=alibabacloud&logoColor=white" alt="DashScope" /></a>
<a href="#disclaimer"><img src="https://img.shields.io/badge/status-Beta%20In%20Development-yellow.svg" alt="Status" /></a>
<a href="https://gitcode.com/acefelix/jarvis"><img src="https://img.shields.io/badge/mirror-GitCode-4b6fdd.svg" alt="GitCode mirror" /></a>
<a href="https://www.marvel.com/characters/iron-man-tony-stark"><img src="https://img.shields.io/badge/In%20tribute%20to-Iron%20Man-B31B1B.svg" alt="In tribute to Iron Man" /></a>

</div>

<div align="center">

🇺🇸 English | [🇨🇳 简体中文](README.zh-CN.md)

</div>

> **J**ust **A** **R**ather **V**ery **I**ntelligent **S**ystem
>
> "At your service, sir."

**J.A.R.V.I.S. is a proactive AI butler that lives on your personal computer** — a tribute to JARVIS from *Iron Man*. It resides in your operating system and can see, listen, speak and act: conversation is just the entry point, **getting things done is the goal**. Say "submit the project report by next Friday" and it registers the deadline with tiered reminders; say "stand down" and it waits quietly, greeting you the next morning with a daily briefing: "Good morning, sir."

> North star: give everyone a computer butler that truly knows you, proactively takes care of things, and is always at your service. Not a chat box, not a voice assistant — it gets things done before you even ask.

> **Development pace notice (2026-12-15)**
>
> JARVIS is re-examining its capabilities and upgrading toward its true JARVIS form. Because the current form has run into some bottlenecks, regular version releases may pause for a short while while work focuses on consolidating the core and redesigning proactive capabilities. Critical fixes will still be shipped, and we will announce when the normal release cadence resumes.

---

## Why JARVIS?

| The pain today | JARVIS's answer |
|---|---|
| Many AI chat tools, but few can **actually operate your computer** | 76 built-in tools (implemented in this repository; MCP, plugins and harnesses are not counted): files, commands, browser, mouse/keyboard control, screenshot reading, camera, email — a ReAct loop plans and executes autonomously, GUI automation clicks and drags like a human |
| Cloud assistants **don't know your machine**, and your data isn't yours | Local-first: it lives in your OS, reads your files, drives your apps; memory, logs and configs stay in local `~/.jarvis`, keys go into the OS credential manager |
| Most assistants **forget you every session** | Four-layer memory: session persistence + long-term memory + profile memory (auto-learns your habits) + **resident persona card (P6)** — it knows you better the longer you use it |

## Showcase

<div align="center">

**jarvis-desktop workbench** — three theme skins · three columns (left: console / center: chat / right: task center · usage · system status)

<table>
<tr>
  <td width="33%"><img src="assets/screenshots/desktop-workbench0.png" width="100%"/><br/><sub>Fluorescent Green · task center & system status</sub></td>
  <td width="33%"><img src="assets/screenshots/desktop-workbench1.png" width="100%"/><br/><sub>Electric Blue · settings panel</sub></td>
  <td width="33%"><img src="assets/screenshots/desktop-workbench2.png" width="100%"/><br/><sub>Metal Silver · settings panel</sub></td>
</tr>
</table>

**Terminal REPL** — a conversation about memory: "Jarvis, how much do you know about me?" (skill loading → MCP knowledge graph → profile memory)

<table>
<tr>
  <td width="33%"><img src="assets/screenshots/repl-chat0.png" width="100%"/><br/><sub>Boot: Arc Reactor + MCP/LSP ready</sub></td>
  <td width="33%"><img src="assets/screenshots/repl-chat1.png" width="100%"/><br/><sub>Thinking: planning multi-source lookup</sub></td>
  <td width="33%"><img src="assets/screenshots/repl-chat2.png" width="100%"/><br/><sub>LoadSkill: loading a skill pack</sub></td>
</tr>
<tr>
  <td width="33%"><img src="assets/screenshots/repl-chat3.png" width="100%"/><br/><sub>ToolSearch: discovering MCP tools</sub></td>
  <td width="33%"><img src="assets/screenshots/repl-chat4.png" width="100%"/><br/><sub>Querying the knowledge-graph profile</sub></td>
  <td width="33%"><img src="assets/screenshots/repl-chat5.png" width="100%"/><br/><sub>Thinking: consolidating profile data</sub></td>
</tr>
<tr>
  <td width="33%"><img src="assets/screenshots/repl-chat6.png" width="100%"/><br/><sub>Answer: the memory system, knows you better</sub></td>
  <td width="33%"><img src="assets/screenshots/model-manage.png" width="100%"/><br/><sub>/models management (17 vendors)</sub></td>
  <td width="33%"><img src="assets/screenshots/voice-manage.png" width="100%"/><br/><sub>/tts-voice management</sub></td>
</tr>
</table>

**Voice** — `/voice` turn-by-turn chat (Space to barge in, auto-standby after 10s silence) · `/talk` realtime duplex (speak to interrupt)

<table>
<tr>
  <td width="33%"><img src="assets/screenshots/realtime-talk0.png" width="100%"/><br/><sub>/voice: listen → check time → gentle reminder → barge-in</sub></td>
  <td width="33%"><img src="assets/screenshots/realtime-talk1.png" width="100%"/><br/><sub>/talk: startup banner (server_vad + AEC)</sub></td>
  <td width="33%"><img src="assets/screenshots/realtime-talk2.png" width="100%"/><br/><sub>/talk: telling a programmer joke</sub></td>
</tr>
</table>

**Cross-device** — scan a QR code to take over the same session (/connect-phone)

<table>
<tr>
  <td width="33%"><img src="assets/screenshots/phone-connect0.png" width="100%"/><br/><sub>Terminal QR + two-way message sync</sub></td>
  <td width="33%"><img src="assets/screenshots/phone-connect1.png" width="100%"/><br/><sub>Phone: visible thinking process</sub></td>
  <td width="33%"><img src="assets/screenshots/phone-connect2.png" width="100%"/><br/><sub>Phone: MCP tool calling for weather</sub></td>
</tr>
</table>

**WeChat ClawBot** — boss your butler from WeChat anytime (/connect-wechat)

<table>
<tr>
  <td width="33%"><img src="assets/screenshots/wechat-clawbot0.png" width="100%"/><br/><sub>Terminal QR pairing (24h valid)</sub></td>
  <td width="33%"><img src="assets/screenshots/wechat-clawbot1.png" width="100%"/><br/><sub>Chat right inside WeChat</sub></td>
  <td width="33%"><img src="assets/screenshots/wechat-clawbot2.png" width="100%"/><br/><sub>Full tool capabilities on the go</sub></td>
</tr>
</table>

<!-- proactive-briefing ("Sir, a reminder:") screenshot pending; append a row here once provided -->

</div>

## Core Capabilities

| Capability | In one sentence | Docs |
|---|---|---|
| 🖥️ **Terminal-native Agent** | Rich terminal REPL + 76 built-in tools (MCP, plugins and harnesses are not counted) + ReAct orchestration, Ctrl+C interrupts at any stage | [Concepts](docs/guide/concepts.md) · [Commands](docs/guide/commands.md) |
| 🛰️ **Resident tray (v2.7)** | Optional tray process kept alive after you close the terminal: one click for `/voice` (turn-by-turn) and `/talk` (full-duplex), a translucent arc-reactor particle layer in the middle of the screen that pulses with **whoever is speaking** (microphone or speaker, Jarvis blue / Friday green), click-through and frame-rate-capped, hidden with its timer stopped when idle; plus a desktop shortcut that opens your terminal of choice. **Off by default**, and it does not need the Electron shell | [08 · §2.1](docs/architecture/08-Daemon模式.md) (中文) |
| 🎙️ **Listens & speaks** | `/voice` turn-by-turn chat (Space barge-in, auto-standby after 10s silence), `/talk` full-duplex realtime (speak to interrupt), TTS announces proactive reminders | [Voice](docs/guide/voice.md) |
| 🖱️ **Operates your PC** | Mouse/keyboard/screenshot/window tools + visual template locating, drives any software like a human | [GUI Automation](docs/guide/ecosystem.md#gui-自动化) |
| 👁️ **Shows what it is doing** | A live terminal timeline lists every tool, target, duration and failure; newly opened windows stay visible and topmost **without stealing focus or input**. **Any tool that opens a window is followed** through a generic observer, not a per-tool whitelist. Intermediate windows are closed at task end while final results, the foreground window and unsaved work are preserved. `/trace` replays the latest turn; traces keep paths and window titles only, never file contents | [Operation visibility](docs/plans/visibility/operation-visibility.md) |
| 🛰️ **Task cockpit + web crawling** | A pinned panel appears only while it is actually doing something (chit-chat never pops it; ✕ just hides it) — at a glance: which step it is on, what failed, how long it took, and clicking any step opens the details; every running tool and every subagent gets its own small card. On the far left a second panel covers web work: pages it fetched listed by depth, extracted fields laid out as a table, and how pages link to each other drawn as a graph you can pop out and enlarge. `Crawl` walks the site itself (page/depth/same-domain limits, honours robots.txt) and switches to a real browser when a page is just a JS shell; anti-bot challenges are reported as-is, never bypassed. All of it can be turned off with the `[visualization]` switch | [Cockpit plan](docs/plans/visualization/terminal-cockpit.md) · [Multi-task cards](docs/plans/visualization/cockpit-multicards.md) · [Agent cards](docs/plans/visualization/agent-cards.md) (中文) |
| 🖼️ **Image cockpit** | Screenshots, camera shots and page captures also land in their own window (top-left by default, draggable, position remembered): the original image large, a thumbnail strip for history, and metadata with source, size and path. The terminal could only *send* images to the model — you never saw them; this closes the "for humans" half, so when the model says "I looked at the screenshot" you can check it saw the same one. It does **not** change what is sent to the model, nor the model-side receipt wording (attached ≠ seen) | [Image cockpit plan](docs/plans/visualization/image-window.md) (中文) |
| 🗓️ **Proactive butler** | Daily briefing, timed reminders, scheduled email, scheduled read-only tools & agent goals, deadline tracking, system monitoring — it acts without being asked | [Proactive System](docs/guide/desktop.md#主动提醒系统-p2-3已接线) |
| 👀 **Working-context perception** | Seven event sources (foreground window / folder pile-up / repo state / important mail / camera presence / upcoming calendar / system resources) feed one event bus; the notify budget decides when it is actually worth speaking up (**every source off by default**, you are told once after connecting if you never chose, and everything collected is exportable for self-audit) | [Percept sources](docs/guide/desktop.md#感知源阶段-9--w2已接线) |
| 🛎️ **Butler services** | jarvis-desktop title-bar entry: email service (view/edit the current mailbox + configure SMTP + send mail) calls the backend tools directly (more to come) | [Desktop & Remote](docs/guide/desktop.md) |
| 🧰 **Extension services** | jarvis-desktop title-bar entry: a right-column panel managing MCP servers (add/edit/remove + enable/disable), built-in tools, skills, plugins and harness tools (marketplace search/install/uninstall/toggle) in one place | [Desktop & Remote](docs/guide/desktop.md) |
| 🧑‍🤝‍🧑 **Agent team** | jarvis-desktop right-column block: complex tasks are split across subagents/teammates running in parallel, each agent shows its status and current action live, can be stopped individually and messaged when it is a teammate; same implementation as the terminal `/tasks` `/agents` tools | [Multi-agent collaboration](docs/guide/ecosystem.md#多-agent-协作) |
| 🧭 **Plan before acting** | The model can enter plan mode on its own (read-only survey → submit a plan → restore write access); the plan is saved to `.jarvis/PLAN.md` and the desktop shows its summary and preview as a system message. You can also pick “规划” manually in the composer | [Desktop guide · Plan mode (中文)](docs/guide/desktop.md#规划模式桌面2026-11) |
| 🧠 **Four-layer memory** | Session persistence (saved after every turn; `/sessions` and `/load` show **created / updated time**) + long-term memory + profile memory (auto-learns your habits) + **resident persona card (P6)**, knows you better over time; long-term memory is **visible and editable** in desktop Settings → Long-term Memory, and you can just say “remember …” | [Memory](docs/guide/concepts.md#记忆系统) |
| 📱 **One session, many ends** | jarvis-desktop shell / phone QR / WeChat ClawBot share the same session | [Desktop & Remote](docs/guide/desktop.md) |
| 🧭 **Butler runtime layer** | Path-scoped no-confirmation rules in permissions.yaml + authorization leases (stop interrupting me) + notify budget (cut the noise) + `/away` unattended queue for approval; reminders you set during quiet hours are **shown on screen without speaking**, with optional email delivery | [W1 runtime layer](docs/architecture/16-W1判断层.md) (中文) |
| 🧾 **The layer that makes it safe to let go** | Outbound mail waits in a 30-second send window (`/undo cancel` stops it, and equivalent outbound commands like `curl` stop being auto-allowed while a hold is open); **files it wrote for you are snapshotted before writing, and `/undo` restores only the files that changed — not other edits in the same batch**. Long-lived goals survive across sessions via the task spine (zero LLM calls while it waits), and **one sentence is enough to create one** — `/tasks add …` or just ask J.A.R.V.I.S | [W3 execution layer](docs/architecture/18-W3兑现层.md) (中文) |
| ⚙️ **Config without editing files** | All 262 config items are askable: don't know what one does or where to change it — just say "the CPU threshold is too high"; it looks it up and tells you what the setting does, its current value, and **whether it should change it or you should** (72 it can change on your behalf — 29 directly, 43 only after confirming first; the remaining 188 it just names the file and section for you). `/config explain <keyword>` for the same self-check. If an item exists but is manual-only, it says so instead of pretending not to know it | [Config system](docs/architecture/12-配置系统.md) (中文) |
| 🧩 **Open ecosystem** | MCP, plugin marketplace, Skill packs, CLI-Anything (turn any software into a tool), multi-agent collaboration | [Ecosystem](docs/guide/ecosystem.md) |
| 🧹 **Disk cleanup / antivirus / health** | `/disk` lists reclaimable space and answers **“what is actually using my disk”** (`--top` directory size ranking); `/clean` uses a **quarantine area** (move, not copy, restore anytime with `/clean --restore`). Crash dumps and error-report queues are safe to remove and can be cleaned unattended (`/clean --auto-status` shows the list, `/clean --auto` runs now). `/health` inspects seven areas: resources, disk, security, processes, startup, power and temperature. Antivirus status reads `SecurityCenter2`, not just Defender fields, so **third-party antivirus is not misreported as “no real-time protection”**; blocks that need administrator access are **marked as requiring elevation**, never shown as zero | [System maintenance layer](docs/architecture/19-系统维护层.md) (中文) |
| 🩺 **Knows what it is missing** | `/health caps` probes 13 capabilities for real (packages / binaries / **browser kernel** / credentials; `--deep` actually launches a browser and captures one screenshot as evidence). Tools whose prerequisites are missing are **blocked before the call**, with what is missing, the measured evidence and how to fix it — and the receipt states "this call did not run; do not report it as verified". `/repair` lets it reinstall what is missing (four whitelisted actions + six gates: over 200MB asks even in yolo, `/away` always escalates to pending, **a fix only counts as done after a re-probe**). When the model has no vision the prompt switches to fallback verification routes, and screenshot receipts say "attached", never "seen" | [Capability self-check](docs/architecture/20-能力自检与自我修复.md) (中文) |
| 🔐 **Security baseline** | Five-layer permissions + four-level sandbox + operation audit + keyring encryption, hard-blocks dangerous ops | [Concepts](docs/guide/concepts.md#五层权限系统) |

**Provider freedom**: 17 vendors supported (Alibaba Cloud DashScope / DeepSeek / Zhipu BigModel / Moonshot AI / Xiaomi MiMo / MiniMax / Tencent Cloud TokenHub / StepFun / Volcengine Ark / Baidu Qianfan / Huawei Cloud MaaS / OpenAI / Google AI / Anthropic / xAI / SiliconFlow / custom-compatible services); double-click to edit in `/models`, hot-switch while running.

**Zero-config built-in models**: the built-in list is fetched at runtime from Alibaba Cloud DashScope — the **10 newest Qwen chat models** (voice / snapshot / special-purpose models excluded). The key defaults to the `DASHSCOPE_API_KEY` environment variable (you can also configure it yourself); everything else uses defaults, so there is no `[llm.models]` static table to maintain.

> 📖 The detailed guides under `docs/guide/` are currently written in Simplified Chinese; the architecture docs and code comments follow the same language.

## Quick Start

```bash
# Install (pick one, Python 3.11+)
pip install "jarvis-agent[all]"          # PyPI, full features
uv tool install "jarvis-agent[all]"      # uv (faster)
npm install -g @acefelix/jarvis          # npm (needs Node 18+ / Python 3.11+)

jarvis --init    # Interactive setup: pick vendor → confirm model → enter key → auto-test → save
jarvis           # Chat away: natural language directly, "/" for command palette, Tab to complete
```

### Windows installer (no Python required)

Grab `Jarvis-Setup-<version>.exe` from [GitHub Releases](https://github.com/aceFelix/jarvis/releases/latest) and double-click:

- **Per-user install, no admin rights**, install folder of your choice (protected folders are rejected)
- **Ships its own isolated Python 3.13** — your system Python is never reused or modified
- Pick optional capabilities on the tasks page (tray, voice, browser, desktop control, MCP, camera, vision, WeChat)
- **Bilingual wizard** (English / 简体中文) — language is chosen on the first screen
- Adds `jarvis` to your user PATH, plus Start Menu entries and an optional desktop shortcut
- Logs on failure: `%LOCALAPPDATA%\Jarvis\setup-logs` (`bootstrap.log` + `uv.log`)
- Uninstall removes program files, runtime, PATH and env vars; `~/.jarvis` is kept unless you tick “also delete user data”
- `/update` downloads the matching setup, verifies its sha256 and installs it silently after you exit jarvis
- **Uninstalling?** Every install method (installer, pip, uv, npm, source) has its own steps — see the [uninstall guide](docs/guide/uninstall.md) for cleanup of runtime, PATH, env vars and user data.
- **Mainland network tip**: GitHub Release downloads can be flaky. Prefix the release URL with a GitHub proxy — `https://ghproxy.net/` (fallbacks: `https://gh-proxy.com/`, `https://ghfast.top/`) — e.g. `https://ghproxy.net/https://github.com/aceFelix/jarvis/releases/download/v2.6.10/Jarvis-Setup-2.6.10.exe`. Always verify the `.sha256`. GitCode mirrors the **git repository only**; installer binaries live on the GitHub Release page.
- **VPN / proxy tip**: the installer downloads Python dependencies from PyPI. A VPN or proxy routed through a slow overseas node can make `uv pip install` take a very long time. If setup appears stuck at 45%, check whether `uv.log` and the `uv-cache` folder are still growing; if they are, it is downloading, not frozen. Prefer disabling the VPN or switching to a faster node; optionally set `UV_DEFAULT_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple` before launching the installer.

- Defaults to Alibaba DashScope (`qwen3.7-plus`, multimodal); or just `export DASHSCOPE_API_KEY=sk-xxx` and launch
- No Python, just a GUI? Download the [jarvis-desktop installer](https://github.com/aceFelix/jarvis-desktop/releases/latest) (Windows — ships the frozen backend, no Python needed)
- All config lives in `~/.jarvis/` (settings.toml + models.toml); `/mode` switches permission mode, `/think` tunes deep thinking
- **Too lazy to edit config?** Just say “it is too loud”, “give me a daily briefing at 7:15”, or “stop logging my window switches” — it changes the setting and applies it immediately, with the old value and `/undo` instructions in the receipt; sandbox switches and credentials are always refused
- Something not working? `jarvis --doctor` diagnoses dependencies and config in one shot. Want to know what it can **actually** do right now? Run `/health caps` in a session (`--deep` makes it prove a claim by really launching the browser), and `/repair` lets it install the missing kernel itself
- Optional capabilities come in 9 extras groups (`gui` `browser` `mcp` `camera` `vision` `voice` `daemon` `resident` `wechat`): `pip install "jarvis-agent[browser,gui,voice]"`. **The playwright browser kernel is not a pip dependency** — after installing the package you still need `python -m playwright install chromium`, or let `/health caps browser.selfcheck --repair` run it for you
- **Want it within earshot without the Electron shell?** `pip install "jarvis-agent[resident]"`, set `[resident] enabled = true` in `settings.toml`, then `jarvis --resident` (or `pythonw -m agent.resident` for a console-less process). `jarvis --install-shortcut` drops a desktop icon that opens your terminal of choice and runs `jarvis` in it; closing that terminal leaves the tray running. Everything is optional and off by default — without the extra and the switch the process behaviour is exactly as before
- Checks for a new release in the background on startup; when found, run `/update` to upgrade (disable with `--no-update-check`)
- **Terminal themes**: use `/theme` to inspect or switch. `jarvis` keeps the existing electric-blue reactor; `neon` mirrors the reactor SVG's nine-ring cyan/magenta palette. `/theme preview neon` previews without saving; the boot animation picks up the new theme on the next launch
- Mirrored on [GitCode](https://gitcode.com/acefelix/jarvis) and [GitHub](https://github.com/aceFelix/jarvis) — every commit is pushed to both

> Install paths, optional dependency groups, per-OS system dependencies and the `--serve` backend entry: see the [Installation Guide](docs/guide/installation.md) (Chinese).
> To grasp where this project is heading in one read: the [Blueprint](docs/blueprint/BLUEPRINT.md).

## Platform Support

> Legend: ✅ verified on that OS by real-machine testing | 🟡 code-adapted and works once deps are present, but not fully tested on that OS | ⚠️ partially available (limits noted) | ⛔ not supported / not provided yet

| Capability | Windows | macOS | Linux |
|---|:---:|:---:|:---:|
| Chat + ReAct tool orchestration + four-layer memory | ✅ | 🟡 | 🟡 |
| File / command / Web / email built-in tools | ✅ | 🟡 | 🟡 |
| Browser automation (Playwright) | ✅ | 🟡 | 🟡 |
| GUI automation (mouse / keyboard / screenshot / window) | ✅ | 🟡 | ⚠️ window mgmt limited (pygetwindow) |
| Camera capture / gesture vision (mediapipe) | ✅ | 🟡 | 🟡 |
| Realtime voice `/voice` · `/talk` (STT+TTS+AEC) | ✅ | 🟡 needs portaudio | 🟡 needs `portaudio19-dev` (all three need a DashScope key) |
| Resident tray + arc-reactor particles + launcher | ✅ | 🟡 tray/particles are Qt only; shortcut & terminal launcher are Windows-only | 🟡 same as macOS |
| Proactive butler (briefing / reminders / deadlines / system monitor) | ✅ | 🟡 | 🟡 |
| W2 perception event bus | ✅ | 🟡 | 🟡 |
| Foreground-window source | ✅ | 🟡 no process name | ⚠️ depends on pygetwindow, limited |
| Calendar source (upcoming events) | ✅ Outlook COM / ICS | 🟡 ICS only (no Outlook COM) | 🟡 ICS only |
| Sandbox execution | ✅ Job Object | 🟡 sandbox-exec | 🟡 rlimits |
| MCP / Skill / Plugin / harness / multi-agent / serve backend | ✅ | 🟡 | 🟡 |
| One session, many ends (phone PWA / WeChat ClawBot) | ✅ | 🟡 | 🟡 |
| Capability self-check `/health caps` · self-repair `/repair` | ✅ | 🟡 not fully tested on real hardware | 🟡 not fully tested on real hardware (screen-capture smoke test needs X) |
| System maintenance `/disk` `/clean` `/health` | ✅ | ⛔ Windows-only (PowerShell + SecurityCenter2 + drive letters + cleanmgr) | ⛔ Windows-only |
| jarvis-desktop installer | ✅ NSIS `.exe` | ⛔ not provided yet | ⛔ not provided yet |
| JARVIS terminal installer (private Python, no deps required) | ✅ Inno Setup `.exe` | ⛔ | ⛔ |

> ⚠️ All development and real-machine verification happen on **Windows**; macOS / Linux are code-level adaptations without full real-machine testing — Windows is recommended first. **System maintenance (clean / AV / health) and the desktop installer are Windows-only today**; per-row limits are flagged above. Dependency details: [Installation Guide](docs/guide/installation.md#平台系统依赖) (Chinese). “Windows-only, honestly rejected on POSIX” is not just prose: CI (Linux) reconciles the built-in cleaner rulebook entry by entry, proving it rejects exactly those Windows-semantics paths while every other validation gate stays in force (`tests/test_release_contract.py`).

## Documentation Map

| Topic | Doc |
|---|---|
| **Start here**: the butler's own onboarding guide (persona-style) | [USER_GUIDE.md](USER_GUIDE.md) (中文) |
| Install / upgrade / platform deps | [docs/guide/installation.md](docs/guide/installation.md) (中文) |
| All commands / model management / deep thinking | [docs/guide/commands.md](docs/guide/commands.md) (中文) |
| Voice chat / realtime duplex / voices | [docs/guide/voice.md](docs/guide/voice.md) (中文) |
| Desktop shell / proactive reminders / phone / WeChat / serve protocol | [docs/guide/desktop.md](docs/guide/desktop.md) (中文) |
| Permissions / compaction / memory / sandbox / self-healing | [docs/guide/concepts.md](docs/guide/concepts.md) (中文) |
| Authorization leases / notify budget / unattended mode | [docs/architecture/16-W1判断层.md](docs/architecture/16-W1判断层.md) (中文) |
| Reversible actions (`/undo`) / cross-session task spine | [docs/architecture/18-W3兑现层.md](docs/architecture/18-W3兑现层.md) (中文) |
| Disk cleanup / antivirus / health checks (`/disk` `/clean` `/health`) | [docs/architecture/19-系统维护层.md](docs/architecture/19-系统维护层.md) (中文) |
| Capability self-check / missing-dependency gating / self-repair (`/health caps`, `/repair`) | [docs/architecture/20-能力自检与自我修复.md](docs/architecture/20-能力自检与自我修复.md) (中文) |
| Let it change config for you (what it can change and why confirmation is needed) | [docs/architecture/12-配置系统.md](docs/architecture/12-配置系统.md) (中文) |
| Multi-agent / plugins / CLI-Anything / email | [docs/guide/ecosystem.md](docs/guide/ecosystem.md) (中文) |
| Config reference / vendor setup / FAQ | [config-docs/](config-docs/configuration.md) (中文) |
| Voice-agent collaboration / L0-L1-L2 delegation | [docs/architecture/21-语音Agent协作与委派.md](docs/architecture/21-语音Agent协作与委派.md) (中文) |
| Resident tray / particle layer / terminal launcher | [docs/architecture/08-Daemon模式.md](docs/architecture/08-Daemon模式.md) (中文) |
| Architecture (21 chapters) | [docs/architecture/](docs/architecture/00-索引.md) (中文) |
| Testing / CI / publishing / directory layout | [docs/guide/development.md](docs/guide/development.md) (中文) |
| Blueprint (vision · capability model · roadmap) | [docs/blueprint/BLUEPRINT.md](docs/blueprint/BLUEPRINT.md) |

## Development Roadmap

- [x] **Phase 1**: Minimum viable Agent (chat + files + commands + five-layer permissions)
- [x] **Phase 2**: Computer operation (GUI + multimodal vision + browser automation + camera)
- [x] **Phase 3**: Realtime voice (TTS + STT + `/voice` loop + `/talk` full-duplex)
- [x] **Phase 4**: Memory & ecosystem (session persistence / long-term memory / MCP / context compaction / Skill system)
- [x] **Phase 5**: The JARVIS form (proactive perception + subagents + proactive reminders + jarvis-desktop shell)
- [x] **Phase 6**: Cross-platform (Windows / macOS / Linux)
- [x] **Phase 7**: Realtime chat UI (Arc Reactor workbench + full-duplex interrupt + desktop app)
- [x] **Phase 8**: W1 runtime layer (authorization leases + notify budget + unattended mode; declarative rules merged into the five-layer pipeline) — shipped in v2.2.3
- [x] **Phase 9**: W2 perception layer (unified event bus + five event sources + per-source opt-in + first-run consent + the desktop “Percept sources” panel) — shipped in v2.2.5
- [x] **Phase 10**: W3 execution layer (effect journal + delay window for irreversible actions + `/undo`; cross-session task spine + background driver + `/tasks`) — shipped in v2.3.0
- [x] **Phase 11**: Perception source adoption (the dormant `CalendarSource` / `SystemMonitor` feed the event bus) — shipped in v2.3.0
- [x] **Phase 12**: System maintenance slice (disk cleanup / malware scan / performance diagnosis) — shipped in v2.3.2; design and measurements in [System maintenance layer](docs/architecture/19-系统维护层.md) (中文)
- [x] **Phase 13**: Capability self-check and self-repair (13 live capability probes + pre-call capability gate + `/health caps` + `/repair`, plus three-state model capability) — shipped in v2.4.0; design in [Capability self-check & self-repair](docs/architecture/20-能力自检与自我修复.md) (中文), implementation log in [capability-selfcheck.md](docs/plans/config/capability-selfcheck.md)

> Stages 8–11 (policy / perception / execution / experience) and the full capability list: [Blueprint](docs/blueprint/BLUEPRINT.md); execution-level detail: [docs/roadmap/](docs/roadmap/).
> The **numbering convention for Phases 12 / 13** (this page and the Blueprint once referred to different things) is explained in Blueprint §9.4.

## Contributing

Issues and PRs are welcome — docs, tests and translations count too.

- Read [CONTRIBUTING.md](CONTRIBUTING.md) first (dev setup, test commands, code conventions, PR rules)
- **Bug reports**: use the issue template with `jarvis --version`, platform, repro steps and **redacted** logs
- **Feature requests**: open an issue to align on direction first
- **Code changes**: fork → branch → commit → PR; CI (syntax gate + full pytest + gitleaks + Markdown link check) must pass
- **Security issues**: do not open a public issue; follow [SECURITY.md](SECURITY.md)

By participating you agree to the [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Disclaimer

J.A.R.V.I.S. is still in **development and validation**; features are not yet fully stable. If you hit problems or rough edges, feedback is welcome at **13985465782@163.com**. Every piece of feedback drives improvement — thanks for your support and tolerance!

## Thank You for Your Support

<div align="center">

**Thank you for using J.A.R.V.I.S.!**

**"J.A.R.V.I.S. — At your service, sir."**

</div>

<div align="center">

<table>
<tr>
  <td align="center">WeChat</td>
  <td align="center">X (Twitter)</td>
  <td align="center">Douyin</td>
  <td align="center">Bilibili</td>
</tr>
<tr>
  <td><img src="assets/wechat-qr.png" alt="WeChat" width="55"/></td>
  <td><img src="assets/x-qr.png" alt="X" width="55"/></td>
  <td><img src="assets/tiktok-qr.png" alt="Douyin" width="55"/></td>
  <td><img src="assets/bilibili-qr.png" alt="Bilibili" width="55"/></td>
</tr>
</table>

</div>

### JARVIS Feedback Group

<div align="center">

Scan to join the JARVIS feedback group — report issues, share suggestions and exchange use cases with other users.

<img src="assets/communication/discussion-group.png" alt="JARVIS feedback group." width="200"/>

</div>
