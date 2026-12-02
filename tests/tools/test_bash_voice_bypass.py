"""Bash 的“系统语音绕道”拦截单测（2026-12-02 审计实锤后新增）。

@author aceFelix
@since 2026-12-02
"""

from __future__ import annotations

from agent.tools.bash import _voice_bypass_reason


def test_system_speech_blocked():
    cmd = (
        "powershell -NoProfile -Command \"Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; $s.Speak('hi')\""
    )
    assert _voice_bypass_reason(cmd) != ""


def test_sapi_spvoice_blocked():
    cmd = "powershell -c \"(New-Object -ComObject SAPI.SpVoice).Speak('hi')\""
    assert _voice_bypass_reason(cmd) != ""


def test_script_host_blocked():
    assert _voice_bypass_reason("wscript C:\\reminders\\water.vbs") != ""
    assert _voice_bypass_reason("mshta C:\\reminders\\water.hta") != ""


def test_scheduled_task_vbs_blocked():
    cmd = "schtasks /create /tn water /tr \"wscript C:\\a.vbs\" && Register-ScheduledTask -TaskName x"
    assert _voice_bypass_reason(cmd) != ""


def test_reading_vbs_is_allowed():
    """查看/排查 VBS 不应被拦（否则连诊断都做不了）。"""
    assert _voice_bypass_reason("Get-Content C:\\a.vbs") == ""
    assert _voice_bypass_reason("type C:\\a.vbs") == ""
    assert _voice_bypass_reason("cat /tmp/a.vbs") == ""


def test_normal_commands_allowed():
    assert _voice_bypass_reason("ls -la") == ""
    assert _voice_bypass_reason("git status") == ""
    assert _voice_bypass_reason("") == ""
