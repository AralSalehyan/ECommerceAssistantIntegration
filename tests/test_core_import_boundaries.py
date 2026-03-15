from pathlib import Path


def test_core_has_no_adapter_imports():
    core_dir = Path("app/core")
    py_files = [p for p in core_dir.rglob("*.py") if p.is_file()]
    forbidden = ("from app.adapters", "import app.adapters")

    violations: list[str] = []
    for file_path in py_files:
        content = file_path.read_text(encoding="utf-8")
        for needle in forbidden:
            if needle in content:
                violations.append(f"{file_path}: contains '{needle}'")

    assert not violations, "Core import boundary violated:\n" + "\n".join(violations)
