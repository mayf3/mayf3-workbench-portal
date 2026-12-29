"""Exercise public CLI commands against isolated workspaces. No network beyond loopback."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest import TestCase, skipUnless
from unittest.mock import patch

if os.name == "posix":
    from workbench_portal import workspace as ws


ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / "examples" / "new.json"
WHY = "Page proofs require their own version and dimensions check."


@skipUnless(os.name == "posix", "Portal workspaces use POSIX file locks")
class PortalTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(prefix="portal test ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        self.root = self.folder / "My workspace"
        self.catalog = self.root / "catalog.json"
        self.proof = self.root / "boards" / "proof"
        self.command = [sys.executable, "-B", str(ROOT / "portal.py")]
        self.env = dict(os.environ, PYTHONUTF8="1")
        self.env.pop("WORKBENCH_PORTAL_INDEX", None)

    def invoke(self, *args, explicit=True):
        selector = ["--workspace", self.root] if explicit else []
        return subprocess.run(
            [*self.command, *selector, *args],
            cwd=self.folder,
            env=self.env,
            capture_output=True,
            encoding="utf-8",
            timeout=15,
        )

    def cli(self, *args, status=0, explicit=True):
        result = self.invoke(*args, explicit=explicit)
        self.assertEqual(result.returncode, status, result.stderr or result.stdout)
        return json.loads(result.stderr if status == 2 else result.stdout)

    def test_shared_matching_preserves_namespaces_and_explains_reuse(self):
        from workbench_portal import catalog as core

        def fold(value):
            return core.norm(value, ignore=("工作室",))

        board = dict(
            id="ink",
            primaryKey="art.print",
            alsoOwns=["art.review"],
            name="版画工作室",
            deliverable="签样",
            aliases=["print"],
            role="制作",
        )
        incoming = dict(
            id="print", name="版画工作台", primaryKey="art.review", deliverable="签样"
        )
        reasons = core.match_reasons(
            [board],
            incoming,
            normalize=fold,
            separate_names=True,
            extra_labels=lambda row: {"index": ["print"]},
        )
        self.assertEqual(
            reasons["ink"], ["responsibility", "id", "title", "index", "deliverable"]
        )
        hits = core.ranked(
            [board], ["版画工作台", "ink"], normalize=fold, substring=False
        )
        self.assertEqual(hits, [(1, board)])
        other = dict(id="sheet", name="ink", primaryKey="paper.cut", deliverable="纸张")
        self.assertEqual(core.match_reasons([board], other, separate_names=True), {})
        self.assertIn("ink", core.match_reasons([board], other))

    def test_shared_claims_keep_order_gaps_and_duplicate_declarations(self):
        from workbench_portal import catalog as core

        rows = [
            dict(id="z", primaryKey="book.edit", alsoOwns=["book.cover"]),
            dict(id="a", primaryKey="book.edit", alsoOwns=["book.edit"]),
        ]
        owners = core.owner_index(rows)
        result = core.ownership_matrix(
            ["book.edit", "issue.send"],
            owners,
            include_unlisted=False,
            ordered=True,
            empty="vacant",
        )
        self.assertEqual(
            result,
            [
                dict(key="book.edit", ids=["z", "a", "a"], state="overlap"),
                dict(key="issue.send", ids=[], state="vacant"),
            ],
        )
        self.assertEqual(core.ownership_matrix([], owners)[0]["ids"], ["a", "a", "z"])
        self.assertEqual(owners["book.cover"], ["z"])

    def test_shared_registration_rejects_conflicts_without_partial_edits(self):
        from workbench_portal import catalog as core

        boards, required = [], ["page.review"]
        first = dict(id="proof", primaryKey="page.review", handoffs=[])
        core.register_board(boards, required, first)
        for row in (
            first,
            dict(first, id="again"),
            dict(
                id="more",
                primaryKey="page.new",
                handoffs=[dict(to="lost", artifact="pdf")],
            ),
        ):
            with self.assertRaises(ValueError):
                core.register_board(boards, required, row)
            self.assertEqual((boards, required), ([first], ["page.review"]))
        rows = [dict(first, groups=["*"]), dict(id="writer", groups=["writer"])]
        self.assertEqual(
            core.filter_boards(rows, {"role": ["proof"]}, groups=[("role", "groups")]),
            rows[:1],
        )

    def test_empty_init_is_non_destructive(self):
        self.assertEqual(self.cli("init")["total"], 0)
        self.assertEqual(self.cli("audit")["matrix"], [])
        original = self.catalog.read_bytes()
        self.cli("init", "--demo", status=2)
        self.assertEqual(self.catalog.read_bytes(), original)
        self.assertTrue((self.root / "WORKBENCHES.md").is_file())
        self.assertEqual(list((self.root / "boards").iterdir()), [])

    def test_demo_lookup_by_index_and_explicit_override(self):
        self.assertEqual(self.cli("init", "--demo")["total"], 4)
        self.env["WORKBENCH_PORTAL_INDEX"] = str(self.root / "WORKBENCHES.md")
        found = self.cli("find", "文章", explicit=False)
        self.assertEqual(found["matches"][0]["id"], "draft")
        self.assertEqual(self.cli("audit", explicit=False)["balance"]["unique"], 5)
        self.env["WORKBENCH_PORTAL_INDEX"] = str(self.folder / "WORKBENCHES.md")
        self.cli("audit", explicit=False, status=2)
        self.assertEqual(self.cli("show", "draft")["primaryKey"], "story.write")

    def test_natural_language_and_prepress_synonyms(self):
        ws.init(self.root, demo=True)
        hits = self.cli("find", "请给林间通信做第二套文稿编辑工作台")["matches"]
        self.assertEqual(hits[0]["id"], "draft")
        req = ws.request(NEW)
        ws.register(self.root, req, "create", ws.plan(self.root, req)["review"], WHY)
        for phrase in ("校对", "印前", "校样"):
            self.assertEqual(self.cli("find", phrase)["matches"][0]["id"], "proof")

    def test_adopt_known_candidates_one_at_a_time(self):
        ws.init(self.root, demo=True)
        req = ws.request(NEW)
        for ident, name in [("proof", req["board"]["name"]), ("photo", "Pictures")]:
            directory = self.root / "boards" / ident
            directory.mkdir()
            (directory / "workbench.manifest.json").write_text(
                json.dumps(dict(schemaVersion="portal-local-v1", id=ident, name=name))
            )
        plan = ws.plan(self.root, req)
        self.assertEqual(plan["action"], "adopt")
        ws.register(self.root, req, "adopt", plan["review"], WHY)
        self.assertEqual(self.cli("audit", status=1)["candidates"][0]["id"], "photo")
        other = ws.request(ROOT / "examples" / "hybrid.json")
        self.assertEqual(ws.plan(self.root, other)["status"], "blocked")

    def test_reuse_by_alias_secondary_key_and_deliverable(self):
        ws.init(self.root, demo=True)
        reuse = self.cli("plan", ROOT / "examples" / "reuse.json")
        self.assertEqual(reuse["matches"], ["draft"])
        for change in (
            {"aliases": ["ＥＤＩＴＯＲ 工作台 v2"]},
            {"primaryKey": "story.edit"},
            {"deliverable": "审定稿"},
        ):
            with self.subTest(change=change):
                req = ws.request(NEW)
                req["board"].update(change)
                plan = ws.plan(self.root, req)
                self.assertEqual(plan["status"], "reuse")
                self.assertEqual(plan["matches"], ["draft"])
                self.assertIsNone(plan["review"])
        req["board"]["aliases"] = ["inbox"]
        ambiguous = ws.plan(self.root, req)
        self.assertEqual(ambiguous["status"], "blocked")
        self.assertEqual(ambiguous["matches"], ["draft", "signal"])

    def test_missing_receiver_blocks_create_before_any_write(self):
        ws.init(self.root)
        plan = self.cli("plan", NEW, status=1)
        self.assertEqual(plan["status"], "blocked")
        self.assertIn({"code": "missing_receiver", "detail": "draft"}, plan["blocking"])
        self.cli("create", NEW, "--review", "unused", "--why", WHY, status=2)
        self.assertFalse(self.proof.exists())

    def test_audit_reports_missing_handoff_overlap_and_gap(self):
        ws.init(self.root, demo=True)
        doc = ws.load(self.root)
        doc["required"].append("print.proof")
        signal = next(b for b in doc["workbenches"] if b["id"] == "signal")
        signal["alsoOwns"].append("story.edit")
        signal["handoffs"].append({"to": "absent", "artifact": "topic-card"})
        self.catalog.write_text(json.dumps(doc), encoding="utf-8")
        audit = self.cli("audit", status=1)
        self.assertEqual(audit["balance"], {"unique": 4, "gap": 1, "overlap": 1})
        problems = {i["code"]: (i["detail"], i["ids"]) for i in audit["issues"]}
        self.assertEqual(problems["gap"], ("print.proof", []))
        self.assertEqual(problems["overlap"], ("story.edit", ["draft", "signal"]))
        self.assertEqual(problems["missing_receiver"], ("absent", ["signal"]))
        self.assertEqual(self.cli("plan", NEW, status=1)["status"], "blocked")

    def test_review_must_match_both_request_and_catalog(self):
        ws.init(self.root, demo=True)
        review = self.cli("plan", NEW)["review"]
        req = ws.request(NEW)
        req["board"]["boundary"] = "Revised scope"
        revised = self.folder / "revised.json"
        revised.write_text(json.dumps(req), encoding="utf-8")
        self.cli("create", revised, "--review", review, "--why", WHY, status=2)
        doc = ws.load(self.root)
        doc["required"].append("print.proof")
        self.catalog.write_text(json.dumps(doc), encoding="utf-8")
        self.cli("create", NEW, "--review", review, "--why", WHY, status=2)
        self.assertFalse(self.proof.exists())
        current = self.cli("plan", NEW)
        self.assertNotEqual(current["review"], review)
        self.cli("create", NEW, "--review", current["review"], "--why", WHY)
        self.assertEqual(self.cli("audit")["balance"]["gap"], 0)

    def test_two_creators_register_only_once(self):
        ws.init(self.root, demo=True)
        review = self.cli("plan", NEW)["review"]
        ready = Barrier(2, timeout=10)

        def create():
            ready.wait()
            return self.invoke("create", NEW, "--review", review, "--why", WHY)

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(create) for _ in range(2)]
            results = sorted((f.result() for f in tasks), key=lambda p: p.returncode)
        self.assertEqual([p.returncode for p in results], [0, 2])
        saved = json.loads(results[0].stdout)
        self.assertTrue(saved["readback"])
        self.assertFalse(saved["businessAccepted"])
        self.assertEqual(self.cli("show", "proof"), saved["board"])
        self.assertEqual(self.cli("audit")["total"], 5)
        self.assertEqual(self.cli("plan", NEW)["status"], "reuse")
        self.assertFalse(list(self.root.glob(".stage-*")))

    def test_adopt_after_catalog_save_failure_preserves_project(self):
        ws.init(self.root, demo=True)
        req = ws.request(NEW)
        review = ws.plan(self.root, req)["review"]
        with patch.object(ws, "_save", side_effect=OSError("interrupted")):
            with self.assertRaises(OSError):
                ws.register(self.root, req, "create", review, WHY)
        self.assertEqual(self.cli("audit", status=1)["candidates"][0]["id"], "proof")
        original = self.proof / "README.md"
        original.write_text("Existing notes", encoding="utf-8")
        plan = self.cli("plan", NEW)
        self.assertEqual(plan["action"], "adopt")
        self.cli("create", NEW, "--review", plan["review"], "--why", WHY, status=2)
        self.cli("adopt", NEW, "--review", plan["review"], "--why", WHY)
        self.assertEqual(original.read_text(encoding="utf-8"), "Existing notes")
        self.assertEqual(self.cli("audit")["candidates"], [])
        self.assertEqual(self.cli("show", "proof")["kind"], "local")

    def test_unidentified_folder_is_a_candidate_not_a_new_project(self):
        ws.init(self.root, demo=True)
        self.proof.mkdir()
        notes = self.proof / "notes.txt"
        notes.write_bytes(b"existing")
        plan = self.cli("plan", NEW, status=1)
        self.assertEqual(plan["candidates"][0]["id"], "proof")
        self.assertIn("inspect_existing", [b["code"] for b in plan["blocking"]])
        self.cli("adopt", NEW, "--review", "unused", "--why", WHY, status=2)
        self.assertEqual(notes.read_bytes(), b"existing")
        self.assertEqual(list(self.proof.iterdir()), [notes])

    def test_live_loopback_api_is_read_only(self):
        ws.init(self.root, demo=True)
        with subprocess.Popen(
            [*self.command, "--workspace", self.root, "serve", "--port", "0"],
            cwd=self.folder,
            env=self.env,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        ) as server:
            try:
                self.assertTrue(select.select([server.stdout], [], [], 10)[0])
                match = re.search(
                    r"http://127\.0\.0\.1:(\d+)/", server.stdout.readline()
                )
                self.assertIsNotNone(match)
                port = int(match[1])
                self.assertGreater(port, 0)

                def fetch(path, method="GET", expected=200):
                    conn = HTTPConnection("127.0.0.1", port, timeout=5)
                    try:
                        conn.request(method, path)
                        response = conn.getresponse()
                        data = response.read()
                        self.assertEqual(response.status, expected)
                        if expected == 200:
                            self.assertEqual(
                                response.getheader("Cache-Control"), "no-store"
                            )
                            return json.loads(data)
                    finally:
                        conn.close()

                registry = fetch("/api/registry")
                self.assertNotIn("coverage", registry)
                self.assertEqual(len(registry["workbenches"]), 4)
                self.assertEqual(
                    [
                        b["id"]
                        for b in fetch("/api/registry?id=draft&kind=demo")[
                            "workbenches"
                        ]
                    ],
                    ["draft"],
                )
                self.assertEqual(
                    fetch("/api/registry?id=draft&kind=local")["workbenches"], []
                )
                fetch("/catalog.json", expected=404)
                fetch("/api/registry", method="POST", expected=501)
                self.assertEqual(
                    fetch("/api/portal")["workbenches"], registry["workbenches"]
                )
                plan = self.cli("plan", NEW)
                self.cli("create", NEW, "--review", plan["review"], "--why", WHY)
                current = fetch("/api/portal")
                self.assertEqual(current["coverage"]["balance"]["unique"], 6)
                self.assertEqual(
                    fetch("/api/registry")["workbenches"], current["workbenches"]
                )
                self.assertIn("proof", [b["id"] for b in current["workbenches"]])
                self.catalog.write_bytes(b"{")
                fetch("/api/portal", expected=503)
            finally:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
