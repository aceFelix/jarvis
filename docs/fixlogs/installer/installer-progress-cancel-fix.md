# 安装器：依赖安装阶段没有进度条、取消按钮不可用（2026-12-03）

> 模块：`packaging/installer/`（Inno 脚本 + bootstrap.ps1）
> 触发：P0 首次人工安装——向导停在 “Preparing to Install”，十几分钟无反馈，取消按钮灰色。

## 1. 问题现象

- 双击 `Jarvis-Setup-2.6.5.exe` 后，页面一直是 “Preparing to Install / Setup is preparing to install JARVIS on your computer.”。
- 没有进度条、没有百分比，**Cancel 按钮不可点**；用户无法判断是否卡死，也无法中止。
- 实际后台在跑 `uv python install` + `uv pip install`（首次约 3~10 分钟）。

## 2. 排查过程

1. 对照 Inno 事件顺序：原实现把 bootstrap 放在 `PrepareToInstall()` 里用同步 `Exec(... ewWaitUntilTerminated)` 执行。
2. 查 Inno 行为：`PrepareToInstall` 发生在 “Ready to Install” 之前，此阶段向导显示 Preparing 页，**Cancel 被禁用**，也没有文件进度条（进度条属于 `ssInstall` 阶段）。
3. 结论：不是 bootstrap 卡死，而是**长任务放错了事件**——把分钟级下载塞进了“准备安装”的同步钩子。

## 3. 根因

- `PrepareToInstall` 的契约是“快速预检 + 返回错误字符串”，不适合跑长任务；
- Inno 在该阶段强制显示无进度的 Preparing 页并禁用取消，用户只能干等；
- bootstrap 本身没有对外汇报进度，即使换页面也无法驱动进度条。

## 4. 修复方案

- **独立依赖页**：`CreateCustomPage(wpSelectTasks, ...)`，页面内 `TNewProgressBar` + 状态文字；安装依赖不再占用 Preparing 页。
- **后台执行 + 轮询**：bootstrap 用 `-StatusPath` 写 `<pct>|<英文状态>`（`-1` 表示失败），安装器用 Win32 `SetTimer`（Inno Pascal Script 没有 `TTimer`）每 300ms 读状态刷新进度条；到 100% 才允许点“下一步”。
- **可取消**：bootstrap 用 `-PidPath` 写自己的 PID；取消时 `taskkill /PID <pid> /T /F` 终止整棵进程树，并停止计时器。
- **清理兜底**：取消/失败时 `DeinitializeSetup` 检测到 `install.pid|install.status` 存在且未完成安装，删除安装目录（仅针对本次新目录；已有安装会被目录校验直接拒绝）。
- **错误可视化**：bootstrap 失败写入 `-1|ERROR: ...`，安装器弹窗展示原因与日志路径（`%TEMP%\JarvisSetup.log`）。

## 5. 验证

- ISCC 6.7.4 编译通过，新产物 `dist\Jarvis-Setup-2.6.5.exe`（12,679,713 B，sha256 `edfb29f6…651f34`）。
- 进度协议单元级核对：`install.status` 依次为 5/10/30/45/80/94/96/100，异常为 -1。
- 实机装/卸与取消流程待用户复测（本地沙箱无法启动子进程，见计划附录 A.2）。

## 6. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | 自定义依赖页 + 进度条 + Win32 定时器轮询 + 取消杀进程 + 清理兜底 |
| `packaging/installer/bootstrap.ps1` | 新增 `-StatusPath` / `-PidPath`，各阶段写百分比状态，失败写 `-1` |
| `packaging/build_installer.ps1` | 无改动（仍负责渲染与编译） |

## 7. 经验总结

- Inno 的事件分工：`PrepareToInstall` 只做快速校验；任何分钟级操作都应放在自定义页或 `ssPostInstall`，否则用户既看不到进度也取消不了。
- 长任务一定要“可观测 + 可中止”：状态文件 + PID 文件是 Inno 与外部脚本协作的最小可靠契约。
- Inno Pascal Script 的坑：没有 `TTimer`、没有 `InstallSuccess` / `UninstallMode` 全局；用 Win32 `SetTimer` + `CreateCallback`，完成标志自己维护。

## 8. 第二轮实测（uv python install 失败，同日）

用户复测：进度页正常出现，但 `uv python install failed after 3 attempts` 弹窗，进度停在 10%。
旧版把 uv 输出丢了（只留 `bootstrap.log` 的阶段行），失败后又删了安装目录，**无法定位是网络、杀软还是权限**。
这一轮补三件事：

