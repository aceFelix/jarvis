# Windows 安装程序（下载即装）调研

> 日期：2026-12-03 ｜ 作者：aceFelix ｜ 状态：**调研记录，未实施**
> 目标：让没有 Python / Node 的用户下载一个 `Jarvis-Setup-<版本>.exe` 就能用上 jarvis。

## 一、现状盘点（决定能复用多少）

| 资产 | 位置 | 现状 |
|---|---|---|
| PyInstaller 规范（serve 专用） | `packaging/jarvis-serve.spec` + `build_serve.ps1` | onedir、`console=True`，产物 `jarvis-serve.exe` 供 Electron 桌面壳 `extraResources` 打包；**不是终端 jarvis 的安装包** |
| npm 包装器 | `npm/install.js` + `run.js` | `postinstall` 检测系统 Python 3.11+ 后 `pip install "jarvis-agent[all]"`；要求用户先有 Node 与 Python |
| 桌面快捷方式 | `agent/resident/shortcut.py` + `jarvis --install-shortcut` | 已能生成 `.lnk`（图标 PIL 绘制）、指向 `pythonw -m agent.resident.launcher` |
| 终端启动器 | `agent/resident/launcher.py` | HUD 选终端 → 在默认目录开 REPL；安装器可直接复用为「开始菜单入口」 |
| 版本自检/升级 | `agent/update.py` | 区分 pip / uv tool / editable / 未安装；pip 渠道用 `sys.executable -m pip install -U` |
| Playwright 内核路径 | `capabilities/probe|gate|repair`、`doctor.py` | 统一认 `PLAYWRIGHT_BROWSERS_PATH`，否则 `%LOCALAPPDATA%\ms-playwright` |
| 发布流水线 | `.github/workflows/publish.yml` | tag `v*` → 测试 → wheel/sdist → PyPI + npm + GitHub Release（两个资产） |

结论：**安装器不需要另起一套运行时**，缺的只是「引导安装 + 组件勾选 + 卸载 + 发布产物」这层壳。

## 二、三条形态对比

| 方案 | 安装包体积 | 装后体积 | 依赖用户环境 | 更新方式 | 维护成本 |
|---|---|---|---|---|---|
| **A 在线引导（uv 私有 Python）** | ~10-15MB | 核心 ~200MB，按勾选叠加 | 无（不要求系统 Python/Node） | `/update` 仍可用（uv 升级 venv） | 低：PyPI 是唯一真源 |
| B 离线全量冻结 | 300MB~1.5GB | 同级 | 无 | 只能重下安装包 | 高：隐藏导入、动态工具、AV 误报 |
| C MSIX / MSI | 取决于载荷 | 同级 | 无 | MSIX 可自动更新 | 最高：签名与打包链 |

**取舍**：选 A。jarvis 迭代快（2026-12 两天内连发 2.6.4 / 2.6.5），冻结包等于每晚版本重下 1GB；而 A 的"装什么"交给用户勾选，正好匹配 extras 分层设计，且 `/update`、`--install-shortcut`、`launcher` 全部可复用。B 作为"离线完整版"留到二期按需评估。

## 三、体积实测（本机 venv 解包，2026-12-03）

| 组件 | 解包后 | 说明 |
|---|---:|---|
| 核心（依赖 11 个包） | ~80MB | rich/prompt_toolkit/openai/anthropic/pydantic/websockets/bs4… |
| 私有 Python 3.13（uv 管理） | ~90MB | 下载约 30MB |
| 常驻托盘 `resident`（PySide6） | **678MB** | wheel 约 170MB，解包后含 Qt 运行库 |
| 语音 `voice` | ~60MB | pyaudio / AEC / dashscope / numpy |
| 浏览器 `browser` | 112MB + 内核 ~150MB | playwright 包 + chromium（`playwright install`） |
| 摄像头 `camera` | 114MB | opencv-python |
| 视觉 `vision` | ~700MB+ | mediapipe + paddleocr + paddlepaddle（未装，按官方 wheel 估） |
| 系统集成 `daemon` | ~30MB | pywin32 / keyboard / psutil / pillow |
| GUI 自动化 `gui` | ~20MB | pyautogui / pywinauto / pygetwindow |
| MCP / 微信 | 各几 MB | mcp / aiohttp+qrcode |

> 全勾 ≈ 1.8-2GB。安装器组件页必须标尺寸，并默认**不预选**任何能力项（Python 为必装项）。

## 四、Python 运行时：三种做法

| 做法 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| 要求系统已装 Python 3.11+ | 安装包最小 | 用户门槛最高（正是要解决的那类用户） | ❌ |
| **私有 CPython（uv 下载并管理）** | 版本确定、卸载干净、不污染系统 | 多下载 ~30MB | ✅ 采用 |
| 复用系统 Python（探测后使用） | 省一次下载 | 版本/venv/权限不可控，卸载后残留 | 二期做成高级选项 |

私有 Python 落在 `%LOCALAPPDATA%\Jarvis\python`（`UV_PYTHON_INSTALL_DIR`），venv 落 `%LOCALAPPDATA%\Jarvis\venv`，与 `~/.jarvis` 用户数据完全分离。

