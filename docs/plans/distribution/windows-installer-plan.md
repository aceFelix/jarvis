# 实施计划：Windows 安装程序（下载即装）

> 日期：2026-12-03 ｜ 作者：aceFelix ｜ 状态：**P0–P4 已实施（P0 实机验收通过；P2/P3/P4 待实机复测）**
> 调研依据：[`docs/research/windows-installer.md`](../../research/windows-installer.md)
> 目标：没有 Python / Node 的用户，下载 `Jarvis-Setup-<版本>.exe` 双击即装，装完开始菜单里有「JARVIS 终端」和「JARVIS 启动器」。

## 一、交付形态与验收标准

### 1.1 交付形态

```
安装包  Jarvis-Setup-2.6.x.exe     ~10-15MB（内嵌 uv.exe，不含依赖）
装完    <安装目录>                  默认 %LOCALAPPDATA%\Jarvis，可自选；按勾选 200MB ~ 2GB
用户数据 ~/.jarvis                  不变，卸载默认保留
```

安装器页面：欢迎 → 许可（Apache-2.0）→ **安装位置（默认 `%LOCALAPPDATA%\Jarvis`，可改）** → **组件勾选** → 进度 → 完成（可勾"立即启动终端"）。

组件勾选页（全部列出、默认不预选，标体积）：

| 组件（Inno Task） | 名称 | extras | 参考体积 |
|---|---|---|---|
| `python` | Python 运行时（私有 3.13，**必装**，已勾且禁用） | — | ~90MB |
| `tray` | 常驻托盘 + 反应炉粒子 | `resident` | ~680MB |
| `voice` | 语音对话（/voice、/talk） | `voice` | ~60MB |
| `browser` | 浏览器自动化（含 chromium 内核） | `browser` | ~260MB |
| `gui` | 桌面操作（鼠标键盘截图） | `gui` | ~20MB |
| `system` | 系统集成（键盘打断/Outlook/psutil） | `daemon` | ~30MB |
| `mcp` | MCP 扩展 | `mcp` | ~5MB |
| `camera` | 摄像头拍照 | `camera` | ~114MB |
| `vision` | 视觉识别（OCR/手势，很大） | `vision` | ~700MB+ |
| `wechat` | 微信接入 | `wechat` | ~5MB |
| `desktopicon` | 创建桌面图标 | — | — |

### 1.2 验收标准（硬性）

1. **干净 Windows 10/11 虚拟机（无 Python、无 Node）** 勾选"Python + 托盘 + 语音"安装成功；开始菜单两项可用；`jarvis --version` 输出与安装包版本一致；`/help` 正常。
2. 终端里 `/voice` 能走完一次"唤醒→提问→播报"（需 API Key，由用户配置）；托盘右键出现 Jarvis voice / Friday talk。
3. 勾选浏览器后：`/health caps browser.selfcheck` 为 ok；`ms-playwright` 位于安装目录。
4. 安装完成后**系统 PATH 只多一条** `%LOCALAPPDATA%\Jarvis\venv\Scripts`；不写 HKLM、不写系统级环境变量。
5. `/update` 能把 2.6.x 升到更新版本，且**保留已勾选的 extras**。
6. 卸载后：安装目录清空、PATH 条目移除、快捷方式删除、`PLAYWRIGHT_BROWSERS_PATH` 清理；`~/.jarvis` 仍在（勾选"同时删除用户数据"才删）。
7. 静默安装/卸载（`/VERYSILENT`）退出码 0，日志可读；CI 冒烟跑通。
8. 安装包与 PyPI 同版本：`Jarvis-Setup-2.6.5.exe` 装出来的必然是 `jarvis-agent==2.6.5`。
9. **自选目录**：改到 `D:\Apps\Jarvis` 安装成功，`jarvis --version` 可用，卸载后该目录与 PATH 条目均清理干净；升级/补装默认沿用原目录。
10. **受保护目录**：选 `C:\Program Files\Jarvis` 时安装器当场拒绝并提示换目录（不弹 UAC、不半装）。

## 二、架构与关键决策（不再选型）

