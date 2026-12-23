#!/usr/bin/env python3
"""公開ルール11文書だけを生成する。既定は確認のみ、--applyで生成物を保存する。"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
from zoneinfo import ZoneInfo


REPOSITORY = "Baku49/cube-site"
MANIFEST_PATH = "docs/rules-manifest.json"
MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
CUBE_NAMES = {
    "metacube": "メタキューブ", "dm-powdra": "デュエマパワドラ",
    "all-in": "オールイン", "okido": "オーキドドラフト",
}
DOCUMENTS = (
    ("metacube", "rule", "ルール"),
    ("metacube", "floor", "フロアルール"),
    ("metacube", "glossary", "用語集"),
    ("metacube", "summary", "ルールサマリー"),
    ("dm-powdra", "rule", "ルール"),
    ("dm-powdra", "glossary", "用語集"),
    ("dm-powdra", "aid", "ルールエイドとヒント"),
    ("all-in", "rule", "ルール"),
    ("all-in", "hint", "ヒント"),
    ("okido", "rule", "ルール"),
    ("okido", "aid", "ルールエイドとヒント"),
)


def document_paths(slug: str, document_id: str) -> tuple[str, str]:
    output_name = "rules" if document_id == "rule" else document_id
    return f"src/{slug}/{document_id}.md", f"docs/{slug}/{output_name}.html"


def json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def checked_commit(value: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{40}", value):
        raise ValueError("原稿コミットは40桁のSHAで指定してください")
    return value


def git_output(root: pathlib.Path, *args: str) -> bytes:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError("原稿コミットの確認に失敗しました。Gitに保存済みの原稿を使用してください")
    return result.stdout


def verify_source_commit(root: pathlib.Path, source_commit: str, sources: dict[str, bytes]) -> None:
    """公開manifestの参照先と、実際に生成に使う原稿のbytesを一致させる。"""
    checked_commit(source_commit)
    for source_path, content in sources.items():
        if git_output(root, "show", f"{source_commit}:{source_path}") != content:
            raise ValueError(f"原稿が指定コミットと一致しません: {source_path}")


def source_date(root: pathlib.Path, source_commit: str) -> str:
    timestamp = git_output(root, "show", "-s", "--format=%cI", source_commit).decode("ascii").strip()
    return format_source_date(timestamp)


def format_source_date(timestamp: str) -> str:
    instant = datetime.datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    if instant.tzinfo is None:
        raise ValueError("原稿コミットの日時にタイムゾーンがありません")
    return instant.astimezone(ZoneInfo("Asia/Tokyo")).strftime("%Y年%m月%d日")


def check_regular_path(root: pathlib.Path, relative_path: str) -> None:
    current = root
    for part in pathlib.PurePosixPath(relative_path).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"原稿と生成先にはシンボリックリンクを使用できません: {relative_path}")


def read_sources(root: pathlib.Path) -> dict[str, bytes]:
    result = {}
    for slug, document_id, _ in DOCUMENTS:
        source_path, _ = document_paths(slug, document_id)
        file = root / source_path
        check_regular_path(root, source_path)
        content = file.read_bytes()
        if not content or len(content) > MAX_DOCUMENT_BYTES:
            raise ValueError(f"原稿のサイズが不正です: {source_path}")
        text = content.decode("utf-8", errors="strict")
        if not text.strip() or "\0" in text:
            raise ValueError(f"原稿の本文が不正です: {source_path}")
        result[source_path] = content
    return result



def build_plan(root: pathlib.Path, source_commit: str, updated: str) -> dict:
    """既存rendererを隔離コピーで使い、カードページ等の生成処理を実行しない。"""
    checked_commit(source_commit)
    sources = read_sources(root)
    manifest = {"schemaVersion": 1, "sourceRepository": REPOSITORY, "sourceCommit": source_commit, "documents": []}
    outputs = {}
    with tempfile.TemporaryDirectory(prefix="cube-rules-") as temporary:
        workspace = pathlib.Path(temporary)
        shutil.copyfile(root / "build.py", workspace / "build.py")
        for name, content in sources.items():
            target = workspace / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        # build.pyのOUT.mkdirも隔離先で行われるため、確認のみの実行はリポジトリを書き換えない。
        spec = importlib.util.spec_from_file_location("cube_rules_renderer", workspace / "build.py")
        renderer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(renderer)
        renderer.UPDATED = updated
        cubes = {cube["slug"]: cube for cube in renderer.CUBES}
        for slug, document_id, label in DOCUMENTS:
            source_path, output_path = document_paths(slug, document_id)
            content = sources[source_path]
            if document_id == "summary":
                generated = renderer.render_summary(cubes[slug], content.decode("utf-8")).encode("utf-8")
            else:
                if document_id == "glossary":
                    renderer.build_glossary(cubes[slug])
                else:
                    renderer.build_article(cubes[slug], f"{document_id}.md", pathlib.PurePosixPath(output_path).name, label,
                                           "rules" if document_id == "rule" else document_id)
                generated = (workspace / output_path).read_bytes()
            if b"<html" not in generated or b"</html>" not in generated:
                raise ValueError(f"生成ページのHTMLが不完全です: {output_path}")
            outputs[output_path] = generated
            manifest["documents"].append({
                "slug": slug, "id": document_id, "title": f"{CUBE_NAMES[slug]} {label}",
                "sourcePath": source_path, "outputPath": output_path, "format": "markdown",
                "sha256": hashlib.sha256(content).hexdigest(), "byteLength": len(content),
            })
    outputs[MANIFEST_PATH] = json_bytes(manifest)
    return {"manifest": manifest, "outputs": outputs, "sources": sources}


def changed_paths(root: pathlib.Path, plan: dict) -> list[str]:
    for name in plan["outputs"]:
        check_regular_path(root, name)
    return [name for name, content in plan["outputs"].items()
            if not (root / name).is_file() or (root / name).read_bytes() != content]


def apply_plan(root: pathlib.Path, plan: dict) -> list[str]:
    allowed = {document_paths(slug, document_id)[1] for slug, document_id, _ in DOCUMENTS} | {MANIFEST_PATH}
    if set(plan["outputs"]) != allowed:
        raise ValueError("生成物の一覧が公開ルールの範囲と一致しません")
    changed = changed_paths(root, plan)
    for name in changed:
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".rules-", dir=target.parent, delete=False) as temporary:
            temporary.write(plan["outputs"][name])
            temporary_path = pathlib.Path(temporary.name)
        try:
            temporary_path.chmod(0o644)
            os.replace(temporary_path, target)
        finally:
            temporary_path.unlink(missing_ok=True)
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="検証済みのルールHTMLとmanifestを保存する")
    parser.add_argument("--source-commit", help="原稿を取得した40桁のコミットSHA（既定: HEAD）")
    args = parser.parse_args(argv)
    root = pathlib.Path(__file__).resolve().parents[1]
    source_commit = checked_commit(args.source_commit or git_output(root, "rev-parse", "HEAD").decode("ascii").strip())
    plan = build_plan(root, source_commit, source_date(root, source_commit))
    verify_source_commit(root, source_commit, plan["sources"])
    changed = apply_plan(root, plan) if args.apply else changed_paths(root, plan)
    print(json.dumps({
        "dryRun": not args.apply, "sourceCommit": source_commit,
        "documentCount": len(plan["manifest"]["documents"]), "changedFiles": changed,
        "manifestSha256": hashlib.sha256(plan["outputs"][MANIFEST_PATH]).hexdigest(),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as error:
        raise SystemExit(str(error))
