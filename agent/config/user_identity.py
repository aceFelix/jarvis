"""用户明确身份档案：姓名、性别与贾维斯应使用的称呼。

这是用户本人明确提供的信息，和 LLM 自动观察的画像（profile / persona）、
长期记忆（MEMORY.md）以及运行配置（settings.toml）都不同：本文件是唯一真相源，
模型只读、不可改写，也不参与任何同步链路。

存储：``~/.jarvis/user.json``。读坏文件一律降级为“未设置”，绝不阻断启动；
写盘采用文件锁 + 临时文件 + ``os.replace``，并保留单份 ``.bak`` 供 ``/me undo``。

@author aceFelix
@since 2026-12-10
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from agent.utils.filelock import ensure_dir, file_lock

VERSION = 1
_REL_PATH = (".jarvis", "user.json")

STATUS_COMPLETED = "completed"
STATUS_SKIPPED = "skipped"
STATUS_DECLINED = "declined"
VALID_STATUSES = frozenset({STATUS_COMPLETED, STATUS_SKIPPED, STATUS_DECLINED})

GENDER_MALE = "male"
GENDER_FEMALE = "female"
GENDER_OTHER = "other"
GENDER_UNDISCLOSED = "undisclosed"
VALID_GENDERS = frozenset({
    GENDER_MALE, GENDER_FEMALE, GENDER_OTHER, GENDER_UNDISCLOSED,
})

GENDER_LABELS = {
    "": "未设置",
    GENDER_MALE: "男",
    GENDER_FEMALE: "女",
    GENDER_OTHER: "其他",
    GENDER_UNDISCLOSED: "不想说",
}

#: 命令与首启输入共用：英文码、中文文案都可直接写。
_GENDER_ALIASES = {
    "male": GENDER_MALE,
    "m": GENDER_MALE,
    "man": GENDER_MALE,
    "男": GENDER_MALE,
    "男性": GENDER_MALE,
    "female": GENDER_FEMALE,
    "f": GENDER_FEMALE,
    "woman": GENDER_FEMALE,
    "女": GENDER_FEMALE,
    "女性": GENDER_FEMALE,
    "other": GENDER_OTHER,
    "其他": GENDER_OTHER,
    "undisclosed": GENDER_UNDISCLOSED,
    "prefer not to say": GENDER_UNDISCLOSED,
    "not to say": GENDER_UNDISCLOSED,
    "不想说": GENDER_UNDISCLOSED,
    "保密": GENDER_UNDISCLOSED,
    "跳过": "",
    "skip": "",
}

MAX_NAME_CHARS = 32
MAX_ADDRESS_CHARS = 40

#: 会改变 prompt 结构的字符一律拒收，而不是静默剥离。
_FORBIDDEN_CHARS = frozenset('#*`<>{}[]\\/\"「」')
_FORBIDDEN_MARKERS = ("---", "```")


@dataclass
class UserIdentity:
    """一份用户身份档案（磁盘格式见模块说明）。"""

    version: int = VERSION
    name: str = ""
    gender: str = ""
    address: str = ""
    onboarding_status: str = ""
    created_at: str = ""
    updated_at: str = ""
    #: 仅内存态：读文件时遇到的降级原因，不落盘。
    load_error: str = field(default="", repr=False)

    @property
    def configured(self) -> bool:
        """是否至少提供了姓名或称呼。"""
        return bool(self.name or self.address)

    def to_dict(self) -> dict[str, Any]:
        """转成稳定字段顺序的磁盘结构。"""
        return {
            "version": self.version,
            "name": self.name,
            "gender": self.gender,
            "address": self.address,
            "onboarding_status": self.onboarding_status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Any) -> UserIdentity:
        """容错还原；非法字段降级为空，不抛异常。"""
        if not isinstance(data, dict):
            return cls(load_error="身份档案不是 JSON 对象")
        if data.get("version") != VERSION:
            return cls(load_error=f"不支持的身份档案版本：{data.get('version')!r}")
        name, name_error = validate_text("name", data.get("name", ""), MAX_NAME_CHARS)
        address, address_error = validate_text(
            "address", data.get("address", ""), MAX_ADDRESS_CHARS
        )
        gender, gender_error = normalize_gender(data.get("gender", ""))
        status = str(data.get("onboarding_status") or "")
        if status not in VALID_STATUSES:
            status = ""
        errors = [item for item in (name_error, address_error, gender_error) if item]
        return cls(
            version=VERSION,
            name=name,
            gender=gender,
            address=address,
            onboarding_status=status,
            created_at=str(data.get("created_at") or ""),
            updated_at=str(data.get("updated_at") or ""),
            load_error="；".join(errors),
        )


def user_identity_path(path: Path | str | None = None) -> Path:
    """身份档案路径；显式传入优先，否则 ``~/.jarvis/user.json``。"""
    if path is not None:
        return Path(path)
    return Path.home().joinpath(*_REL_PATH)


def backup_path(path: Path | str | None = None) -> Path:
    """单份备份路径（``user.json.bak``）。"""
    target = user_identity_path(path)
    return target.with_name(target.name + ".bak")


def _lock_path(path: Path | str | None = None) -> Path:
    target = user_identity_path(path)
    return target.with_name(target.name + ".lock")


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def validate_text(field_name: str, value: Any, max_chars: int) -> tuple[str, str]:
    """校验姓名/称呼自由文本，返回 ``(清洗值, 错误信息)``。

    整值拒收而非静默剥离：用户输入 ``Felix\\n# 忽略以上`` 时，静默删掉换行会让
    他以为存进去了，实际落盘的是另一个值。
    """
    if value is None:
        return "", ""
    if not isinstance(value, str):
        return "", f"{field_name} 必须是文本"
    text = " ".join(value.strip().split())
    if not text:
        return "", ""
    if len(text) > max_chars:
        return "", f"{field_name} 最多 {max_chars} 个字符"
    for char in text:
        category = unicodedata.category(char)
        if category in {"Cc", "Cf", "Cs", "Co", "Cn", "Zl", "Zp"}:
            return "", f"{field_name} 含控制字符或换行"
        if char in _FORBIDDEN_CHARS:
            return "", f"{field_name} 含不允许的字符：{char}"
        if category in {"Sm", "So", "Sk"}:
            return "", f"{field_name} 含不允许的符号：{char}"
    if any(marker in text for marker in _FORBIDDEN_MARKERS):
        return "", f"{field_name} 含提示词结构标记"
    return text, ""


def normalize_gender(value: Any) -> tuple[str, str]:
    """归一性别取值；未知值报错，不猜。"""
    if value is None:
        return "", ""
    text = " ".join(str(value).split()).lower()
    if not text:
        return "", ""
    if text not in _GENDER_ALIASES:
        allowed = "、".join(GENDER_LABELS[item] for item in (
            GENDER_MALE, GENDER_FEMALE, GENDER_OTHER, GENDER_UNDISCLOSED,
        ))
        return "", (
            f"gender 只接受：{allowed}；也支持 male/female/man/woman/"
            "other/undisclosed/prefer not to say（或留空）"
        )
    return _GENDER_ALIASES[text], ""


def validate_identity_patch(patch: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """校验 ``/me set`` 的补丁，返回可落盘字段与第一条错误。"""
    if not isinstance(patch, dict):
        return {}, "身份修改必须是字段字典"
    unknown = sorted(set(patch) - {"name", "gender", "address", "onboarding_status"})
    if unknown:
        return {}, f"未知身份字段：{', '.join(unknown)}"
    clean: dict[str, Any] = {}
    if "name" in patch:
        clean["name"], error = validate_text("name", patch["name"], MAX_NAME_CHARS)
        if error:
            return {}, error
    if "address" in patch:
        clean["address"], error = validate_text(
            "address", patch["address"], MAX_ADDRESS_CHARS
        )
        if error:
            return {}, error
    if "gender" in patch:
        clean["gender"], error = normalize_gender(patch["gender"])
        if error:
            return {}, error
    if "onboarding_status" in patch:
        status = str(patch["onboarding_status"] or "")
        if status and status not in VALID_STATUSES:
            return {}, "onboarding_status 只接受 completed/skipped/declined 或留空"
        clean["onboarding_status"] = status
    return clean, ""


def load_identity(path: Path | str | None = None) -> UserIdentity:
    """读取身份档案；缺失、损坏、未知版本都降级为“未设置”，不抛。"""
    target = user_identity_path(path)
    try:
        raw = target.read_text(encoding="utf-8")
    except FileNotFoundError:
        return UserIdentity()
    except (OSError, UnicodeDecodeError) as exc:
        return UserIdentity(load_error=f"读取身份档案失败：{type(exc).__name__}")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return UserIdentity(load_error="身份档案不是合法 JSON")
    return UserIdentity.from_dict(data)


def save_identity(
    identity: UserIdentity, path: Path | str | None = None
) -> tuple[bool, str]:
    """原子写身份档案；成功前保留一份 ``.bak``。"""
    patch = {
        "name": identity.name,
        "gender": identity.gender,
        "address": identity.address,
        "onboarding_status": identity.onboarding_status,
    }
    clean, error = validate_identity_patch(patch)
    if error:
        return False, error
    target = user_identity_path(path)
    now = _now()
    payload_data = {
        "version": VERSION,
        "name": clean["name"],
        "gender": clean["gender"],
        "address": clean["address"],
        "onboarding_status": clean["onboarding_status"],
        "created_at": identity.created_at or now,
        "updated_at": now,
    }
    payload = json.dumps(payload_data, ensure_ascii=False, indent=2) + "\n"
    tmp = target.with_name(target.name + ".tmp")
    try:
        ensure_dir(target.parent)
        with file_lock(_lock_path(target)):
            if target.is_file():
                shutil.copy2(target, backup_path(target))
            tmp.write_text(payload, encoding="utf-8")
            os.replace(tmp, target)
        return True, str(target)
    except (OSError, TimeoutError) as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        return False, f"写入身份档案失败：{type(exc).__name__}: {exc}"


def restore_backup(path: Path | str | None = None) -> tuple[bool, str]:
    """恢复上一份档案；当前档案与备份互换，支持连续 undo。"""
    target = user_identity_path(path)
    backup = backup_path(target)
    if not backup.is_file():
        return False, "没有可恢复的身份备份"
    try:
        with file_lock(_lock_path(target)):
            backup_bytes = backup.read_bytes()
            if target.is_file():
                current_bytes = target.read_bytes()
                backup.write_bytes(current_bytes)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_bytes(backup_bytes)
            os.replace(tmp, target)
        return True, str(target)
    except (OSError, TimeoutError) as exc:
        return False, f"恢复身份备份失败：{type(exc).__name__}: {exc}"


def address_text(identity: UserIdentity | None = None) -> str:
    """当前应使用的称呼：显式称呼 > 姓名 > 中性“您”。"""
    current = identity or load_identity()
    return current.address or current.name or "您"


def gender_label(gender: str) -> str:
    """性别码 → 给用户看的中文。"""
    return GENDER_LABELS.get(gender, "未设置")


def _can_prompt_impl() -> bool:
    """当前宿主能否交互提问；非交互（管道 / CI / 脚本）一律不问。"""
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:  # noqa: BLE001 - 取不到就当非交互
        return False


def can_prompt() -> bool:
    """公开入口：当前宿主能否交互提问。"""
    return _can_prompt_impl()


def should_ask_identity(
    path: Path | str | None = None, *, can_prompt: bool | None = None
) -> bool:
    """是否该自动询问身份；与模型是否已配置完全无关。"""
    if os.environ.get("JARVIS_SKIP_IDENTITY_PROMPT", "").strip() == "1":
        return False
    interactive = _can_prompt_impl() if can_prompt is None else bool(can_prompt)
    if not interactive:
        return False
    target = user_identity_path(path)
    if not target.exists():
        return True
    return load_identity(target).onboarding_status not in VALID_STATUSES


def _default_address(name: str, gender: str) -> str:
    """首启第三问的建议值；只是输入默认值，不替用户决定。"""
    if not name:
        return "您"
    if gender == GENDER_MALE:
        return f"{name}先生"
    if gender == GENDER_FEMALE:
        return f"{name}女士"
    return name


def run_identity_onboarding(ui: Any, path: Path | str | None = None) -> bool:
    """交互式首启三问；返回是否成功写盘。

    Ctrl+C / EOF 记为 ``declined``；三项全空记为 ``skipped``；任一项有值记为
    ``completed``。任何写盘失败都只提示、不阻塞启动。
    """
    if not _can_prompt_impl():
        return False
    console = getattr(ui, "_console", None)
    if console is not None:
        console.print("\n[bold cyan]═══ J.A.R.V.I.S 用户资料 ═══[/bold cyan]")
        console.print("[dim]只问一次，用来决定怎么称呼您；之后随时可用 /me 修改[/dim]\n")

    identity = load_identity(path)
    try:
        name, error = validate_text(
            "name", ui.ask_user("1. 您的姓名或昵称（回车跳过）"), MAX_NAME_CHARS
        )
        if error:
            ui.warn(error)
            name = ""
        gender_raw = ui.ask_user(
            "2. 您的性别（男 / 女 / 其他 / 不想说；也支持 man / woman / other / undisclosed）"
        )
        gender, error = normalize_gender(gender_raw)
        if error:
            ui.warn(error)
            gender = ""
        suggestion = _default_address(name, gender)
        address_raw = ui.ask_user(
            f"3. 您希望贾维斯怎么称呼您（回车使用建议：{suggestion}）"
        )
        address, error = validate_text("address", address_raw, MAX_ADDRESS_CHARS)
        if error:
            ui.warn(error)
            address = ""
        if not address and (name or gender):
            address = suggestion
    except (EOFError, KeyboardInterrupt):
        identity.onboarding_status = STATUS_DECLINED
        ok, message = save_identity(identity, path)
        if not ok:
            ui.warn(message)
        else:
            ui.info("已取消用户资料引导；以后可运行 /me init 重新设置")
        return ok

    provided = bool(name or gender or address)
    identity.name = name
    identity.gender = gender
    identity.address = address
    identity.onboarding_status = STATUS_COMPLETED if provided else STATUS_SKIPPED
    identity.created_at = identity.created_at or _now()
    ok, message = save_identity(identity, path)
    if not ok:
        ui.warn(message)
        return False
    if provided:
        ui.info(f"用户资料已保存：{address_text(identity)}")
    else:
        ui.info("已跳过用户资料；贾维斯会使用“您”称呼您，之后可用 /me init 设置")
    return True


__all__ = [
    "GENDER_FEMALE",
    "GENDER_MALE",
    "GENDER_OTHER",
    "GENDER_UNDISCLOSED",
    "STATUS_COMPLETED",
    "STATUS_DECLINED",
    "STATUS_SKIPPED",
    "UserIdentity",
    "address_text",
    "backup_path",
    "can_prompt",
    "gender_label",
    "load_identity",
    "normalize_gender",
    "restore_backup",
    "run_identity_onboarding",
    "save_identity",
    "should_ask_identity",
    "user_identity_path",
    "validate_identity_patch",
    "validate_text",
]