| 决策 | 结论 |
|---|---|
| 安装器 | **Inno Setup 6**，`PrivilegesRequired=lowest`（per-user，无 UAC） |
| Python | **私有 CPython 3.13**（uv 管理），落 `<安装目录>\python`；不探测系统 Python（二期做高级选项） |
| 包来源 | PyPI `jarvis-agent[<extras>]==<版本>`；可选"国内镜像"（`PIP_INDEX_URL` 清华源） |
| 安装目录 | **可自选**，默认 `%LOCALAPPDATA%\Jarvis`；仅限当前用户可写目录（选 Program Files/Windows 拒绝并提示，不提权）；路径 >150 字符或非法字符拦截；升级/补装沿用原目录（先读 `InstallLocation`，回退 `install.json`） |
| 引导器 | 内嵌固定版本 `uv.exe`（构建时下载并校验 SHA256，随安装包分发） |
| 更新 | `agent/update.py` 新增 **installer 渠道**：读 `install.json` → 用内嵌 uv 升级 venv，保留 extras |
| 浏览器内核 | `PLAYWRIGHT_BROWSERS_PATH=<安装目录>\ms-playwright`（HKCU 环境变量，卸载清理） |
| 快捷方式 | 开始菜单：`JARVIS 终端`（`venv\Scripts\jarvis.exe`）+ `JARVIS 启动器`（`venv\Scripts\pythonw.exe -m agent.resident.launcher`）；桌面为可选 Task |
| 卸载数据 | 默认保留 `~/.jarvis`；勾选 `purgeuserdata` 才删 |
| 代码签名 | 一期不签；发布页给 SHA256 与"未知发布者"说明；证书到位后只换签名步骤，不改流程 |

### 2.1 安装布局

```
<安装目录>（默认 %LOCALAPPDATA%\Jarvis）
├─ uv.exe                  # 引导器（固定版本 + sha256 校验文件）
├─ python\                 # UV_PYTHON_INSTALL_DIR 指向这里
├─ venv\                   # jarvis-agent[extras]==version
├─ ms-playwright\           # 勾选 browser 时才有
├─ install.json            # {"installer":"jarvis-setup","version":"2.6.5","extras":[...],"uv":"...","python":"...","app_dir":"..."}
├─ uninstall.exe
└─ bootstrap.log            # 安装期 uv/playwright 输出（失败时给用户看）
```

### 2.2 引导流程图

```
Inno 安装文件与 uv.exe
      │
      ▼  [Run]（隐藏窗口，进度页显示"正在安装依赖…"）
bootstrap.ps1 -AppDir <dir> -Version <ver> -Extras "resident,voice" [-Mirror cn] [-Browser]
      │
      ├─ uv python install 3.13        （UV_PYTHON_INSTALL_DIR=<app>\python）
      ├─ uv venv <app>\venv --python 3.13 --python-preference only-managed
      ├─ uv pip install --python <app>\venv\Scripts\python.exe "jarvis-agent[extras]==<ver>"
      ├─ （可选）playwright install chromium（PLAYWRIGHT_BROWSERS_PATH=<app>\ms-playwright）
      └─ 写 install.json + 触发 `jarvis --version` 自检，失败则回滚退出码非 0
      │
      ▼
Inno 写 HKCU PATH / PLAYWRIGHT_BROWSERS_PATH、开始菜单/桌面快捷方式、卸载器
```

失败处理：任一步失败 → 进度页切到错误页，给出 `bootstrap.log` 路径与三条常见原因（网络/代理/杀软拦截），**不留下半装状态**（安装器退出前清理 `venv/python`，保留日志）。

## 三、分阶段实施

### P0 骨架与本机构建（0.5~1 天）

1. 新增 `packaging/installer/`：
   - `jarvis-setup.iss`（Inno 脚本：Tasks、Registry、Files、Run、UninstallDelete、自定义进度页）
   - `bootstrap.ps1`（ASCII-only，PowerShell 5.1 兼容；参数见上图）
   - `components.json`（组件 → extras/显示名/体积标签，单一真源，.iss 与 bootstrap 都读它生成参数）
   - `fetch_uv.ps1`（下载固定版本 uv.exe + 校验 sha256）
2. 新增 `packaging/build_installer.ps1 -Version x.y.z`：校验 `pyproject` 版本一致 → 调 Inno → 产出 `dist/Jarvis-Setup-x.y.z.exe` + `.sha256`。
3. 安装位置页与校验：默认 `%LOCALAPPDATA%\Jarvis`；非当前用户可写路径（Program Files / Windows / 已存在同名非 Jarvis 目录）当场报错并建议换目录；路径长度 >150 字符或含非法字符拦截；`/DIR="..."` 静默安装同等校验。
4. 本机构建用最小勾选（Python+核心）走通，人工装/卸一轮。