1. **日志做实**：`Invoke-Native` 改为 `cmd /d /s /c "exe args >> uv.log 2>&1"`，uv/playwright 的 stderr 全部落盘；失败时把 `bootstrap.log`\+`uv.log` 复制到 `%LOCALAPPDATA%\Jarvis\setup-logs\`（卸载不清、退出不删），弹窗直接给出该目录。
2. **网络兜底**：`uv python install` 先走官方源（1 次）；失败自动改用南大镜像
   `UV_PYTHON_INSTALL_MIRROR=https://mirror.nju.edu.cn/github-release/astral-sh/python-build-standalone` 再试 2 次；勾选“国内镜像”时清华大学 PyPI + 南大 Python 源直接用，不做无谓等待。已设 `UV_HTTP_TIMEOUT=120`、`UV_PYTHON_INSTALL_REGISTRY=0`（不写注册表，卸载无残留）。
3. **降低杀软拦截概率**：uv.exe/bootstrap.ps1 不再从 `%TEMP%` 执行，先复制到安装目录再运行（安全软件对临时目录下的未签名 exe 更敏感）。

新产物（第二轮）：`Jarvis-Setup-2.6.5.exe`（12,680,205 B，sha256 `cf725893…d7341`）。
若仍失败，`%LOCALAPPDATA%\Jarvis\setup-logs` 下的 `uv.log` 会直接写出具体原因（HTTP / TLS / 拒绝访问等）。

## 9. 第三轮实测（os error 448 不受信任的装入点，同日）

日志拿到了：镜像下载成功（21.4MiB），但 `uv python install` 在创建“Python 次版本链接目录”时失败：

```
error: Failed to create Python minor version link directory
  cause: 无法遍历路径，因为它包含不受信任的装入点。 (os error 448)
```

根因：用户把安装目录选在 D 盘（该盘是 subst/卷挂载点一类路径），uv 需要在安装目录下为 Python
建 junction（`cpython-3.13-...` → `cpython-3.13.18-...`），Windows 对这类路径会报 448。这与网络/杀软无关。

修复：

1. bootstrap 先用 `mklink /J` **探测**目标目录能否建 junction;
2. 不支持时，**运行时（python/venv/ms-playwright）回退到 `%LOCALAPPDATA%\Jarvis\runtime`**（系统盘），
   程序本体仍装在用户选的目录；进度页会显示 “Using system-drive runtime…”;
3. uv 缓存固定放 `%LOCALAPPDATA%\Jarvis\uv-cache`（回退时不必重下）;
4. bootstrap 写 `runtime.path`；安装器用 `{code:GetRuntimeDir}` 动态生成
   PATH、开始菜单快捷方式与 `PLAYWRIGHT_BROWSERS_PATH`，卸载时两处目录一并清理。

新产物（第三轮）：`Jarvis-Setup-2.6.5.exe`（12,680,903 B，sha256 `45ec9fca…456fdc`）。
该问题与“能否选 D 盘装”不冲突：程序文件仍在自选目录，只是运行时按能力自动选址。

## 10. 第四轮实测（mklink 探测通过但 uv 仍 448，同日）

复测日志显示：`==> Checking install path` 后**没有**回退提示，说明 `mklink /J` 预探测成功；
但 uv 建自己的 Python 次版本链接时依旧 `os error 448`。即：**subst/挂载卷上 mklink 能过，不代表 uv 的建链能过**，探测思路不可靠。

最终口径：**运行时无条件放系统盘**。

- `runtimeRoot` 固定为 `%LOCALAPPDATA%\Jarvis\runtime`（python/venv/ms-playwright 均在此）；
- 程序文件（uv.exe / bootstrap / install.json / runtime.path）仍在用户选的目录；
- uv 缓存固定 `%LOCALAPPDATA%\Jarvis\uv-cache`；
- 安装器继续用 `{code:GetRuntimeDir}` 读 `runtime.path` 生成 PATH/快捷方式与环境变量，卸载两处一并清理。

新产物（第四轮）：`Jarvis-Setup-2.6.5.exe`（12,680,922 B，sha256 `6c013233…6720fa`）。
这也是对“D 盘是 subst 映射盘”的最终规避：用户仍可选任意目录放程序，但托管 Python 不落在那种卷上。

## 11. 第五轮实测（C 盘仍 448 → 改用已有 Python，2026-12-03）

运行时改到 `%LOCALAPPDATA%\Jarvis\runtime` 后，`uv python install` **仍然**报 448。
说明问题不在盘符/卷，而是该机器路径链上存在 Windows 不信任的重解析点（用户目录重定向或安全软件挂载都可能造成），
uv 创建“Python 次版本链接目录”这一步必然被拒。与用户已装的 Python、已有 jarvis 无关（venv 天然隔离）。

干脆不再走托管下载的建链步骤，安装形式改为：

