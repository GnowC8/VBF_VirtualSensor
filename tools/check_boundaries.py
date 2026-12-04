"""AST dependency rules and local import-cycle checks for the sole runtime package."""

import ast
import sys
from pathlib import Path

ALLOWED = {
    "core": {"core"},
    "acquisition": {"core", "acquisition"},
    "vision": {"core", "vision"},
    "sensing": {"core", "sensing"},
    "application": {"core", "application"},
    "ui": {"core", "application", "ui"},
    "main": {"core", "acquisition", "vision", "sensing", "application", "ui"},
    "__main__": {"main"},
}
LEGACY = {"application", "core", "infrastructure", "ui", "utils", "bowlvision", "main"}


def import_targets(tree: ast.AST, module: str, is_package: bool) -> list[str]:
    targets = []
    package = module.split(".") if is_package else module.split(".")[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                if node.level > len(package):
                    targets.append("<outside-package>")
                    continue
                base = package[: len(package) - node.level + 1]
                if node.module:
                    base.extend(node.module.split("."))
                prefix = ".".join(base)
            else:
                prefix = node.module or ""
            targets.extend(f"{prefix}.{alias.name}" for alias in node.names)
    return targets


def check_source(source: str, module: str, is_package: bool = False) -> list[str]:
    tree = ast.parse(source)
    errors = []
    if is_package:
        if any(
            not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Constant)
            for node in tree.body
        ):
            errors.append("package __init__ must contain only documentation")
    owner = module.split(".")[1] if "." in module else ""
    if owner not in ALLOWED and owner:
        errors.append(f"unknown module responsibility: {owner}")
    for target in import_targets(tree, module, is_package):
        parts = target.split(".")
        if parts[0] == "bowlfeeder":
            dependency = parts[1] if len(parts) > 1 else ""
            if dependency not in ALLOWED.get(owner, set()):
                errors.append(f"{owner} may not import {target}")
        elif parts[0] in LEGACY or parts[0] == "<outside-package>":
            errors.append(f"legacy/outside import: {target}")
        elif parts[0] not in sys.stdlib_module_names:
            approved = {
                "bowlfeeder.application.runtime": {"yaml"},
                "bowlfeeder.application.camera_preview": {"cv2", "numpy"},
                "bowlfeeder.acquisition.video_source": {"cv2", "numpy"},
                "bowlfeeder.vision.detector": {"numpy", "ultralytics"},
                "bowlfeeder.vision.annotation_assist": {
                    "numpy",
                    "ultralytics",
                    "torch",
                    "cv2",
                    "yaml",
                },
                "bowlfeeder.vision.template": {"numpy", "cv2"},
                "bowlfeeder.ui.workbench": {"fastapi", "pydantic", "cv2", "numpy"},
                "bowlfeeder.ui.offline": {"fastapi", "pydantic"},
                "bowlfeeder.ui.presenter": {"cv2", "numpy"},
                "bowlfeeder.ui.server": {
                    "fastapi",
                    "pydantic",
                    "starlette",
                    "uvicorn",
                    "httpx",
                    "websockets",
                },
                "bowlfeeder.ui.session": {"yaml"},
            }
            if parts[0] not in approved.get(module, set()):
                errors.append(f"unapproved third-party import: {target}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = ast.unparse(node.func)
            if name in {"__import__", "eval", "exec", "importlib.import_module"}:
                errors.append(f"dynamic code/import bypass: {name}")
        if isinstance(node, ast.Attribute) and ast.unparse(node) == "sys.path":
            errors.append("sys.path manipulation is forbidden")
    return errors


def check_repository(root: Path) -> list[str]:
    source_root = root / "src"
    package = source_root / "bowlfeeder"
    errors = []
    modules: dict[str, tuple[Path, ast.AST, bool]] = {}
    for path in source_root.glob("*/__init__.py"):
        if path.parent != package:
            errors.append(f"duplicate source package: {path.parent.name}")
    for path in sorted(package.rglob("*.py")):
        rel = path.relative_to(source_root).with_suffix("")
        is_package = path.name == "__init__.py"
        parts = rel.parts[:-1] if is_package else rel.parts
        module = ".".join(parts)
        source = path.read_text(encoding="utf-8")
        errors.extend(
            f"{path.relative_to(root)}: {error}"
            for error in check_source(source, module, is_package)
        )
        modules[module] = (path, ast.parse(source), is_package)
    if not modules:
        return ["no bowlfeeder source modules found"]
    graph: dict[str, set[str]] = {}
    for module, (_, tree, is_package) in modules.items():
        graph[module] = set()
        for target in import_targets(tree, module, is_package):
            while target and target not in modules:
                target = target.rpartition(".")[0]
            if target in modules:
                graph[module].add(target)
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(module: str) -> None:
        if module in visiting:
            errors.append(f"import cycle through {module}")
            return
        if module in done:
            return
        visiting.add(module)
        for target in sorted(graph[module]):
            visit(target)
        visiting.remove(module)
        done.add(module)

    for module in graph:
        visit(module)
    return errors


if __name__ == "__main__":
    failures = check_repository(Path(__file__).resolve().parents[1])
    print("\n".join(failures) if failures else "Dependency boundaries and import cycles: OK")
    raise SystemExit(bool(failures))