**验收**：本机能产出安装包；静默安装后 `jarvis --version` 正确；卸载干净。

### P1 组件页与依赖安装（1~1.5 天）

1. `.iss` 的 `[Tasks]` 按 `components.json` 列出九类能力（默认全不勾，`python` 必装不可取消），体积写在描述里。
2. `bootstrap.ps1` 按勾选拼 extras（逗号分隔、去重、保序），安装 `jarvis-agent[...]==版本`。
3. 浏览器 Task：安装后跑 `python -m playwright install chromium` 到安装目录，并校验内核可执行文件存在。
4. 完成页提供"立即启动终端"（`jarvis.exe`）与"打开用户指南"。

**验收**：勾选组合 3 组（核心 / +托盘语音 / +浏览器）各自装完可用；不勾浏览器时不下载内核。

### P2 更新、卸载与运行环境（1 天）

1. `agent/update.py`：
   - `detect_installer()`：从 `sys.executable`（`<app>\venv\Scripts\python.exe`）向上两级定位 `<app>\install.json`（兼容自定义安装目录），读不到再回退环境变量 `JARVIS_INSTALL_DIR`；返回安装器渠道与 extras。
   - installer 渠道升级命令：`<app>\uv.exe pip install -U --python <app>\venv\Scripts\python.exe "jarvis-agent[e1,e2]"`。
   - `jarvis --doctor` 与 `/update` 文案区分"安装器版：升级后重启终端即可"。
2. PATH：HKCU `[Registry]` 追加 `<安装目录>\venv\Scripts`（保留原值、去重）；卸载时精确移除该段。
3. 卸载：删除目录、PATH 段、`PLAYWRIGHT_BROWSERS_PATH`、快捷方式；`purgeuserdata` 勾选才删 `~/.jarvis`（二次确认）。
4. 补装：重复运行安装器且目录未变时视为"补装"——extras 取**并集**（只增不减，卸载组件需先卸载再重装）；升级同目录安装包时沿用 extras。
5. 托盘/快捷方式：安装完成可选调用现有 `jarvis --install-shortcut`（或由 Inno 直接建 .lnk，二选一，**优先 Inno**，减少对 Python 的依赖）。
6. 测试：`tests/test_update_channels.py` 补 installer 渠道判定与命令构造（monkeypatch `install.json`），不实际联网。

**验收**：2.6.x → 2.6.y 用 `/update` 升级成功且 extras 保留；卸载注册表/环境变量无残留。

### P3 CI 产物与静默冒烟（1 天）

1. `publish.yml` 新增 job `build-installer`（windows-latest）：
   - `choco install innosetup`；`packaging\build_installer.ps1 -Version $env:TAG_VERSION`
   - **冒烟**：`Jarvis-Setup-x.y.z.exe /VERYSILENT /TASKS="python"`（仅核心）→ 运行 `jarvis --version` 断言版本 → `uninstall.exe /VERYSILENT` 断言目录与 PATH 清理
   - 上传 artifact `Jarvis-Setup-x.y.z.exe` + `.sha256`
2. `release` job 下载该 artifact，加入 GitHub Release 资产列表（现有两个资产之外）。
3. 发布说明模板补一行"Windows 一键安装：下载 `Jarvis-Setup-x.y.z.exe`（未签名，SmartScreen 选'仍要运行'）"。

**验收**：打 tag 后 Release 页出现安装包；CI 冒烟绿；安装包 SHA256 与 `.sha256` 文件一致。

### P4 文档与收尾（0.5 天）

- `README.md` / `README.zh-CN.md` / `USER_GUIDE.md`：安装章节增加"方式 C：Windows 安装程序"（含体积、组件说明、卸载与数据位置）。
- `docs/guide/installation.md`：补齐安装器布局、PATH 位置、卸载与故障排查（日志路径）。
- `CONTRIBUTING.md`：发布流程补"打 tag 前先本机构建一次安装器"。
- CHANGELOG：`新增（Windows 安装程序）`。

## 四、文件清单（预计）

