#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
uv run _src/dev_code_dump.py
"""

import json
import re
from datetime import datetime
from pathlib import Path

# 預設路徑與排除設定
ROOT_DIR = Path(__file__).resolve().parent.parent
CURRENT_SCRIPT = Path(__file__).resolve()

EXCLUDED_DIRS = {
    "bin",
    "_bin",
    "_runtime",
    "_models",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    "build",
    "dist",
    ".git",
    ".idea",
    ".vscode",
}

ALLOWED_EXTENSIONS = {
    ".bat",
    ".ps1",
    ".psm1",
    ".json",
    ".py",
    ".toml",
    ".md",
    ".yaml",
    ".yml",
}


def get_project_metadata(base_dir: Path) -> tuple[str, str]:
    """從 settings.json 與 CHANGELOG.md 解析專案名稱與版本號。"""
    app_name = None
    version = None

    # 1. 優先從根目錄 settings.json 讀取（相容舊版 _config/settings.json）
    candidate_paths = [
        base_dir / "settings.json",
        base_dir / "_config" / "settings.json",
    ]
    for settings_path in candidate_paths:
        if settings_path.is_file():
            try:
                data = json.loads(settings_path.read_text(encoding="utf-8-sig"))
                proj = data.get("Project") or data.get("project")
                if isinstance(proj, dict):
                    app_name = proj.get("Name") or proj.get("name") or app_name
                    version = proj.get("Version") or proj.get("version") or version

                app_name = data.get("AppName") or data.get("app_name") or app_name
                version = data.get("Version") or data.get("version") or version
                break
            except Exception as e:
                print(f"[警告] 解析 {settings_path.name} 失敗：{e}")

    # 2. 若 settings.json 未設定版本，則退回從 CHANGELOG.md 抓取最新版本號
    if not version:
        changelog_path = base_dir / "CHANGELOG.md"
        if changelog_path.is_file():
            try:
                content = changelog_path.read_text(encoding="utf-8-sig")
                match = re.search(r"^##\s+\[?v?(\d+\.\d+\.\d+)\]?", content, re.MULTILINE)
                if match:
                    version = match.group(1)
            except Exception as e:
                print(f"[警告] 解析 CHANGELOG.md 失敗：{e}")

    final_name = str(app_name or "LoreBox").strip()
    clean_version = str(version or "0.1.0").lstrip("v").strip()
    return final_name, clean_version


def is_target_file(file_path: Path, base_dir: Path) -> bool:
    """判斷檔案是否應該納入匯出清單。"""
    # 排除腳本自身，避免把自己打包進 dump.txt
    if file_path.resolve() == CURRENT_SCRIPT:
        return False

    # 排除既有匯出檔
    if file_path.name.lower().endswith("_dump.txt"):
        return False

    # 檢查路徑中是否包含排除目錄
    rel_parts = file_path.relative_to(base_dir).parts[:-1]
    if any(part in EXCLUDED_DIRS for part in rel_parts):
        return False

    # .txt 僅保留 requirements.txt
    ext = file_path.suffix.lower()
    if ext == ".txt":
        return file_path.name.lower() == "requirements.txt"

    return ext in ALLOWED_EXTENSIONS


def build_tree_lines(current_dir: Path, target_set: set[Path], prefix: str = "") -> list[str]:
    """遞迴建立與目錄樹結構一致的視覺化文字行。"""
    lines: list[str] = []

    def has_valid_files(directory: Path) -> bool:
        return any(directory in f.parents for f in target_set)

    try:
        entries = list(current_dir.iterdir())
    except PermissionError:
        return lines

    valid_entries = [
        e for e in entries
        if (e.is_dir() and e.name not in EXCLUDED_DIRS and has_valid_files(e))
        or (e.is_file() and e in target_set)
    ]

    # 目錄優先，其次依名稱排序
    valid_entries.sort(key=lambda p: (not p.is_dir(), p.name.lower()))

    for idx, entry in enumerate(valid_entries):
        is_last = idx == len(valid_entries) - 1
        connector = "└── " if is_last else "├── "
        lines.append(f"{prefix}{connector}{entry.name}")

        if entry.is_dir():
            next_prefix = prefix + ("    " if is_last else "│   ")
            lines.extend(build_tree_lines(entry, target_set, next_prefix))

    return lines


def invoke_code_dump() -> None:
    try:
        app_name, ver_tag = get_project_metadata(ROOT_DIR)
        safe_app_name = re.sub(r'[\\/:*?"<>|\s]+', "", app_name).strip() or "LoreBox"

        output_file = f"{safe_app_name}_v{ver_tag}_dump.txt"
        output_path = ROOT_DIR / output_file

        target_files = sorted(
            [p for p in ROOT_DIR.rglob("*") if p.is_file() and is_target_file(p, ROOT_DIR)],
            key=lambda p: str(p.relative_to(ROOT_DIR)).lower(),
        )
        target_set = set(target_files)

        export_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        output_lines = [
            "=== PROJECT METADATA ===",
            f"Project Name : {app_name}",
            f"Version      : v{ver_tag}",
            f"Exported At  : {export_time}",
            f"Total Files  : {len(target_files)}",
            "",
            "=== PROJECT DIRECTORY TREE ===",
            ROOT_DIR.name,
            *build_tree_lines(ROOT_DIR, target_set),
            "",
            "=== SOURCE CODE DUMP ===",
        ]

        for file_path in target_files:
            rel_path = file_path.relative_to(ROOT_DIR)
            output_lines.append(f"=== FILE: {rel_path} ===")
            try:
                content = file_path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                content = file_path.read_text(encoding="utf-8", errors="replace")
            output_lines.append(content)
            output_lines.append("")

        output_path.write_text("\n".join(output_lines), encoding="utf-8", newline="\n")
        print(f"\n[成功] 已匯出 {len(target_files)} 個檔案至：{output_path}")

    except Exception as exc:
        print(f"\n[錯誤] 匯出失敗：{exc}")


if __name__ == "__main__":
    invoke_code_dump()