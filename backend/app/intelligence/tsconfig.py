"""Minimal tsconfig.json parser for baseUrl + paths alias resolution."""

import json
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

_JSONC_COMMENT_RE = re.compile(r"//[^\n]*|/\*.*?\*/", re.DOTALL)
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")


@dataclass(frozen=True)
class TsConfigAliases:
    base_url: str | None = None
    paths: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def expand(self, specifier: str) -> list[str]:
        candidates: list[str] = []
        base = self.base_url.strip("/") if self.base_url else ""

        for pattern, targets in self.paths.items():
            if "*" in pattern:
                prefix, suffix = pattern.split("*", 1)
                if specifier.startswith(prefix) and specifier.endswith(suffix):
                    middle_end = len(specifier) - len(suffix) if suffix else len(specifier)
                    wildcard = specifier[len(prefix) : middle_end]
                    for target in targets:
                        mapped = target.replace("*", wildcard)
                        joined = f"{base}/{mapped}" if base else mapped
                        candidates.append(PurePosixPath(joined).as_posix())
            elif specifier == pattern:
                for target in targets:
                    joined = f"{base}/{target}" if base else target
                    candidates.append(PurePosixPath(joined).as_posix())

        if base and not specifier.startswith(".") and not specifier.startswith("/"):
            candidates.append(PurePosixPath(f"{base}/{specifier}").as_posix())
        return candidates


def parse_tsconfig(raw_text: str) -> TsConfigAliases:
    # shortcut: strips comments/trailing commas via regex; ignores "extends" chains until needed
    stripped = _JSONC_COMMENT_RE.sub("", raw_text)
    stripped = _TRAILING_COMMA_RE.sub(r"\1", stripped)
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        return TsConfigAliases()
    if not isinstance(data, dict):
        return TsConfigAliases()
    opts = data.get("compilerOptions")
    if not isinstance(opts, dict):
        return TsConfigAliases()

    base_url = opts.get("baseUrl") if isinstance(opts.get("baseUrl"), str) else None
    raw_paths = opts.get("paths")
    paths: dict[str, tuple[str, ...]] = {}
    if isinstance(raw_paths, dict):
        for k, v in raw_paths.items():
            if isinstance(k, str) and isinstance(v, list):
                paths[k] = tuple(item for item in v if isinstance(item, str))
    return TsConfigAliases(base_url=base_url, paths=paths)