| 文件 | 动作 |
|---|---|
| `packaging/installer/jarvis-setup.iss` | 新增（Inno 脚本） |
| `packaging/installer/bootstrap.ps1` | 新增（引导安装） |
| `packaging/installer/components.json` | 新增（组件真源） |
| `packaging/installer/fetch_uv.ps1` | 新增（uv 下载+校验） |
| `packaging/build_installer.ps1` | 新增（构建入口） |
| `agent/update.py` | 改（installer 渠道 + extras 保留） |
| `tests/test_update_channels.py` | 新增/改 |
| `.github/workflows/publish.yml` | 改（build-installer job + Release 资产） |
| `docs/research/windows-installer.md` | 已完成 |
| `docs/plans/distribution/windows-installer-plan.md` | 本文件 |
| README / USER_GUIDE / installation.md / CHANGELOG | 改 |

## 五、风险与回滚

| 风险 | 缓解 |
|---|---|
| 用户网络差/代理导致 uv 下载失败 | 进度页给"重试"与镜像选项；失败日志落盘；提示可改用 pip/npm 安装 |
| PySide6 体积劝退 | 组件页标体积；默认不勾；安装完成提示"想要托盘可重新运行安装器补装" |
| 无代码签名被 SmartScreen 拦 | 发布页说明 + SHA256；后续补证书 |
| 杀软拦截 uv.exe | 只下发官方二进制并校验哈希；文档给出加白指引 |
| PATH 残留 | 安装写"标记注释段"，卸载按段删除；CI 冒烟校验 |
| uv venv 无 pip 令 `/update` 失败 | P2 的 installer 渠道专门解决；测试覆盖命令构造 |
| 私有 Python 与用户 PATH 的 python 冲突 | 只用绝对路径调用；不修改系统 Python 关联 |
| 用户把安装目录选到受保护路径 | 安装前校验可写性，直接拒绝并给出建议目录；不提权、不半装 |
| 安装目录被手动删除/改名 | `/update` 与升级安装报"找不到 install.json"，提示重装；卸载器容错跳过 |

**回滚**：本特性是**新增分发渠道**，不碰现有 pip/npm/源码安装；删除 `packaging/installer/` 与 publish.yml 的 job 即完全回到现状。

## 六、不在本期范围

- macOS（.dmg / pkg）与 Linux（AppImage / deb）
- MSIX / MSI 企业分发
- 离线全量冻结版（二期评估）
- 自动更新（静默检查+下载安装包）——本期只保留 `/update` 手动升级
- 复用系统 Python 的高级选项

## 七、审阅确认点

1. 安装器技术：**Inno Setup**（而非 NSIS/MSIX），是否认可？
2. Python 作为**必装且不可取消**的组件（私有 3.13），是否认可？
3. 组件默认**全不勾**（只有 Python 必装），是否认可？还是希望默认勾"托盘+语音"？
4. 一期**不签名**（SmartScreen 提示），是否接受？
5. 安装目录**可自选**（默认 `%LOCALAPPDATA%\Jarvis`，不支持需提权的目录）——按你的要求已写入，如无异议即按此实施。

---

## 附录 A：P0 实施记录（2026-12-03）

### A.1 实际交付文件

| 文件 | 说明 |
|---|---|
| `packaging/installer/components.json` | 组件单一真源；同时固定 uv 版本与 sha256（0.13.12 / `12c4aa57…bd1d`） |
| `packaging/installer/fetch_uv.ps1` | 下载 uv zip → 校验 sha256 → 解出 `uv.exe`（带版本标记文件，避免重复下载） |
| `packaging/installer/bootstrap.ps1` | 私有 Python → venv → `jarvis-agent[extras]==版本` → 可选 chromium → 写 `install.json` → `jarvis --version` 自检 |
| `packaging/installer/jarvis-setup.iss.in` | Inno 模板（ASCII）；两处占位符由构建脚本注入 |
| `packaging/installer/jarvis.ico` | 安装器/快捷方式图标（PIL 绘制，多尺寸） |
| `packaging/build_installer.ps1` | 校验版本 → 拉 uv → 渲染 .iss（UTF-8 BOM）→ ISCC 编译 → 产出 `.exe` + `.sha256` |

安装器行为：per-user（免 UAC）、目录可改（受保护路径/非空目录/超长路径拒绝）、Python 必装、九类能力全列且默认不勾、PATH 只加 `<app>\venv\Scripts`、卸载清理注册表与环境变量并询问是否删除 `~/.jarvis`。