1. **优先复用已有 Python 3.11–3.13**：`py -0p` 列出解释器（或 PATH 上的 python），逐一校验版本；
2. `uv venv <runtime>\venv --python <已选python.exe>` —— 只建 venv，不触发 `uv python install`；
3. 只有找不到合适 Python 时，才回退到托管下载（保留镜像与重试）；
4. `install.json` 新增 `python_source`（`system` / `managed`）。

对“会不会和本地 Python / 本地 jarvis 冲突”的回答：不会。venv 是独立目录，不往系统 Python 装包、不改其 PATH/注册表；
本地用 pip/npm 装的 jarvis 与本安装互不可见（不同 site-packages）。

新产物（第五轮）：`Jarvis-Setup-2.6.5.exe`（12,681,603 B，sha256 `e61627ed…6a2c`）。

## 12. 第六轮：托管 Python 改为“直接解压”，并支持模拟无 Python（2026-12-03）

用户明确要测“没有 Python 的机器”，并问拉取源。实测两个源均可达：

- 官方：`https://github.com/astral-sh/python-build-standalone/releases/download/20261201/cpython-3.13.18%2B20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz`
- 南大镜像：`https://mirror.nju.edu.cn/github-release/astral-sh/python-build-standalone/20261201/...同上文件名`
- 实测：NJU `HTTP 200`（22,395,253 B）、GitHub `HTTP 200`。即**下载不是问题**，uv 的建链才是。

因此托管路径加一层“不用 uv 装 Python”的方案：

1. 安装器新增勾选项 **“强制使用内置 Python（不复用系统 Python；模拟无 Python 环境用）”**，
   对应 `bootstrap.ps1 -ManagedPython`；
2. 托管路径先试 `uv python install`（能用则快）；失败则**直接下载 stripped tarball**
   （南大优先、GitHub 回退），用 `tar.exe` 解压到 `<runtime>\python\3.13.18`；
3. 用解压出的 `python.exe` 建 venv（`uv venv` 失败再退 `python -m venv`），全程不创建任何
   junction，绕开 os error 448；
4. `install.json` 的 `python_source` 可能是 `system` / `managed` / `archive`。

新产物（第六轮）：`Jarvis-Setup-2.6.5.exe`（12,682,535 B，sha256 `96cc190b…37cbee`）。
测试“无 Python 用户”时勾上“强制使用内置 Python”并保持勾选“国内镜像”。

## 13. 第七轮实测（装完开始菜单没有 JARVIS，同日）

现象：安装成功，但开始菜单无 JARVIS 文件夹（桌面图标也没有），`where jarvis` 也找不到。

根因：bootstrap 用 **ASCII** 写 `runtime.path`，而用户名含中文（许发明），路径变成
`C:\Users\??\AppData\Local\Jarvis\runtime`；安装器 `GetRuntimeDir` 读文件后用这个坏路径
去建开始菜单图标与 PATH → 目标无效，整组图标没建，PATH 也写错。

修复：

- 运行时位置本来就是固定口径（`%LOCALAPPDATA%\Jarvis\runtime`），安装器不再读文件，
  全部改用常量 `{localappdata}\Jarvis\runtime`（[Icons]/[Registry]/PATH/卸载均同源），删除
  `GetRuntimeDir`；
- `runtime.path` 改为 UTF-8 写入，仅作信息记录（后续 /update 渠道可读）；
- 卸载时额外清理**任何**包含 `\jarvis\runtime\venv\scripts` 的 PATH 段、以及含
  `\jarvis\runtime` 的 `PLAYWRIGHT_BROWSERS_PATH`/`JARVIS_INSTALL_DIR`，覆盖旧版写错的条目。

新产物（第七轮）：`Jarvis-Setup-2.6.5.exe`（12,682,522 B，sha256 `680bfb77…20ad`）。
旧安装请先跑其目录下的 `uninstall.exe` 再装新版（旧版没有开始菜单入口，正好靠卸载器清 PATH）。

## 14. 第八轮：运行时可选与程序同盘（2026-12-03）

背景：固定 C 盘只是为绕 uv 建链；现在托管 Python 走“解压 + venv”，不再需要这个约束。

- 新增勾选项 **“将 Python 运行时放在安装目录（与程序同盘；映射盘可能失败）”**；
  勾选时 `runtime.path` 实际为 `<安装目录>\runtime`，不勾仍为
  `%LOCALAPPDATA%\Jarvis\runtime`；
- 安装器用 `RuntimeDir()` 统一生成图标/PATH/环境变量，并把实际值记入
  `HKCU\Software\Jarvis\RuntimeDir`；卸载时读回该值精确清理；
- `bootstrap.ps1 -RuntimeDir` 接收实际路径；若该盘无法建 venv，错误文案会直接提示
  “取消勾选或换盘”；
