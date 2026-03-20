from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType


def _resolve(path_entry: str) -> Path | None:
    if not path_entry:
        return None
    try:
        return Path(path_entry).resolve()
    except OSError:
        return None


def _load_dashboard_main() -> ModuleType:
    current_file = Path(__file__).resolve()
    dashboard_dir = current_file.parent.resolve()
    repo_root = current_file.parents[2].resolve()

    sys.path = [
        entry
        for entry in sys.path
        if _resolve(entry) not in {dashboard_dir, current_file}
    ]
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))

    current_app_module = sys.modules.get("app")
    if current_app_module is not None:
        module_file = getattr(current_app_module, "__file__", None)
        resolved_module_file = Path(module_file).resolve() if module_file else None
        if resolved_module_file == current_file or not hasattr(current_app_module, "__path__"):
            sys.modules.pop("app", None)

    module_name = "market_scenario_dashboard_main"
    sys.modules.pop(module_name, None)
    module_path = dashboard_dir / "main.py"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load dashboard module from {module_path}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


dashboard_main = _load_dashboard_main()
main = dashboard_main.main


if __name__ == "__main__":
    main()
