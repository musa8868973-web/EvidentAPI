"""Import-boundary rules from docs/architecture.md section 2 and 3.

The scanner is itself tested against deliberately broken fixture trees, so a green result on the
real code base cannot be the product of a scanner that finds nothing.
Limitation: static imports only (dynamic ``importlib`` use is not detected).
"""

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
STDLIB = set(sys.stdlib_module_names)


@dataclass(frozen=True)
class Rule:
    directory: str  # relative to the backend root
    reason: str
    forbidden: tuple[str, ...] = ()  # module prefixes that must not be imported
    stdlib_only_except: tuple[str, ...] | None = None  # allow-list mode (pure code)


RULES = (
    Rule(
        "app/api",
        "API side is async-only: no sync session, no worker code",
        forbidden=("app.db.sync_session", "app.workers"),
    ),
    Rule(
        "app/services",
        "API-side services are async-only: no sync session, no worker code",
        forbidden=("app.db.sync_session", "app.workers"),
    ),
    Rule(
        "app/workers",
        "Worker side is sync-only: no async session/driver, no API-side services or routes",
        forbidden=("app.db.session", "sqlalchemy.ext.asyncio", "app.services", "app.api"),
    ),
    Rule(
        "app/domain",
        "Pure shared logic: standard library and app.domain only",
        stdlib_only_except=("app.domain", "__future__"),
    ),
    Rule(
        "agents",
        "Probe agents deploy independently and must not import control-plane code",
        forbidden=("app",),
    ),
)


def _matches(module: str, prefix: str) -> bool:
    return module == prefix or module.startswith(prefix + ".")


def _imported_modules(path: Path, root: Path) -> set[str]:
    """Absolute dotted names a file imports (relative imports are resolved)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    package = list(path.relative_to(root).with_suffix("").parts)[:-1]
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - (node.level - 1)]
                module = ".".join(base + ([node.module] if node.module else []))
            else:
                module = node.module or ""
            found.add(module)
            # `from app.db import session` imports the submodule app.db.session
            found.update(f"{module}.{alias.name}" for alias in node.names if module)
    return {m for m in found if m}


def scan(root: Path) -> tuple[list[str], int]:
    """Return (violations, number_of_files_scanned) for the rules under ``root``."""
    violations: list[str] = []
    scanned = 0
    for rule in RULES:
        directory = root / rule.directory
        if not directory.is_dir():
            continue  # packages such as app/domain are created when first needed
        for path in sorted(directory.rglob("*.py")):
            scanned += 1
            rel = path.relative_to(root).as_posix()
            for module in sorted(_imported_modules(path, root)):
                if rule.stdlib_only_except is not None:
                    top = module.split(".")[0]
                    allowed = top in STDLIB or any(
                        _matches(module, ok) for ok in rule.stdlib_only_except
                    )
                    if not allowed:
                        violations.append(f"{rel}: imports {module} ({rule.reason})")
                elif any(_matches(module, bad) for bad in rule.forbidden):
                    violations.append(f"{rel}: imports {module} ({rule.reason})")
    return violations, scanned


def test_codebase_respects_architecture_boundaries() -> None:
    violations, scanned = scan(BACKEND_DIR)
    assert scanned > 10, "scanner found almost no files; rules would pass vacuously"
    assert violations == []


def _write(root: Path, relative: str, source: str) -> None:
    target = root / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")


def test_scanner_detects_every_kind_of_violation(tmp_path: Path) -> None:
    _write(tmp_path, "app/api/v1/bad.py", "from app.db.sync_session import sync_session\n")
    _write(tmp_path, "app/services/bad.py", "import app.workers.tasks\n")
    _write(
        tmp_path, "app/workers/bad_async.py", "from sqlalchemy.ext.asyncio import AsyncSession\n"
    )
    _write(tmp_path, "app/workers/bad_from.py", "from app.db import session\n")
    _write(
        tmp_path, "app/workers/services/bad_service.py", "from app.services import auth_service\n"
    )
    _write(tmp_path, "app/workers/bad_relative.py", "from ..services import team_service\n")
    _write(tmp_path, "app/domain/bad_pure.py", "import sqlalchemy\nimport pydantic\n")
    _write(tmp_path, "agents/bad_agent.py", "from app.core.config import get_settings\n")

    violations, scanned = scan(tmp_path)
    text = "\n".join(violations)

    assert scanned == 8
    assert "app/api/v1/bad.py: imports app.db.sync_session" in text
    assert "app/services/bad.py: imports app.workers.tasks" in text
    assert "app/workers/bad_async.py: imports sqlalchemy.ext.asyncio" in text
    assert "app/workers/bad_from.py: imports app.db.session" in text
    assert "app/workers/services/bad_service.py: imports app.services" in text
    assert "app/workers/bad_relative.py: imports app.services" in text
    assert "app/domain/bad_pure.py: imports sqlalchemy" in text
    assert "app/domain/bad_pure.py: imports pydantic" in text
    assert "agents/bad_agent.py: imports app.core.config" in text


def test_scanner_accepts_compliant_code(tmp_path: Path) -> None:
    _write(tmp_path, "app/api/ok.py", "from app.db.session import get_engine\n")
    _write(tmp_path, "app/workers/ok.py", "from app.db.sync_session import sync_session\n")
    _write(
        tmp_path,
        "app/domain/ok.py",
        "from __future__ import annotations\nimport math\nfrom datetime import datetime\n"
        "from app.domain import other\n",
    )
    _write(tmp_path, "agents/ok.py", "import httpx\nfrom agents import config\n")

    violations, scanned = scan(tmp_path)

    assert scanned == 4
    assert violations == []
