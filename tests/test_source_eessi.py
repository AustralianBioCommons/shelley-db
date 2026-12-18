"""Tests for shelley_db.sources.eessi (offline; sample JSON is built here)."""

import copy
import json
import urllib.error
import urllib.request
from typing import Any

import pytest

from shelley_db.sources import base as sh_base
from shelley_db.sources import eessi as sh_eessi


def _version(module: str, stack: str = "2023.06", **over: Any) -> dict[str, Any]:
    name, _, mver = module.partition("/")
    ver: dict[str, Any] = {
        "module": {"full_module_name": module, "module_name": name},
        "toolchain": {"name": "GCCcore", "version": "12.3.0"},
        "required_modules": [
            {"module_name": "EESSI", "module_version": stack},
            {"module_name": "GCCcore", "module_version": "12.3.0"},
        ],
        "cpu_arch": ["x86_64/generic", "x86_64/amd/zen3"],
        "gpu_arch": {},
        "version": mver.split("-")[0],
        "versionsuffix": "",
        "homepage": "https://example.org",
        "description": "A tool",
        "extensions": [],
        "license": [],
    }
    ver.update(over)
    return ver


@pytest.fixture
def doc() -> dict[str, Any]:
    return {
        "timestamp": "2026-01-02T03:04:05Z",
        "architectures_map": {
            "2023.06": {"x86_64/amd/zen5": "x86_64/amd/zen4", "riscv64/generic": ""},
            "2025.06": {"x86_64/amd/zen5": "x86_64/amd/zen5"},
        },
        "gpu_architectures_map": {},
        "category_details": {},
        "extra": 1,
        "software": {
            "BWA": {"versions": [_version("BWA/0.7.18-GCCcore-12.3.0")]},
            "CUDA-Samples": {
                "versions": [
                    _version(
                        "CUDA-Samples/12.1-CUDA-12.1.1",
                        "2025.06",
                        versionsuffix="-CUDA-12.1.1",
                        gpu_arch={"x86_64/amd/zen3": ["nvidia/cc80", "nvidia/cc90"]},
                    )
                ]
            },
            "R-bundle": {
                "versions": [
                    _version(
                        "R-bundle/1-foss",
                        extensions=[
                            {"type": "r", "name": "Seurat", "version": "5.0.1"},
                            {"type": "r", "name": "Seurat", "version": "5.0.1"},
                            {"type": "python", "name": "numpy"},
                        ],
                        homepage=None,
                        description="",
                    )
                ]
            },
        },
    }


def _raw(doc: dict[str, Any]) -> bytes:
    return json.dumps(doc).encode()


def test_module_rows(doc: dict[str, Any]) -> None:
    snap = sh_eessi.read(data=_raw(doc))
    got = [(m.module_id, m.stack, m.module, m.software) for m in snap.modules]
    expect = [
        (1, "2023.06", "BWA/0.7.18-GCCcore-12.3.0", "BWA"),
        (2, "2025.06", "CUDA-Samples/12.1-CUDA-12.1.1", "CUDA-Samples"),
        (3, "2023.06", "R-bundle/1-foss", "R-bundle"),
    ]
    assert got == expect
    assert snap.modules[0].toolchain == "GCCcore"
    assert snap.modules[1].version_suffix == "-CUDA-12.1.1"


def test_arch_rows_cpu_only_and_gpu(doc: dict[str, Any]) -> None:
    snap = sh_eessi.read(data=_raw(doc))
    got = [(a.cpu_arch, a.gpu_arch) for a in snap.arches if a.module_id == 2]
    expect = [
        ("x86_64/generic", ""),
        ("x86_64/amd/zen3", "nvidia/cc80"),
        ("x86_64/amd/zen3", "nvidia/cc90"),
    ]
    assert got == expect
    assert len([a for a in snap.arches if a.module_id == 1]) == 2


def test_arch_map_rows(doc: dict[str, Any]) -> None:
    got = sh_eessi.read(data=_raw(doc)).arch_map
    expect = [
        sh_eessi.EessiArchMap("2023.06", "x86_64/amd/zen5", "x86_64/amd/zen4"),
        sh_eessi.EessiArchMap("2023.06", "riscv64/generic", ""),
        sh_eessi.EessiArchMap("2025.06", "x86_64/amd/zen5", "x86_64/amd/zen5"),
    ]
    assert got == expect


