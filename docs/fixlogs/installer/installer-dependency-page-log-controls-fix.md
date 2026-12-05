# 安装器：依赖页空白、可后退、回退后目录卡死（2026-12-05）

> 模块：`packaging/installer/jarvis-setup.iss.in` + `bootstrap.ps1`
> 版本：2.6.9 实测反馈；2.6.10 修复。

## 1. 问题现象（用户实测）

1. 依赖安装页只有进度条，下方大片空白，看不到正在装哪些组件/文件；
2. 进度停在 “正在下载 Chromium” 很久，像卡死；此时 **“上一步”仍可点**；
3. 点“上一步”退回目录页后再点“下一步”，报：
   `The selected folder is not empty. Please choose an empty or new folder...`
   —— 因为安装目录里已经生成了 runtime/日志，但还没有 `install.json`。

## 2. 根因

- 自定义页只放了 `TNewProgressBar` + 状态文字，没有日志控件；
- `StartBootstrap` 只禁用了 Next，**没有禁用 Back**；Inno 默认允许回退；
- `ValidateDir` 只把 `install.json` 当作“已有安装”，不认识自己留下的
  `bootstrap.log` / `install.status` / `uv.exe`；
- bootstrap 只在 `-Upgrade` 时复用 venv，普通重试会重新建 venv。

## 3. 修复

- 自定义页新增只读 `TNewMemo` 滚动日志（`ssVertical`）：
  - 每次 timer tick 读取 `bootstrap.log`（最多 80 行）追加显示；
  - 追加 `uv.log` 尾部（400 字符），能看到 pip/playwright 的下载进度行；
  - 用 `FileLength` 做变更检测，避免每 300ms 重复刷；
- 下载/安装期间 `WizardForm.BackButton.Enabled := False`，100% 完成后再恢复；
  完成后若退回上一页修改组件，再进入依赖页会重跑（`BootstrapFinished` 复位）；
- `ValidateDir` 识别本安装器留下的标记文件（`bootstrap.log` / `install.status` /
  `uv.exe`），允许上次中止/失败的目录重试；
- `bootstrap.ps1`：只要 `<runtime>\venv\Scripts\python.exe` 存在就复用
  （升级与失败重试都适用），不再强制重建 venv。

## 4. 验证

- ISCC 编译通过；契约测试补充 Back 禁用、日志控件、标记目录放行的断言；
- 实机复测待用户用 2.6.10 完成全形态安装确认。

## 5. 涉及文件

| 文件 | 改动 |
|---|---|
| `packaging/installer/jarvis-setup.iss.in` | 日志 Memo、Back 锁定、重进重跑、目录标记放行 |
| `packaging/installer/bootstrap.ps1` | 已有 venv 时复用（重试也适用） |
| `tests/test_installer_iss_contract.py` | 新增对应契约断言 |