### A.2 本机验证结果

- `fetch_uv.ps1`：通过（uv 0.13.12，sha256 校验通过）。
- ISCC 6.7.4 编译：**通过**，产物 `dist\Jarvis-Setup-2.6.5.exe`（12,678,208 B，sha256 `a52a16db…abfde`）。
- 安装/卸载自动跑：**未完成**——Qoder 沙箱会间歇性拒绝子进程启动（`powershell`/`uv.exe` 报「拒绝访问」），安装器无法在本环境跑完整流程。已把 bootstrap 改为纯 `&` 调用 + 自写日志（去掉 `Start-Transcript` 与 `2>&1 \| Tee` 管道），并留 3 次重试；**真机双击装/卸验收移交用户**（见第三节 P1 前置）。

### A.3 P0 踩坑（已修）

1. **占位符出现在模板注释里**：`String.Replace` 把注释里的 `;__TASKS__` 也替换成多行任务，导致 ISCC 报 “Text is not inside a section”。注释里不再写占位符字面量。
2. **生成脚本必须待在 `packaging/installer/`**：模板里的 `.vendor\uv.exe`、`..\..\LICENSE` 是相对脚本目录的；放进 `.generated\` 后全部解析错，ISCC 报 “系统找不到指定的文件”。
3. **Inno 没有 `{userprofile}` 常量**：改为环境常量 `{%USERPROFILE}`（快捷方式 WorkingDir 与卸载时定位 `~/.jarvis` 两处）。
4. **`FileCopy` 已改名 `CopyFile`**（Inno 6 提示）；中文任务描述必须写在带 BOM 的生成文件里，模板本身保持 ASCII。
5. **PowerShell 5.1 + 沙箱**：`Start-Transcript` 或 `2>&1 \| Tee-Object` 与原生 exe 叠加时会报“无法运行/拒绝访问”；bootstrap 已改为最简 `&` 调用，退出码自行判断并写 `bootstrap.log`/`uv.log`。

### A.4 P0 首轮实测反馈修复（2026-12-03，进度页与取消）

- 反馈：安装时停在 “Preparing to Install”，无进度条、取消不可点。
- 根因：bootstrap 原本在 `PrepareToInstall()` 同步 `Exec`，而 Inno 该阶段禁用取消且无进度。
- 修复（已提前实现 P1 的一部分）：
  - 新增自定义依赖页（`CreateCustomPage(wpSelectTasks, ...)`）+ `TNewProgressBar`；
  - bootstrap 新增 `-StatusPath`（`<pct>|<text>`，-1 为失败）与 `-PidPath`，各阶段写 5/10/30/45/80/94/96/100；
  - 安装器用 Win32 `SetTimer`（Inno 无 `TTimer`）每 300ms 轮询刷新；
  - 取消时 `taskkill /PID <pid> /T /F` 杀进程树；取消/失败删除本次安装目录（`DeinitializeSetup` 兜底）。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,679,713 B，sha256 `edfb29f6…651f34`）。
- 复盘：`docs/fixlogs/installer/installer-progress-cancel-fix.md`。

### A.5 第二轮实测：uv 下载失败与可诊断性（2026-12-03）

- 反馈：进度到 10% 时 `uv python install failed after 3 attempts`；旧版没有保留 uv 输出，无法定因。
- 改动：
  - `Invoke-Native` 改为 `cmd /d /s /c "... >> uv.log 2>&1"`，捕获完整输出；
  - 失败日志复制到 `%LOCALAPPDATA%\Jarvis\setup-logs\`（`bootstrap.log` + `uv.log`），弹窗给出目录；
  - `uv python install` 官方源失败后自动改用南大镜像
    `https://mirror.nju.edu.cn/github-release/astral-sh/python-build-standalone`；
    勾“国内镜像”时直接使用清华 PyPI + 南大 Python 源；
  - 新增 `UV_HTTP_TIMEOUT=120`、`UV_PYTHON_INSTALL_REGISTRY=0`；
  - uv.exe / bootstrap.ps1 先复制到安装目录再执行，避免安全软件拦截临时目录 exe。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,680,205 B，sha256 `cf725893…d7341`）。

### A.6 第三轮实测：subst/挂载卷 os error 448（2026-12-03）

