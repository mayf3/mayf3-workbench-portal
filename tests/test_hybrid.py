"""Set HYBRID_CHECKOUT to run the additional live-generator checks offline."""

import json
import os
import shutil
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workbench_portal import hybrid

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "hybrid.json"
CHECKOUT = os.environ.get("HYBRID_CHECKOUT")


class Staging(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(EXAMPLE.read_text(encoding="utf-8"))["spec"]
        temp = tempfile.TemporaryDirectory(prefix="portal test ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / "stage"
        self.output.mkdir()


class AdapterTests(Staging):
    def test_invalid_key_and_missing_generator_stop_before_node(self):
        with patch.object(hybrid, "_run") as run:
            for key in ("../draft", "/draft", "", "draft/test", 3, None):
                with (
                    self.subTest(key=key),
                    self.assertRaisesRegex(ValueError, "businessKey"),
                ):
                    hybrid.generate(
                        self.root, dict(self.spec, businessKey=key), self.output
                    )
            with self.assertRaisesRegex(ValueError, "cli.mjs"):
                hybrid.generate(self.root, self.spec, self.output)
            self.assertEqual(list(self.output.iterdir()), [])
            run.assert_not_called()

    def test_nonempty_output_is_preserved(self):
        saved = self.output / "workbench.manifest.json"
        saved.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "empty staging"):
            hybrid.generate(self.root, self.spec, self.output)
        self.assertEqual(saved.read_bytes(), b"keep")

    def test_changed_generator_is_not_run(self):
        tools = self.root / "tools" / "workbench-provisioner"
        tools.mkdir(parents=True)
        (tools / "cli.mjs").write_bytes(b"// old release")
        with patch.object(hybrid, "_run") as run:
            with self.assertRaisesRegex(ValueError, "Unexpected cli.mjs") as error:
                hybrid.generate(self.root, self.spec, self.output)
            self.assertNotIn(str(self.root), str(error.exception))
            run.assert_not_called()

    def test_unknown_layout_is_rejected_before_node(self):
        with patch.object(hybrid, "_run") as run:
            with self.assertRaisesRegex(ValueError, "layout"):
                hybrid.provision(self.root, self.spec, self.output, layout="unknown")
            run.assert_not_called()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_missing_runtime_has_installation_hint(self):
        with patch.object(hybrid.shutil, "which", return_value=None):
            with self.assertRaisesRegex(ValueError, "Install Node.js"):
                hybrid._run(self.root)


@unittest.skipUnless(CHECKOUT, "Set HYBRID_CHECKOUT to the Hybrid source directory")
class UpstreamTests(Staging):
    def test_real_cli_manifest_matches_pinned_example_and_repeats(self):
        expected = "1a81c3a5abddf10b7b3a5b0feae34cd3eff0255032e901fc329e060726fa32d4"
        output2 = self.root / "second"
        output2.mkdir()
        outputs = []
        for dest in (self.output, output2):
            manifest = hybrid.generate(Path(CHECKOUT), self.spec, dest)
            data = (dest / "workbench.manifest.json").read_bytes()
            self.assertEqual(json.loads(data), manifest)
            self.assertEqual(manifest["workbenchId"], "wb-example-illustration")
            self.assertEqual(manifest["manifestSha256"], expected)
            self.assertEqual(
                manifest["provenance"]["sourceCommit"], hybrid.SOURCE_COMMIT
            )
            self.assertEqual(manifest["provenance"]["sourceRepo"], hybrid.SOURCE_REPO)
            self.assertEqual(manifest["routePath"], "/w/illustrate")
            self.assertEqual(
                json.loads((dest / "ui" / "workbench.spec.json").read_bytes()),
                self.spec,
            )
            self.assertEqual(
                {item.name for item in dest.iterdir()},
                {"ui", "workbench.manifest.json"},
            )
            outputs.append(data)
        self.assertEqual(outputs[0], outputs[1])

    def test_real_cli_rejection_leaves_no_files(self):
        self.spec["artifactExchange"]["inlineBodyAllowed"] = True
        with self.assertRaisesRegex(ValueError, "INLINE_BODY_FORBIDDEN"):
            hybrid.generate(Path(CHECKOUT), self.spec, self.output)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_preview_and_project_layout_agree_with_custom_runtime(self):
        node = Path(shutil.which("node"))
        with patch.object(hybrid.shutil, "which", return_value=None):
            plan = hybrid.provision(Path(CHECKOUT), self.spec, node=node)
            self.assertEqual(list(self.output.iterdir()), [])
            actual = hybrid.provision(
                Path(CHECKOUT),
                self.spec,
                self.output,
                node=node,
                layout="projects",
                policy=lambda doc: doc["workbenchId"] == plan["workbenchId"],
            )
        self.assertEqual(plan, actual)
        manifest_file = self.output / plan["directory"] / "workbench.manifest.json"
        self.assertEqual(json.loads(manifest_file.read_bytes()), plan)
        self.assertEqual(
            json.loads((self.output / "workbench.spec.json").read_bytes()), self.spec
        )
        self.assertEqual(
            {p.name for p in self.output.iterdir()}, {"projects", "workbench.spec.json"}
        )

    def test_consumer_lock_must_match_in_addition_to_public_pin(self):
        lock = dict(hybrid._MODULES, **{"provisioner.mjs": "0" * 64})
        with patch.object(hybrid, "_run") as run:
            for dest in (None, self.output):
                with (
                    self.subTest(output=dest),
                    self.assertRaisesRegex(ValueError, "provisioner.mjs"),
                ):
                    hybrid.provision(
                        Path(CHECKOUT), self.spec, dest, module_hashes=lock
                    )
            run.assert_not_called()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_policy_applies_to_preview_and_generation(self):
        for dest in (None, self.output):
            with (
                self.subTest(output=dest),
                self.assertRaisesRegex(ValueError, "policy"),
            ):
                hybrid.provision(
                    Path(CHECKOUT), self.spec, dest, policy=lambda doc: False
                )
            self.assertEqual(list(self.output.iterdir()), [])

    def test_inconsistent_cli_digest_or_identifier_leaves_output_empty(self):
        invoke = hybrid._run
        for field, replacement in (
            ("manifestSha256", "0" * 64),
            ("workbenchId", "other"),
        ):

            def altered(*args, **kwargs):
                report = invoke(*args, **kwargs)
                report[field] = replacement
                return report

            with self.subTest(field=field), patch.object(hybrid, "_run", altered):
                with self.assertRaisesRegex(ValueError, "did not match"):
                    hybrid.generate(Path(CHECKOUT), self.spec, self.output)
            self.assertEqual(list(self.output.iterdir()), [])
