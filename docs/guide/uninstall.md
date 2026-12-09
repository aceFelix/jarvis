# 卸载指南（所有安装方式）

> [← 返回 README](../../README.md) · [安装指南](installation.md) · [使用指南](../../USER_GUIDE.md)

JARVIS 有 5 种安装方式，卸载动作不同。先查你用哪种装的，再按对应章节操作。

| 安装方式 | 典型特征 | 一键卸载 |
|---|---|---|
| Windows 安装器 | 开始菜单有 `JARVIS` 文件夹；`<安装目录>\runtime` | 设置 → 应用 → JARVIS，或 `unins000.exe` |
| pip（系统 Python / venv） | `pip show jarvis-agent` 有记录 | `python -m pip uninstall -y jarvis-agent` |
| uv tool | `uv tool list` 里有 `jarvis-agent` | `uv tool uninstall jarvis-agent` |
| npm 全局包 | `npm ls -g @acefelix/jarvis` 有记录 | `npm uninstall -g @acefelix/jarvis`（**还需卸 Python 包**，见下） |
| 源码 / editable | 克隆目录 + `pip install -e .` | `pip uninstall jarvis-agent` 后删目录 |

> **所有方式共用同一份用户数据**：`~/.jarvis`（Windows：`C:\Users\<你>\.jarvis`）。
> 卸载程序不会默认删除它；要不要删由你决定（见 [§6](#6-用户数据与凭据)）。

---

## 1. Windows 安装器（推荐路径）

### 1.1 正常卸载

任选一种：

- **设置 → 应用 → 已安装的应用 → JARVIS → 卸载**；
- 运行 `<安装目录>\unins000.exe`（默认 `%LOCALAPPDATA%\Jarvis\unins000.exe`）；
- 命令行：`"%LOCALAPPDATA%\Jarvis\unins000.exe" /SILENT`（静默）。

卸载器会：

1. 结束占用运行时的 JARVIS 进程（托盘/启动器，2.6.16+）；
2. 删除程序文件与 `<安装目录>\runtime`（私有 Python + venv + Chromium），
   2.6.16+ 还有延迟后台强制清理，处理长路径/锁定残留；
3. 移除用户 PATH 中的 `<runtime>\venv\Scripts`；
4. 删除 `PLAYWRIGHT_BROWSERS_PATH`、`JARVIS_INSTALL_DIR` 两个用户环境变量；
5. 询问是否同时删除 `~/.jarvis` 用户数据（默认保留）。

### 1.2 卸载后手动核对

```powershell
Test-Path "$env:LOCALAPPDATA\Jarvis"          # 应为 False（或只剩空目录）
where.exe jarvis                               # 应无输出
[Environment]::GetEnvironmentVariable('Path','User') -split ';' | Select-String 'Jarvis'
[Environment]::GetEnvironmentVariable('PLAYWRIGHT_BROWSERS_PATH','User')
[Environment]::GetEnvironmentVariable('JARVIS_INSTALL_DIR','User')
```

### 1.3 旧版本（≤2.6.15）残留 `runtime` 的手动清理

旧卸载器可能因文件锁/长路径留下 `<安装目录>\runtime`。确认托盘已退出后：

```bat
rmdir /s /q "E:\Apps\Jarvis"
```

若提示路径过长/拒绝访问，用 robocopy 清空后再删：

```bat
md "%TEMP%\__empty"
robocopy "%TEMP%\__empty" "E:\Apps\Jarvis" /MIR /NFL /NDL /NJH /NJS /NC /NS
rmdir /s /q "E:\Apps\Jarvis"
rd "%TEMP%\__empty"
```

再清理注册表项（存在才删）：

```bat
reg delete "HKCU\Software\Jarvis" /f
```

---

## 2. pip 安装（系统 Python 或 venv）

```bash
# 在当初安装它的那个 Python / venv 里执行
python -m pip uninstall -y jarvis-agent
```

如果你曾装过旧的同名开发包，再补一刀：

```bash
python -m pip uninstall -y jarvis
```

查残留：

```bash
python -m pip show jarvis-agent       # 应提示 not found
where jarvis                          # Windows；应无输出
```

> 浏览器内核不在 pip 包里：若不再需要，删除 `%LOCALAPPDATA%\ms-playwright`
> （macOS/Linux：`~/Library/Caches/ms-playwright`、`~/.cache/ms-playwright`）。

---

## 3. uv tool 安装

```bash
uv tool uninstall jarvis-agent
# 可选：清掉缓存的包与工具环境
uv cache clean jarvis-agent
```

核对：

```bash
uv tool list          # 不应再有 jarvis-agent
where jarvis          # Windows；应无输出
```

---

## 4. npm 全局安装（注意：要卸两层）

`npm install -g @acefelix/jarvis` 只是 wrapper，postinstall 会把
`jarvis-agent[extras]` 装进**某个 Python**（uv 或 pip）。所以：

```bash
# 第 1 层：npm 包
npm uninstall -g @acefelix/jarvis

# 第 2 层：Python 包（用当初 wrapper 选中的那个 Python）
uv pip uninstall jarvis-agent
# 或： python -m pip uninstall -y jarvis-agent
```

不确定是哪个 Python 时：

```bash
npm ls -g @acefelix/jarvis      # 确认 npm 层已移除
python -m pip show jarvis-agent # 有记录就用这个 python 卸
uv tool list                    # 若在 uv 工具里，用 uv tool uninstall
```

---

## 5. 源码 / editable 安装

```bash
# 在当初的 venv 里
python -m pip uninstall -y jarvis-agent
deactivate            # 若激活了 venv
```

然后删除克隆目录（连同其中的 `.venv`、`dist/`、`build/`）。如果你用独立 venv 跑它，
直接删 venv 目录也等效。

开发机若还装过 `jarvis` 这个旧的 editable 包，一并 `pip uninstall -y jarvis`。

---

## 6. 用户数据与凭据

### 6.1 `~/.jarvis`

包含：`settings.toml`、`models.toml`、`MEMORY.md`、会话/记忆、`logs/`、`resident.lock` 等。

- 想彻底清空：删除整个 `~/.jarvis`；
- 只想重置配置：删 `settings.toml` / `models.toml`，保留记忆；
- 旧版本可能还有 `~/.my-agent`（兼容目录），确认后一并删除。

### 6.2 API Key（Windows 凭据管理器）

API Key 优先存在系统 keyring（Windows Credential Manager），服务名 `jarvis-agent`。
彻底清理：控制面板 → **凭据管理器 → Windows 凭据**，删除名称含 `jarvis-agent` 的条目
（每个厂商一条，如 `api_key_dashscope`）。

### 6.3 其他残留

| 内容 | 位置 |
|---|---|
| 安装器失败日志 | `%LOCALAPPDATA%\Jarvis\setup-logs` |
| 升级临时日志 | `%TEMP%\jarvis-upgrade-*.log` |
| uv 缓存（安装器渠道） | 优先 `{安装目录}\uv-cache`；安装目录不可写时回退 `%LOCALAPPDATA%\Jarvis\uv-cache`，两处卸载都会清理 |
| 浏览器内核（pip/npm 渠道） | `%LOCALAPPDATA%\ms-playwright` |

---

## 7. jarvis-desktop 是另一个应用

桌面壳（Electron）单独安装、单独卸载：设置 → 应用 → **JARVIS Desktop** → 卸载。
卸载本体（本文档）不会删除它，反之亦然。

---

## 8. 常见问题

**Q：卸载后 `where jarvis` 还能找到？**
PATH 里还有旧路径，或另一个渠道还装着。按 §1.2 检查 PATH，并用
`pip show jarvis-agent` / `uv tool list` / `npm ls -g` 排查。

**Q：`runtime` 删不掉，提示文件被占用？**
先退出托盘/终端，任务管理器结束 `<安装目录>\runtime\venv\Scripts\python*.exe`；
仍不行按 §1.3 的 robocopy 方式清空。

**Q：想保留配置但换安装方式？**
不用卸载 `~/.jarvis`；卸掉旧渠道、装新渠道即可，配置自动沿用。

**Q：卸载后桌面/开始菜单图标还在？**
Windows 图标缓存；删掉快捷方式或执行 `ie4uinit.exe -show` 刷新。

---

## 9. 一键清理脚本（Windows 安装器渠道，谨慎使用）

确认安装目录后，以**普通用户** PowerShell 执行（默认保留 `~/.jarvis`）：

```powershell
$app = "$env:LOCALAPPDATA\Jarvis"      # 改成你的实际安装目录
taskkill /f /im jarvis.exe 2>$null
Get-CimInstance Win32_Process |
  Where-Object { $_.ExecutablePath -like "$app\runtime\*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if (Test-Path $app) { & robocopy "$env:TEMP" $app /MIR /NFL /NDL /NJH /NJS /NC /NS | Out-Null }
Remove-Item $app -Recurse -Force -ErrorAction SilentlyContinue

$p = [Environment]::GetEnvironmentVariable('Path','User')
$new = ($p -split ';' | Where-Object { $_ -and $_ -notmatch [regex]::Escape("$app\runtime\venv\Scripts") }) -join ';'
[Environment]::SetEnvironmentVariable('Path',$new,'User')
[Environment]::SetEnvironmentVariable('PLAYWRIGHT_BROWSERS_PATH',$null,'User')
[Environment]::SetEnvironmentVariable('JARVIS_INSTALL_DIR',$null,'User')
Remove-Item 'HKCU:\Software\Jarvis' -Recurse -Force -ErrorAction SilentlyContinue
ie4uinit.exe -show
```

> 删除 `~/.jarvis` 请单独手动执行：`Remove-Item "$env:USERPROFILE\.jarvis" -Recurse -Force`