- 日志：Python 包已下载成功，但 `Failed to create Python minor version link directory`，
  `cause: 无法遍历路径，因为它包含不受信任的装入点 (os error 448)`。
- 根因：uv 需在安装目录建 Python junction，而 D 盘（subst/卷挂载点）被 Windows 判为不可信路径。
- 修复：`mklink /J` 预探测 → 不支持时运行时回退到
  `%LOCALAPPDATA%\Jarvis\runtime`（程序本体仍在自选目录）；uv 缓存固定在
  `%LOCALAPPDATA%\Jarvis\uv-cache`；写 `runtime.path`，安装器用 `{code:GetRuntimeDir}` 动态生成
  PATH/快捷方式/环境变量，卸载清理两处。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,680,903 B，sha256 `45ec9fca…456fdc`）。

### A.7 第四轮：运行时无条件落系统盘（2026-12-03）

- 复测：`mklink /J` 预探测成功但 uv 仍报 448 → 探测不可靠。
- 最终口径：`runtimeRoot` 固定 `%LOCALAPPDATA%\Jarvis\runtime`（python/venv/ms-playwright）；
  程序文件仍在自选目录；PATH/快捷方式/`PLAYWRIGHT_BROWSERS_PATH` 由 `runtime.path` 驱动。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,680,922 B，sha256 `6c013233…6720fa`）。

### A.8 第五轮：优先复用已有 Python（2026-12-03）

- 复测：C 盘 runtime 仍报 448 → 与盘符无关，是该机路径链含不信任重解析点。
- 改形式：`Find-SystemPython` 通过 `py -0p`/PATH 探测 3.11–3.13，直接
  `uv venv --python <exe>`；找不到才托管下载（保留镜像/重试）。
- `install.json` 增 `python_source`；venv 与系统 Python、本地 jarvis 隔离。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,681,603 B，sha256 `e61627ed…6a2c`）。

### A.9 第六轮：托管 Python 直接解压 + 强制内置开关（2026-12-03）

- 新增 task `managedpython` → `bootstrap.ps1 -ManagedPython`，跳过系统 Python 探测，
  用于真实模拟“无 Python 用户”。
- 托管分支：先试 `uv python install`（1 次）；失败则下载
  `cpython-3.13.18+20261201-…-install_only_stripped.tar.gz`（南大优先，GitHub 回退）
  并 `tar.exe` 解压到 `<runtime>\python\3.13.18`，再用其 `python.exe` 建 venv
  （`uv venv` 失败退 `python -m venv`）；`python_source=archive`。
- 源实测：NJU 200（22,395,253 B）/ GitHub 200。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,682,535 B，sha256 `96cc190b…37cbee`）。

### A.10 第七轮：开始菜单缺失与中文路径修复（2026-12-03）

- 根因：`runtime.path` 以 ASCII 写入，中文用户名变 `C:\Users\??`，图标/PATH 目标无效。
- 修复：安装器改用常量 `{localappdata}\Jarvis\runtime`（移除 `GetRuntimeDir`）；
  `runtime.path` 仅记录（UTF-8）；卸载清理含 `\jarvis\runtime\venv\scripts` 的旧 PATH 段。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,682,522 B，sha256 `680bfb77…20ad`）。

### A.11 第八轮：运行时可选与程序同盘（2026-12-03）

- 新增 task `runtimedrive`：勾选后运行时放 `<app>\runtime`（与程序同盘），不勾仍为
  `%LOCALAPPDATA%\Jarvis\runtime`；`RuntimeDir()` 统一生成图标/PATH/环境变量，
  实际值写入 `HKCU\Software\Jarvis\RuntimeDir`，卸载读回清理；
  `bootstrap.ps1 -RuntimeDir` 接收路径，建 venv 失败时提示取消勾选或换盘。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,682,868 B，sha256 `ba015867…33cc5`）。

### A.12 第九轮：PATH 写入修复与运行时选项收敛（2026-12-03）

- 根因：加 PATH 的代码路径写死旧 C 盘常量，且[Code] 直写 HKCU 不走 Inno 广播。
- 修复：PATH 改为 `[Registry]` `{code:PathWithJarvis}` + `ChangesEnvironment=yes`；
  删除 `AddToUserPath`；去掉 `runtimedrive` 勾选，运行时固定 `<app>\runtime`。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,682,757 B，sha256 `40eef793…afd97`）。

