"""Offline handoff checks use only the public example and disposable files."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless
from unittest.mock import patch

from workbench_portal.receipt import check_receipt


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SOURCE = {
    "id": "draft",
    "handoffs": [{"to": "publish-demo", "artifact": "approved-copy"}],
}
TARGET = {"id": "publish-demo"}
BOARDS = [SOURCE, TARGET]


@skipUnless(os.name == "posix", "Receipt checks require a POSIX directory descriptor")
class ReceiptTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.folder = self.root / "input"
        self.folder.mkdir()
        self.path = self.folder / "receipt.json"
        self.doc = json.loads((EXAMPLES / "receipt.json").read_text(encoding="utf-8"))
        self.artifact = self.folder / "sample.txt"
        self.artifact.write_bytes((EXAMPLES / "sample.txt").read_bytes())

    def verify(self, expected, boards=None):
        self.path.write_text(json.dumps(self.doc), encoding="utf-8")
        result = check_receipt(self.path, BOARDS if boards is None else boards)
        self.assertEqual(result["status"], expected)
        self.assertIs(result["businessAccepted"], False)
        return result["reason"]

    def test_demo_read_only(self):
        files = [EXAMPLES / name for name in ("receipt.json", "sample.txt")]
        before = [path.read_bytes() for path in files]
        demo = json.loads((EXAMPLES / "demo.json").read_text(encoding="utf-8"))
        result = check_receipt(files[0], demo["workbenches"])
        self.assertEqual(result["status"], "verified")
        self.assertEqual(before, [path.read_bytes() for path in files])
        self.verify("verified")

    def test_each_intermediate_stage_is_pending(self):
        for kind in ("read_back", "picked_up", "approved"):
            self.doc["events"].pop()
            self.assertEqual(self.verify("pending"), "awaiting_" + kind)

    def test_event_must_match_request_revision_file_and_actor(self):
        for i, event in enumerate(self.doc["events"]):
            for field, value in (
                ("revision", True),
                ("revision", 2),
                ("request", "another"),
                ("sha256", "0" * 64),
                ("by", "unrelated"),
                ("kind", "cancelled"),
                ("id", ""),
            ):
                with self.subTest(index=i, field=field, value=value):
                    with patch.dict(event, {field: value}):
                        self.verify("mismatch")

    def test_no_missing_reordered_or_extra_events(self):
        a, b, c = self.doc["events"]
        for events in (
            [a, c],
            [a, c, b],
            [a, b, c, c],
            [a, b, dict(c, after=a["id"])],
            [a, b, dict(c, id=b["id"])],
        ):
            with self.subTest(events=events):
                self.doc["events"] = events
                self.verify("mismatch")

    def test_route_must_be_registered_and_unambiguous(self):
        for boards in (
            [],
            [SOURCE],
            [TARGET],
            [SOURCE, TARGET, TARGET],
            [dict(SOURCE, handoffs=[]), TARGET],
            [
                dict(SOURCE, handoffs=[{"to": TARGET["id"], "artifact": "other"}]),
                TARGET,
            ],
        ):
            self.assertEqual(self.verify("mismatch", boards), "unregistered_handoff")

    def test_missing_and_altered_artifact(self):
        self.artifact.write_bytes(b"Changed")
        self.assertEqual(self.verify("mismatch"), "artifact_changed")
        self.artifact.unlink()
        self.assertEqual(self.verify("pending"), "file_missing")

    def test_oversized_or_empty_files(self):
        for length in (0, 4 * 1024 * 1024 + 1):
            with self.artifact.open("wb") as f:
                f.truncate(length)
            self.verify("mismatch")
        self.path.write_bytes(b" " * 65537)
        self.assertEqual(check_receipt(self.path, BOARDS)["status"], "mismatch")

    def test_artifact_confined_to_receipt_directory(self):
        outside = self.root / "outside.txt"
        outside.write_bytes(self.artifact.read_bytes())
        for name in (
            "../outside.txt",
            str(outside),
            "input/sample.txt",
            ".hidden",
            r"..\file",
        ):
            self.doc["file"] = name
            self.assertEqual(self.verify("mismatch"), "invalid_filename")

    def test_symlinks_rejected_in_each_location(self):
        self.verify("verified")
        alias = self.root / "alias"
        alias.symlink_to(self.folder, target_is_directory=True)
        self.assertEqual(
            check_receipt(alias / self.path.name, BOARDS)["status"], "mismatch"
        )
        link = self.folder / "linked.json"
        link.symlink_to(self.path)
        self.assertEqual(check_receipt(link, BOARDS)["status"], "mismatch")
        self.artifact.unlink()
        self.artifact.symlink_to(EXAMPLES / "sample.txt")
        self.verify("mismatch")

    def test_no_partial_or_duplicate_json_fields(self):
        self.doc["businessAccepted"] = True
        self.verify("mismatch")
        del self.doc["businessAccepted"]
        original = json.dumps(self.doc)
        for raw in ('{"event":', '{"revision":1,' + original[1:], "[]"):
            self.path.write_text(raw, encoding="utf-8")
            self.assertEqual(check_receipt(self.path, BOARDS)["status"], "mismatch")

    def test_missing_platform_support(self):
        with patch.object(os, "supports_dir_fd", set()):
            self.assertEqual(self.verify("pending"), "unsupported_platform")
