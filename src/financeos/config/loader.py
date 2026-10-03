"""Load experiment configs: YAML parsing, ``extends`` resolution, deep merge (spec section 12)."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from financeos.config.schema import ConfigError


class _StrictLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of silently keeping the last one."""


def _construct_mapping(
    loader: _StrictLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    out: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in out:
            raise ConfigError(f"duplicate key {key!r} (line {key_node.start_mark.line + 1})")
        out[key] = loader.construct_object(value_node, deep=deep)
    return out


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_mapping)


@dataclass(frozen=True)
class RawConfig:
    """Merged config mapping and the inheritance chain (root parent first, the loaded file last)."""

    data: dict[str, Any]
    chain: tuple[Path, ...]


def deep_merge(parent: Mapping[str, Any], child: Mapping[str, Any]) -> dict[str, Any]:
    """Child wins key by key; nested mappings merge recursively; lists and scalars are replaced."""
    out = copy.deepcopy(dict(parent))
    for key, value in child.items():
        if isinstance(value, Mapping) and isinstance(out.get(key), Mapping):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(f"config file not found: {path}")
    try:
        data = yaml.load(
            path.read_text(encoding="utf-8"), Loader=_StrictLoader
        )  # SafeLoader subclass
    except ConfigError as exc:
        raise ConfigError(f"{path.name}: {exc}") from None
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path.name}: invalid YAML: {exc}") from None
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path.name}: top level must be a mapping, got {type(data).__name__}")
    return data


def load_raw(path: str | Path) -> RawConfig:
    """Read ``path`` and resolve its ``extends`` chain into one merged mapping."""
    path = Path(path).resolve()
    seen: list[Path] = []
    layers: list[dict[str, Any]] = []
    current: Path | None = path
    while current is not None:
        if current in seen:
            names = " -> ".join(p.name for p in [*seen, current])
            raise ConfigError(f"extends cycle: {names}")
        seen.append(current)
        data = _read_yaml(current)
        parent = data.pop("extends", None)
        layers.append(data)
        if parent is None:
            current = None
        elif isinstance(parent, str) and parent:
            current = (current.parent / parent).resolve()
        else:
            raise ConfigError(f"{current.name}: extends must be a file name string, got {parent!r}")
    merged: dict[str, Any] = {}
    for layer in reversed(layers):
        merged = deep_merge(merged, layer)
    return RawConfig(data=merged, chain=tuple(reversed(seen)))