## 五、安装器技术选型

| 技术 | 结论 | 理由 |
|---|---|---|
| **Inno Setup 6** | ✅ 采用 | 免费、per-user 安装（`PrivilegesRequired=lowest`，无 UAC）、原生 `[Tasks]` 复选页、`[Registry]` 管理 HKCU PATH/环境变量、卸载器成熟、Pascal 可写进度页 |
| NSIS | 备选 | 桌面仓已在用（electron-builder），但自定义组件页/进度页的脚本成本更高 |
| MSIX | 不做 | 需代码签名证书 + 自动更新机制，收益不足 |
| WiX/MSI | 不做 | 企业部署才需要 |

**代码签名**：不签会被 SmartScreen 提示"未知发布者"。证书（OV 约 $100-400/年）一期可缓，但要在下载页写明"更多信息 → 仍要运行"，并附 SHA256 校验值。

## 六、安装布局与运行口径

> **安装目录可自选**：默认 `%LOCALAPPDATA%\Jarvis`，安装器提供 Inno 的“选择目标位置”页，用户可改成 `D:\Apps\Jarvis` 这类自己的目录。约束两条：
> 1. 一期保持**免管理员提权**（`PrivilegesRequired=lowest`），所以只能写“当前用户可写”的目录；选到 `C:\Program Files\*`、`C:\Windows\*` 等受保护路径时**当场拒绝并提示换目录**，不偷偷提权；
> 2. 路径长度尽量短（venv/playwright 会在其下继续建深层路径），超过 150 字符或含非法字符时安装器直接拦住。
> 升级/补装认原目录（优先读卸载登记里的 `InstallLocation`，回退 `install.json`），静默安装支持 `/DIR="..."`。

```
<安装目录>（默认 %LOCALAPPDATA%\Jarvis）
├─ uv.exe                 # 引导器（固定版本，校验 sha256）
├─ python\                # 私有 CPython 3.13（uv 管理）
├─ venv\                  # jarvis-agent[X]==<版本>  ── Scripts\jarvis.exe
├─ ms-playwright\         # 勾选浏览器时，chromium 内核落这里
├─ install.json           # 安装器标记：version / extras / uv / python / **app_dir**
└─ uninstall.exe
```

- PATH：只追加 `<安装目录>\venv\Scripts`（HKCU，卸载时精确移除）
- 用户数据：仍为 `~/.jarvis`（配置/会话/日志），卸载默认保留；**不随安装目录变化**
- 快捷方式：开始菜单「JARVIS 终端」（`jarvis.exe`，控制台）+「JARVIS 启动器」（`pythonw -m agent.resident.launcher`）；桌面图标为可选 Task
- 组件 → extras 映射：`gui` / `mcp` / `voice` / `daemon` / `resident` / `browser` / `camera` / `vision` / `wechat`

## 七、必须提前解决的耦合点

1. **`/update` 在 uv venv 里没有 pip**：`update.py` 现在 pip 渠道跑 `sys.executable -m pip` 会失败。需要新增"installer 渠道"：读 `install.json`，用 `{app}\uv.exe pip install -U --python {venv}\Scripts\python.exe "jarvis-agent[e1,e2]"`，并保留原 extras。
2. **Playwright 内核位置**：安装时设置用户环境变量 `PLAYWRIGHT_BROWSERS_PATH=<安装目录>\ms-playwright`（卸载清理）；代码侧已全部认这个变量，无需改动。
3. **杀软误报**：只下发官方 `uv.exe` 与 Python 官方构建，不自制 exe 引导器；安装日志完整落盘（`%TEMP%\JarvisSetup.log`）。
4. **离线/代理**：安装需联网。提供"使用国内镜像（清华 PyPI）"选项与失败重试提示；离线包留二期。
5. **卸载边界**：只删 `<安装目录>`、HKCU 的 PATH 条目、快捷方式与 `PLAYWRIGHT_BROWSERS_PATH`；绝不碰 `~/.jarvis`（除非用户勾选）。

## 八、结论

- 形态：**在线引导安装器（Inno Setup + 内嵌 uv + 私有 Python）**；安装目录可自选（默认 `%LOCALAPPDATA%\Jarvis`，不支持需要提权的目录）；离线全量冻结列二期。
- 组件：Python 运行时为必装项；九类能力全部列出复选框、默认不预选，标注体积与"安装需下载"。
- 更新：新增 installer 渠道，复用内嵌 uv，保留 extras。
- 发布：`publish.yml` 增加 Windows 安装器 job，产物作为 GitHub Release 第三个资产（`Jarvis-Setup-<版本>.exe` + `.sha256`）。

## 九、参考资料

- uv 文档（python install / pip install / managed Python）：https://docs.astral.sh/uv/
- Inno Setup 文档（Tasks / Registry / PrivilegesRequired）：https://jrsoftware.org/ishelp/
- Playwright 环境变量 `PLAYWRIGHT_BROWSERS_PATH`：https://playwright.dev/python/docs/browsers
