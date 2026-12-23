"""別コミット・古いmanifest・未完了ビルドを公開成功にしないことを検証する。"""

import io
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import verify_rules_publication as publication


COMMIT = "b" * 40
SOURCE = "a" * 40
MANIFEST = {"schemaVersion": 1, "sourceRepository": "Baku49/cube-site", "sourceCommit": SOURCE,
            "documents": [{"sha256": "c" * 64, "byteLength": 12}]}


class PublicationTests(unittest.TestCase):
    def wait(self, builds, manifests, *, head=COMMIT, timeout=3):
        elapsed = [0]
        def sleep(duration):
            elapsed[0] += duration
        def api(path):
            if "/pages/builds?" in path:
                return builds[min(int(elapsed[0]), len(builds) - 1)]
            return {"object": {"sha": head}}
        fetch = mock.Mock(side_effect=manifests)
        result = publication.wait_for_publication(
            COMMIT, MANIFEST, api=api, fetch=fetch, timeout=timeout, poll_interval=1,
            clock=lambda: elapsed[0], sleep=sleep,
        )
        return result, fetch, elapsed[0]

    def test_other_commit_built_and_queued_are_not_success(self):
        sequence = [
            [{"commit": "d" * 40, "status": "built"}],
            [{"commit": COMMIT, "status": "queued"}],
            [{"commit": COMMIT, "status": "built"}],
        ]
        result, fetch, elapsed = self.wait(sequence, [MANIFEST])
        self.assertEqual(result["status"], "published")
        self.assertEqual(result["pagesCommit"], COMMIT)
        self.assertEqual(elapsed, 2)
        fetch.assert_called_once_with(SOURCE)

    def test_built_still_waits_until_all_manifest_fields_match(self):
        old = {**MANIFEST, "sourceCommit": "d" * 40}
        wrong_hash = {**MANIFEST, "documents": [{"sha256": "e" * 64, "byteLength": 12}]}
        result, fetch, elapsed = self.wait([[{"commit": COMMIT, "status": "built"}]], [old, wrong_hash, MANIFEST])
        self.assertEqual(result["status"], "published")
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(elapsed, 2)

    def test_build_failure_stops_without_fetching_live_manifest(self):
        with self.assertRaisesRegex(RuntimeError, "ビルドに失敗"):
            self.wait([[{"commit": COMMIT, "status": "errored"}]], [])

    def test_concurrent_main_update_requires_rebuild(self):
        with self.assertRaises(publication.PublicationSuperseded):
            self.wait([[{"commit": "d" * 40, "status": "built"}]], [], head="d" * 40)

    def test_timeout_does_not_claim_publication(self):
        with self.assertRaises(TimeoutError):
            self.wait([[{"commit": COMMIT, "status": "queued"}]], [], timeout=2)

    def test_live_request_never_forwards_github_token(self):
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(json.dumps(MANIFEST).encode())
        with mock.patch.dict(os.environ, {"GH_TOKEN": "test-github-only-token"}), \
             mock.patch.object(publication.urllib.request, "urlopen", return_value=response) as urlopen:
            self.assertEqual(publication.fetch_live_manifest(SOURCE), MANIFEST)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, f"{publication.MANIFEST_URL}?source={SOURCE}")
        self.assertIsNone(request.get_header("Authorization"))
        self.assertNotIn("test-github-only-token", str(request.header_items()))

    def test_oversized_manifest_is_rejected(self):
        response = mock.MagicMock()
        response.__enter__.return_value = io.BytesIO(b" " * (publication.MAX_MANIFEST_BYTES + 1))
        with mock.patch.object(publication.urllib.request, "urlopen", return_value=response):
            with self.assertRaisesRegex(ValueError, "サイズ"):
                publication.fetch_live_manifest(SOURCE)


if __name__ == "__main__":
    unittest.main()