### A.13 第十轮：内置 Python 成为唯一口径（2026-12-03）

- 删除 `managedpython` 勾选与系统 Python 探测；安装器始终内置独立 Python
  （uv 优先，失败直下 tarball 解压），运行时固定 `<app>\runtime`。
- 任务页说明改为 “always installs its own independent Python 3.13 … never reuses the system Python”。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,682,162 B，sha256 `aaedff6c…6730f`）。
- 补修：`components.json` 的 `switches` 未同步删除导致 `[Tasks]` 仍生成该项；已源头删除，
  最终产物 `dist\Jarvis-Setup-2.6.5.exe`（12,682,054 B，sha256 `0dc779ea…6a1fc`）。

### A.14 第十一轮：安装器双语（2026-12-03）

- `ShowLanguageDialog=yes` + `[Languages]` en/zh；语言文件入库
  `packaging/installer/languages/`（中文来自 issrc is-6_7_4，已补 BOM）；
- `components.json` 增 `name_en`，构建器生成 zh/en `[Tasks]`；体积中性为 `~680MB`；
- `Txt()/LocalizeStatus()` 本地化自定义页/进度/错误/卸载提示。
- 新产物：`dist\Jarvis-Setup-2.6.5.exe`（12,686,757 B，sha256 `4e11f0ac…e80cb`）。

### A.15 P2 落地：安装器渠道 `/update` 升级（2026-12-03）

- `agent/update.py`：新增 `installer` 渠道识别（`install.json` + `JARVIS_INSTALL_DIR`）、
  `installer_setup_url()`、下载 + sha256 校验 + 延迟静默升级（Wait-Process 等退出）；
  `run_upgrade()` / `/update` / 启动提示按渠道分流。
- 安装器：`ValidateDir` 允许原地升级；`PrepareToInstall` 在 `/SILENT` 下同步跑 bootstrap；
  `bootstrap.ps1 -Upgrade` 复用 runtime、从旧 install.json 恢复 extras/browser/mirror、跳过已有 Chromium。
- 测试：`tests/core/test_update_installer_channel.py` 8 例全过。

### A.16 P3 落地：CI 构建与发布安装器（2026-12-03）

- `publish.yml` 新增 `build-installer`（windows-latest + choco innosetup）：tag 构建 exe + sha256；
  可选 signtool 签名（secrets 存在时）；产物上传并随 GitHub Release 发布；
  Release 说明新增 Windows 安装器下载指引。

### A.17 P4 落地：文档收尾（2026-12-03）

- README：Quick Start 新增 “Windows installer (no Python required)”，平台矩阵新增安装器行；
- USER_GUIDE：安装小节新增“Windows 安装器（无需预装 Python）”；
- docs/guide/installation.md：新增安装器章节、默认路径表、`/update` 安装器渠道说明。
- 健壮性补强（离线包、磁盘预检、企业环境、静默参数文档化与 CI 冒烟）按用户要求搁置，待后续排期。

### A.18 2.6.7：安装器启动即崩修复（2026-12-05）

- 现象：双击 2.6.6 Release 安装器弹 `Runtime error (at 35:61)`：
  `An attempt was made to expand the "app" constant before it was initialized`。
- 根因：为原地升级在 `InitializeSetup()` 里用 `{app}` 读 `install.json`，
  但该常量在向导初始化后才可用。
- 修复：删除 `InitializeSetup`，`IsUpgrade` 改到 `InitializeWizard()` 开头计算。
- 复盘：`docs/fixlogs/installer/installer-initialize-setup-app-constant-fix.md`。

### A.19 2.6.8–2.6.10：{app} 生命周期与依赖页体验（2026-12-05）

- 2.6.8：`IsUpgrade` 移到 `CurPageChanged(wpSelectDir)`；实机证实**目录页显示时仍不可用**。
- 2.6.9：`IsUpgrade` 最终统一到 `WriteBootstrapArgs`（目录页之后的真实使用点）；
  契约测试禁止 `InitializeWizard` / `CurPageChanged` 使用 `ExpandConstant('{app}')`。
- 2.6.10：依赖页加只读滚动日志（`bootstrap.log` + `uv.log` 尾部）；运行期间禁用“上一步”；
  完成后回退可重跑；`ValidateDir` 放行带 `bootstrap.log`/`install.status`/`uv.exe` 的中止目录；
  `bootstrap.ps1` 已有 venv 即复用（重试友好）。