def test_extensions_keep_duplicates_and_order(doc: dict[str, Any]) -> None:
    got = [
        (e.module_id, e.position, e.type, e.name, e.version)
        for e in sh_eessi.read(data=_raw(doc)).extensions
    ]
    expect = [
        (3, 0, "r", "Seurat", "5.0.1"),
        (3, 1, "r", "Seurat", "5.0.1"),
        (3, 2, "python", "numpy", ""),  # missing version
    ]
    assert got == expect


def test_missing_optional_fields_become_null_or_empty(doc: dict[str, Any]) -> None:
    ver = doc["software"]["BWA"]["versions"][0]
    del ver["versionsuffix"], ver["homepage"], ver["description"], ver["extensions"]
    del ver["gpu_arch"]
    got = sh_eessi.read(data=_raw(doc)).modules[0]
    assert (got.version_suffix, got.homepage, got.description) == (
        "",
        None,
        None,
    )
    assert sh_eessi.read(data=_raw(doc)).modules[2].homepage is None


def test_info_and_source_copy(doc: dict[str, Any]) -> None:
    raw = _raw(doc)
    snap = sh_eessi.read("http://x/e.json", data=raw)
    assert snap.info.hash == sh_base.sha256(raw)
    assert snap.info.bytes == len(raw)
    assert snap.info.version == "2026-01-02T03:04:05Z"
    assert (snap.info.record_count, snap.info.record_unit) == (3, "module versions")
    assert snap.info.path == "http://x/e.json"
    text = snap.source_copy.decode()
    assert text == json.dumps(doc, sort_keys=True, indent=1) + "\n"
    assert text.splitlines()[1] == ' "architectures_map": {'
    assert json.loads(text) == doc  # unknown keys survive, list order kept


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (lambda d: d.pop("timestamp"), "missing key 'timestamp'"),
        (lambda d: d.pop("software"), "missing key 'software'"),
        (lambda d: d.pop("architectures_map"), "architectures_map"),
        (lambda d: d["software"].clear(), "empty"),
        (lambda d: d["software"]["BWA"].pop("versions"), "'versions'.*'BWA'"),
        (
            lambda d: d["software"]["BWA"]["versions"][0].pop("toolchain"),
            "'toolchain'.*'BWA'",
        ),
        (
            lambda d: d["software"]["BWA"]["versions"][0].pop("cpu_arch"),
            "'cpu_arch'.*'BWA'",
        ),
        (
            lambda d: d["software"]["BWA"]["versions"][0].update(required_modules=[]),
            "EESSI/<stack>.*'BWA'",
        ),
    ],
)
def test_bad_shape_raises(doc: dict[str, Any], mutate: Any, match: str) -> None:
    bad = copy.deepcopy(doc)
    mutate(bad)
    with pytest.raises(sh_base.SourceError, match=match):
        sh_eessi.read(data=_raw(bad))


def test_invalid_json_raises() -> None:
    with pytest.raises(sh_base.SourceError, match="not valid JSON"):
        sh_eessi.read(data=b"{nope")


class _Resp:
    def __init__(self, status: int, body: bytes) -> None:
        self.status = status
        self.body = body

    def __enter__(self) -> "_Resp":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def test_network_error_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise urllib.error.URLError("no route")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    with pytest.raises(sh_base.SourceError, match="cannot fetch"):
        sh_eessi.read()


def test_http_error_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(url: str, **kwargs: object) -> None:
        raise urllib.error.HTTPError(url, 503, "down", None, None)  # type: ignore[arg-type]

    monkeypatch.setattr(urllib.request, "urlopen", deny)
    with pytest.raises(sh_base.SourceError, match="HTTP 503"):
        sh_eessi.read()


def test_non_200_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Resp(204, b""))
    with pytest.raises(sh_base.SourceError, match="HTTP 204"):
        sh_eessi.read()


def test_fetch_ok_uses_body(
    monkeypatch: pytest.MonkeyPatch, doc: dict[str, Any]
) -> None:
    raw = _raw(doc)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: _Resp(200, raw))
    assert sh_eessi.read().info.hash == sh_base.sha256(raw)
