"""在线模型目录的“最新优先 + 截断”能力测试。

@author aceFelix
@since 2026-12-06
"""

from __future__ import annotations

from agent.llm import model_catalog


class _Item:
    def __init__(self, mid: str, created: int = 0):
        self.id = mid
        self.created = created


class _Page:
    def __init__(self, items):
        self.data = items


class _Models:
    def __init__(self, items):
        self._items = items

    def list(self):
        return _Page(self._items)


class _Client:
    def __init__(self, items):
        self.models = _Models(items)

    def close(self):
        pass


def _patch_client(monkeypatch, items):
    monkeypatch.setattr(model_catalog, "_make_client", lambda **_kw: _Client(items))


def test_newest_first_and_limit(monkeypatch):
    items = [
        _Item("old", 1),
        _Item("newest", 30),
        _Item("middle", 20),
    ]
    _patch_client(monkeypatch, items)
    ids, reason = model_catalog.fetch_with_reason(
        api_key="k", limit=2, newest_first=True
    )
    assert reason == ""
    assert ids == ["newest", "middle"]


def test_missing_created_keeps_order(monkeypatch):
    items = [_Item("a"), _Item("b"), _Item("c")]
    _patch_client(monkeypatch, items)
    ids, _ = model_catalog.fetch_with_reason(api_key="k", newest_first=True)
    assert ids == ["a", "b", "c"]


def test_default_keeps_vendor_order(monkeypatch):
    items = [_Item("a", 3), _Item("b", 1), _Item("c", 2)]
    _patch_client(monkeypatch, items)
    ids, _ = model_catalog.fetch_with_reason(api_key="k")
    assert ids == ["a", "b", "c"]