- 复盘：`docs/fixlogs/installer/installer-dependency-page-log-controls-fix.md`。

### A.20 2.6.11：`/update` 国内镜像回退（2026-12-05）

- GitCode 仅镜像 git 仓库，不复制 GitHub Release 资产；国内直连 GitHub 资产不稳定。
- `run_installer_upgrade` 在官方直连失败后依次尝试 `ghproxy.net` / `gh-proxy.com` /
  `ghfast.top`，仍强制 sha256 校验，消息标注来源；
- README / README.zh-CN / USER_GUIDE / 安装指南补充镜像下载说明；
- 后续可选项：接入 GitCode Release 上传（需 `GITCODE_TOKEN` + 签名两步上传 API）。

### A.21 2.6.14：托盘自动启用与桌面图标说明（2026-12-05）

- 反馈：勾选托盘后快捷方式只开终端、无托盘。根因是 `[resident] enabled` 默认 false，
  启动器按设计不拉托盘。
- 修复：`enable_resident.py` 只改 `[resident] enabled`；bootstrap 在 extras 含 resident 时调用。
- 桌面图标：Windows 自动排列会把新图标放首个空位，安装器无法追加到末尾；任务说明与文档写明。
- 复盘：`docs/fixlogs/installer/installer-resident-tray-not-starting-fix.md`。

### A.22 2.6.15：Chromium 硬超时与日志框自适应（2026-12-06）

- 反馈：Chromium 卡 10 分钟，镜像降级不触发；日志框只有 170px。
- 根因：降级在进程返回后才执行，而下载卡在 socket 读时进程不返回；Invoke-Native 无整体超时。
- 修复：`Invoke-NativeTimed`（WaitForExit 硬超时 + taskkill 进程树），官方 CDN/npmmirror 各 180s；
  日志 Memo 高度改为 `SurfaceHeight - Top - 8`。
- 复盘：`docs/fixlogs/installer/installer-chromium-hard-timeout-fix.md`。

### A.23 2.6.16：卸载后运行时残留（2026-12-06）

- 反馈：卸载后 `<安装目录>\runtime` 仍存在。根因：Inno 单遍同步删除遇锁定/长路径时
  中止子项且不报错，卸载前也未结束占用进程。
- 修复：`KillRuntimeProcesses()`（WMI 按 ExecutablePath 匹配 Jarvis runtime 强杀）
  + `SchedulePurge`（延迟 5s，robocopy 空目录 /MIR + rmdir，清理 app/runtime、app、
  旧版 LOCALAPPDATA runtime/uv-cache）。
- 复盘：`docs/fixlogs/installer/installer-uninstall-runtime-leftover-fix.md`。

### A.24 2.6.17–2.6.18：图标替换与图标缓存刷新（2026-12-06）

- 2.6.17：安装器图标替换为 `docs/assets/jarvis.ico`（88,720 B），setup/快捷方式/卸载器统一。
- 2.6.18：桌面仍显示旧图标→Windows 按路径缓存位图；`ssPostInstall` 调用
  `SHChangeNotify(SHCNE_ASSOCCHANGED)` + `ie4uinit.exe -show` 刷新。
- 复盘：`docs/fixlogs/installer/installer-icon-cache-refresh-fix.md`。

### A.25 2.6.19：浏览器内核可选（Edge/Chrome/Chromium/Firefox）（2026-12-06）

- 安装器新增内核选择页（仅勾选浏览器自动化时显示），自动优先系统 Edge → Chrome；
  两者都无则 `playwright install chromium --only-shell`（600s 硬超时，官方→npmmirror）；
  Firefox 只能下载自带构建（Playwright 不支持系统 Firefox）；
- 选择写入 `install.json` 的 `browser_kernel` / `browser_channel`；
  `browser.py` 按 channel 启动 msedge/chrome，firefox 走 `firefox.launch()`，失败回退 chromium。

### A.26 2.6.20：内核页顺序修复（2026-12-06）

- 实测 2.6.19 内核页不显示：两个 `CreateCustomPage(wpSelectTasks)` 时，
  后建的依赖页被插到前面；依赖页改挂 `KernelPage.ID`，顺序固定任务页→内核页→依赖页。
- 复盘：`docs/fixlogs/installer/installer-kernel-page-order-fix.md`。
