#!/usr/bin/env python3
"""指定コミットのPagesビルド完了と、公開済みルールmanifestの一致を確認する。"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import time
import urllib.error
import urllib.request

from build_rules import DOCUMENTS, REPOSITORY, checked_commit, document_paths

MANIFEST_URL = "https://baku49.github.io/cube-site/rules-manifest.json"
MAX_MANIFEST_BYTES = 256 * 1024


class PublicationSuperseded(RuntimeError):
    """Pagesが公開を完了する前にmainが更新された。最新原稿からの再生成が必要。"""


def github_api(path: str) -> object:
    # GH_TOKENはghからapi.github.comにだけ送る。公開ページの取得には利用しない。
    response = subprocess.run(
        ["gh", "api", "--hostname", "github.com", "-H", "Accept: application/vnd.github+json", path],
        capture_output=True, check=False, timeout=45,
    )
    if response.returncode:
        raise RuntimeError("GitHub Pagesの状態取得に失敗しました")
    return json.loads(response.stdout)


def fetch_live_manifest(source_commit: str) -> dict | None:
    request = urllib.request.Request(
        f"{MANIFEST_URL}?source={checked_commit(source_commit)}",
        headers={"Cache-Control": "no-cache", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            content = response.read(MAX_MANIFEST_BYTES + 1)
        if len(content) > MAX_MANIFEST_BYTES:
            raise ValueError("公開manifestのサイズが上限を超えています")
        value = json.loads(content.decode("utf-8"))
        return value if isinstance(value, dict) else None
    except urllib.error.HTTPError as error:
        if error.code == 404 or error.code >= 500:
            return None
        raise RuntimeError("公開manifestの取得が拒否されました") from error
    except (urllib.error.URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def read_expected_manifest(path: pathlib.Path) -> dict:
    content = path.read_bytes()
    if len(content) > MAX_MANIFEST_BYTES:
        raise ValueError("確認対象manifestのサイズが上限を超えています")
    manifest = json.loads(content)
    if manifest.get("schemaVersion") != 1 or manifest.get("sourceRepository") != REPOSITORY:
        raise ValueError("確認対象manifestの形式またはリポジトリが不正です")
    checked_commit(manifest.get("sourceCommit", ""))
    documents = manifest.get("documents", [])
    expected = {document_paths(slug, document_id) for slug, document_id, _ in DOCUMENTS}
    actual = {(entry.get("sourcePath"), entry.get("outputPath")) for entry in documents}
    if len(documents) != len(DOCUMENTS) or actual != expected:
        raise ValueError("確認対象manifestの文書一覧が不正です")
    return manifest


def wait_for_publication(expected_commit: str, manifest: dict, *, timeout: float = 900,
                         poll_interval: float = 10, api=github_api, fetch=fetch_live_manifest,
                         clock=time.monotonic, sleep=time.sleep) -> dict:
    checked_commit(expected_commit)
    if timeout <= 0 or poll_interval <= 0:
        raise ValueError("待機時間は正の値にしてください")
    deadline = clock() + timeout
    while True:
        builds = api(f"repos/{REPOSITORY}/pages/builds?per_page=100")
        if not isinstance(builds, list):
            raise ValueError("Pagesビルド一覧の形式が不正です")
        matches = [build for build in builds if build.get("commit") == expected_commit]
        if any(build.get("status") == "built" for build in matches):
            if fetch(manifest["sourceCommit"]) == manifest:
                return {"status": "published", "pagesCommit": expected_commit,
                        "sourceCommit": manifest["sourceCommit"], "documentCount": len(manifest["documents"])}
        elif matches and matches[0].get("status") in ("errored", "failed", "cancelled"):
            raise RuntimeError("対象コミットのPagesビルドに失敗しました")
        current_ref = api(f"repos/{REPOSITORY}/git/ref/heads/main")
        current_commit = checked_commit(current_ref.get("object", {}).get("sha", ""))
        if current_commit != expected_commit:
            raise PublicationSuperseded("公開確認中にmainが更新されました。最新原稿から再生成します")
        remaining = deadline - clock()
        if remaining <= 0:
            raise TimeoutError("対象コミットのbuiltと公開manifestの一致を制限時間内に確認できませんでした")
        sleep(min(poll_interval, remaining))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages-commit", required=True, help="公開する生成物コミットの40桁SHA")
    parser.add_argument("--manifest", default="docs/rules-manifest.json", type=pathlib.Path)
    parser.add_argument("--timeout", type=float, default=900)
    args = parser.parse_args(argv)
    result = wait_for_publication(args.pages_commit, read_expected_manifest(args.manifest), timeout=args.timeout)
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PublicationSuperseded as error:
        print(str(error), flush=True)
        raise SystemExit(75)
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
        raise SystemExit(str(error))