- 卸载清理同时覆盖 `<app>\runtime` 与 `%LOCALAPPDATA%\Jarvis\runtime` 两处。

新产物（第八轮）：`Jarvis-Setup-2.6.5.exe`（12,682,868 B，sha256 `ba015867…33cc5`）。

## 15. 第九轮：PATH 未生效 + 运行时选项收敛（2026-12-03）

现象：E 盘安装成功、开始菜单正常、能启动，但新终端里 `jarvis` 不可用；
查注册表发现 `HKCU\Environment\Path` **根本没有** Jarvis 段。

根因：`CurStepChanged(ssPostInstall)` 里调用 `AddToUserPath` 时路径写死为旧常量
`{localappdata}\Jarvis\runtime\venv\Scripts`（C 盘），与实际 E 盘运行时不一致；
且[Code] 直写 `HKCU\Environment` 不经过 Inno 的环境变更广播，窗口环境不会刷新。

修复：

1. PATH 改用 Inno 原生 `[Registry]` 条目：`ValueData: "{code:PathWithJarvis}"`，
   拼接当前 PATH + `RuntimeDir()\venv\Scripts`，配合 `[Setup] ChangesEnvironment=yes`
   由 Inno 统一写入并广播；删除旧的 `AddToUserPath` 代码路径；
2. 按用户要求**去掉“运行时放安装目录”勾选**：运行时固定为 `<安装目录>\runtime`，
   不再提供 C 盘/同盘二选一；`bootstrap.ps1` 默认也改为 `<AppDir>\runtime`；
   卸载仍读 `HKCU\Software\Jarvis\RuntimeDir` 精确清理（兼容旧装）。

另：开始菜单里的 **Inno Setup Compiler** 是我为在本机构建安装包装的编译器
（`.workbuddy\tools\InnoSetup6`），不是 jarvis 组件；不需要可删其开始菜单文件夹
或运行其中的 `unins000.exe`（删了以后本地构建需重装/改用 CI）。

新产物（第九轮）：`Jarvis-Setup-2.6.5.exe`（12,682,757 B，sha256 `40eef793…afd97`）。

## 16. 第十轮：去掉“强制内置 Python”选项，内置成为默认（2026-12-03）

用户指出文案应表达产品口径：**无 Python 的电脑使用 jarvis 内置的独立 Python 环境**。
“强制/模拟”这种测试向措辞不应出现在正式安装器里。

变更：

- 删除 task `managedpython`（及 `bootstrap.ps1 -ManagedPython`、系统 Python 探测代码）；
- 安装器现在**始终**使用内置独立 Python：先 `uv python install`，失败自动下载
  python-build-standalone tarball 解压（不建 junction）；不再探测/复用系统 Python；
- 任务页说明改为：“JARVIS always installs its own independent Python 3.13 … and never
  reuses or touches the system Python.”
- 配合第九轮：运行时固定 `<安装目录>\runtime`，PATH 由 Inno `[Registry]` 写入并广播。

新产物（第十轮）：`Jarvis-Setup-2.6.5.exe`（12,682,162 B，sha256 `aaedff6c…6730f`）。

补记：第十轮首次重编时只删了模板里的传参，`components.json` 的 `switches` 里仍留着
`managedpython`，而 `[Tasks]` 是由它生成的，所以向导上仍然出现该选项。
已从单一源删除并重编，任务页现在只剩能力组件 + 国内镜像 + 桌面图标。

最终产物（第十轮重编）：`Jarvis-Setup-2.6.5.exe`（12,682,054 B，sha256 `0dc779ea…6a1fc`）。

## 17. 第十一轮：安装器双语（English / 简体中文，2026-12-03）

反馈：英文页面说明配中文任务项，中英混排不友好。

修复：

- `[Setup] ShowLanguageDialog=yes`，启动先选语言；`[Languages]` 提供 en / zh；
- 语言文件入库：`packaging/installer/languages/English.isl`（Inno Default.isl 副本）与
  `ChineseSimplified.isl`（issrc is-6_7_4 tag 的官方非官方翻译，已补 UTF-8 BOM）；
  两份都改了 `SelectTasksDesc` 为“独立 Python”口径；
- `components.json` 增加 `name_en`，构建脚本为每个组件生成 zh/en 两条 `[Tasks]`；
  组件体积改为中性写法 `~680MB`；
- [Code] 新增 `Txt(en, zh)` 与 `LocalizeStatus()`：自定义页标题/说明、进度文本、
  错误弹窗、卸载询问均随语言切换；进度条状态把 bootstrap 英文映射为中文。

新产物（第十一轮）：`Jarvis-Setup-2.6.5.exe`（12,686,757 B，sha256 `4e11f0ac…e80cb`）。
