"""Read the EESSI software metadata JSON into rows for the ``eessi_*`` tables.

Column meanings are in ``docs/schema.md``. Nothing is returned unless the whole file
parsed and has the expected shape.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from shelley_db.sources import base

URL = "https://www.eessi.io/api_data/data/eessi_api_metadata_software.json"
TIMEOUT = 120
_STACK_MODULE = "EESSI"


@dataclass(frozen=True)
class EessiModule:
    """One row of the ``eessi_module`` table."""

    module_id: int
    stack: str
    module: str
    software: str
    version: str
    version_suffix: str
    toolchain: str
    toolchain_version: str
    homepage: str | None
    description: str | None


@dataclass(frozen=True)
class EessiArch:
    """One row of the ``eessi_arch`` table."""

    module_id: int
    cpu_arch: str
    gpu_arch: str


@dataclass(frozen=True)
class EessiArchMap:
    """One row of the ``eessi_arch_map`` table."""

    stack: str
    host_arch: str
    eessi_arch: str


@dataclass(frozen=True)
class EessiExtension:
    """One row of the ``eessi_extension`` table."""

    module_id: int
    position: int
    type: str
    name: str
    version: str


@dataclass(frozen=True)
class EessiSnapshot:
    """Everything read from one download.

    ``info.hash`` and ``info.bytes`` cover the bytes as downloaded. ``info.version``
    is the file's ``timestamp``. ``source_copy`` is the JSON re-written with sorted
    keys and a one-space indent, lists in source order, UTF-8, one trailing newline.
    ``module_id`` values are 1-based positions in ``modules``.
    """

    info: base.SourceInfo
    modules: list[EessiModule]
    arches: list[EessiArch]
    arch_map: list[EessiArchMap]
    extensions: list[EessiExtension]
    source_copy: bytes


def _fetch(url: str) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:  # noqa: S310
            status = getattr(resp, "status", 200)
            if status != 200:
                raise base.SourceError(f"eessi: {url} returned HTTP {status}, want 200")
            return bytes(resp.read())
    except urllib.error.HTTPError as exc:
        raise base.SourceError(
            f"eessi: {url} returned HTTP {exc.code}, want 200"
        ) from exc
    except (urllib.error.URLError, OSError) as exc:
        raise base.SourceError(f"eessi: cannot fetch {url}: {exc}") from exc


def _need(obj: Any, key: str, kind: type | tuple[type, ...], where: str) -> Any:
    if not isinstance(obj, dict) or key not in obj:
        raise base.SourceError(f"eessi: missing key {key!r} in {where}")
    value = obj[key]
    if not isinstance(value, kind):
        raise base.SourceError(f"eessi: key {key!r} in {where} has the wrong type")
    return value


def read(url: str = URL, *, data: bytes | None = None) -> EessiSnapshot:
    """Fetch (or take ``data``) and parse the EESSI metadata. Raises ``SourceError``."""
    raw = data if data is not None else _fetch(url)
    try:
        doc = json.loads(raw)
    except ValueError as exc:
        raise base.SourceError(f"eessi: {url} is not valid JSON: {exc}") from exc
    top = "the top level"
    timestamp = _need(doc, "timestamp", str, top)
    arch_maps = _need(doc, "architectures_map", dict, top)
    software = _need(doc, "software", dict, top)
    if not software:
        raise base.SourceError("eessi: 'software' is empty")

    arch_map: list[EessiArchMap] = []
    for stack, mapping in arch_maps.items():
        if not isinstance(mapping, dict):
            raise base.SourceError(f"eessi: architectures_map[{stack!r}] is not a dict")
        for host, build in mapping.items():
            arch_map.append(EessiArchMap(stack, host, build or ""))

    modules: list[EessiModule] = []
    arches: list[EessiArch] = []
    extensions: list[EessiExtension] = []
    for name, entry in software.items():
        versions = _need(entry, "versions", list, f"software {name!r}")
        for i, ver in enumerate(versions):
            where = f"software {name!r} version #{i}"
            module = _need(ver, "module", dict, where)
            full = _need(module, "full_module_name", str, where + " module")
            where = f"software {name!r} module {full!r}"
            toolchain = _need(ver, "toolchain", dict, where)
            required = _need(ver, "required_modules", list, where)
            stacks = [
                m["module_version"]
                for m in required
                if isinstance(m, dict) and m.get("module_name") == _STACK_MODULE
            ]
            if not stacks:
                raise base.SourceError(
                    f"eessi: no EESSI/<stack> in 'required_modules' of {where}"
                )
            module_id = len(modules) + 1
            modules.append(
                EessiModule(
                    module_id=module_id,
                    stack=stacks[0],
                    module=full,
                    software=name,
                    version=_need(ver, "version", str, where),
                    version_suffix=ver.get("versionsuffix") or "",
                    toolchain=_need(toolchain, "name", str, where + " toolchain"),
                    toolchain_version=_need(
                        toolchain, "version", str, where + " toolchain"
                    ),
                    homepage=ver.get("homepage") or None,
                    description=ver.get("description") or None,
                )
            )
            gpu = ver.get("gpu_arch") or {}
            if not isinstance(gpu, dict):
                raise base.SourceError(f"eessi: 'gpu_arch' of {where} is not a dict")
            seen: set[tuple[str, str]] = set()
            cpus = list(_need(ver, "cpu_arch", list, where))
            cpus += [c for c in gpu if c not in cpus]
            for cpu in cpus:
                for g in gpu.get(cpu) or [""]:
                    if (cpu, g) not in seen:
                        seen.add((cpu, g))
                        arches.append(EessiArch(module_id, cpu, g))
            for pos, ext in enumerate(ver.get("extensions") or []):
                ewhere = f"{where} extension #{pos}"
                extensions.append(
                    EessiExtension(
                        module_id=module_id,
                        position=pos,
                        type=_need(ext, "type", str, ewhere),
                        name=_need(ext, "name", str, ewhere),
                        version=ext.get("version") or "",
                    )
                )

    copy = (
        json.dumps(doc, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    ).encode()
    info = base.SourceInfo(
        name="eessi",
        title="EESSI software metadata",
        path=url,
        version=timestamp,
        hash=base.sha256(raw),
        bytes=len(raw),
        license_name=None,
        license_path=None,
        read_at=base.utc_now(),
        attribution=(
            "EESSI software metadata (eessi.io); descriptions derived from EasyBuild easyconfigs, GPL-2.0; no licence stated"
        ),
        record_count=len(modules),
        record_unit="module versions",
    )
    return EessiSnapshot(info, modules, arches, arch_map, extensions, copy)
