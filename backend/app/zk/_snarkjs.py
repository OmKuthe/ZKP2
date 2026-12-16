# backend/app/zk/_snarkjs.py
"""
Locate the snarkjs CLI command prefix, cross-platform.

Background:
  - Windows dev: `snarkjs` is installed globally via npm → on PATH as
    `snarkjs.ps1` / `snarkjs.cmd`. `node_modules` also has
    `snarkjs/build/cli.cjs`.
  - Render (Linux): nixpacks installs `snarkjs` globally → `snarkjs`
    on PATH (a real executable, not a shim).

`subprocess.run(['snarkjs', ...])` without `shell=True` cannot resolve
a `.ps1`/`.cmd` shim on Windows → `[WinError 2] The system cannot find
the file specified`. On Linux `snarkjs` is a real ELF executable, so
plain `['snarkjs']` works fine there.

Strategy (first match wins):
  1. Local `backend/node_modules/snarkjs/build/cli.cjs`  → ['node', '<abs path>']
     (most reliable on dev — no PATH dependency, real .cjs file)
  2. Local `node_modules/snarkjs/build/cli.cjs` at project root → same
     (monorepo / root-hoisted node_modules fallback)
  3. `shutil.which('snarkjs')` → on Windows, prefer the `.cmd` shim
     over the `.ps1` one; on Linux, use plain ['snarkjs']
  4. Last resort → ['npx', 'snarkjs'] (may fail on Windows)
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

# `_snarkjs.py` lives at backend/app/zk/_snarkjs.py
# parents[0] = app/zk
# parents[1] = app
# parents[2] = backend          ← _BACKEND_DIR
# parents[3] = project root     ← optional hoist fallback
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_PROJECT_ROOT = Path(__file__).resolve().parents[3]


def _find_local_cli() -> Path | None:
    """Search common locations for the local snarkjs cli.cjs."""
    candidates = [
        _BACKEND_DIR / "node_modules" / "snarkjs" / "build" / "cli.cjs",
        _PROJECT_ROOT / "node_modules" / "snarkjs" / "build" / "cli.cjs",
    ]
    for p in candidates:
        if p.exists():
            return p
    return None


def _find_global_snarkjs() -> list[str] | None:
    """
    Return the command prefix for a globally-installed snarkjs,
    or None if not found.

    On Windows: `which('snarkjs')` resolves to `snarkjs.ps1` (npm shim).
    subprocess can't run .ps1 directly — so if a `.cmd` sibling exists
    (npm always creates both), prefer that. If neither shim is runnable
    (e.g. only .ps1 exists), returning None forces fallback to npx.
    """
    found = shutil.which("snarkjs")
    if not found:
        return None

    if sys.platform == "win32":
        # npm creates snarkjs.ps1, snarkjs.cmd, snarkjs (POSIX-style shell script)
        # on Windows. Prefer the .cmd — subprocess can run .cmd natively.
        p = Path(found)
        cmd_shim = p.with_suffix(".cmd")
        if cmd_shim.exists():
            return [str(cmd_shim)]
        # If we got a .ps1 but no .cmd, don't return it — subprocess can't
        # execute .ps1 without shell=True. Return None so caller falls back.
        if p.suffix.lower() == ".ps1":
            return None
        # Could be a real .exe (rare on Windows) — safe to use directly
        return [found]

    # Linux / macOS: snarkjs is a real executable
    return [found]


def snarkjs_cmd_prefix() -> list[str]:
    """
    Return the command prefix to invoke snarkjs — e.g.
        ['snarkjs'] or ['node', 'D:/.../cli.cjs'] or ['C:/.../snarkjs.cmd'].

    Callers append the snarkjs subcommand args:
        cmd = snarkjs_cmd_prefix() + ['wtns', 'calculate', ...]
    """
    # 1-2. Local cli.cjs (backend, then project root)
    local_cli = _find_local_cli()
    if local_cli is not None:
        return ["node", str(local_cli)]

    # 3. Global snarkjs on PATH
    global_prefix = _find_global_snarkjs()
    if global_prefix is not None:
        return global_prefix

    # 4. Last resort — npx (may fail on Windows without shell=True)
    return ["npx", "snarkjs"]