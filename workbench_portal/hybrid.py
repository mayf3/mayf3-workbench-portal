"""Optional offline adapter for the upstream Hybrid workbench provisioner.

The caller handles catalog ownership, locking, and publication of the staging
directory. Only the two pinned generator modules run, with a single input spec.
"""

from collections.abc import Callable, Mapping
from contextlib import nullcontext
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

SOURCE_REPO = "mayf3/mayf3-hybrid-workbench"
SOURCE_COMMIT = "f7eef57380ec4bf549fca6a07be3abc7ba15657c"
_MODULES = {
    "cli.mjs": "05e60c443046cdf73cf846d1b6c5f47d00afa8b296adb311a3954f6a69ec1963",
    "provisioner.mjs": "18cd6e9e20103f06a4d1e463a49b3e95a511dbb55d8378f551ec84e4b403b291",
}
_MANIFEST = "workbench.manifest.json"


# Invoke the upstream API for a preview. The declaration stays on stdin and
# no project, registry or deployment files are requested.
_PREVIEW = """
import { readFileSync } from "node:fs";
import { buildProjectManifest, createWorkbenchProvisioner } from "./provisioner.mjs";
try {
  const engine = createWorkbenchProvisioner();
  const plan = engine.provisionWorkbench(JSON.parse(readFileSync(0, "utf8")));
  process.stdout.write(JSON.stringify(buildProjectManifest(plan)));
} catch (error) {
  console.error("REJECTED " + (error.code || "INVALID_SPEC") + ":");
  process.exitCode = 1;
}
"""


def _stage_generator(
    checkout: Path, stage: Path, module_hashes: Mapping[str, str] | None
) -> None:
    source = checkout / "tools" / "workbench-provisioner"
    for filename, expected in _MODULES.items():
        module = source / filename
        if (
            not module.is_file()
            or module.is_symlink()
            or module.stat().st_size > 250_000
        ):
            raise ValueError(
                f"Expected {filename} in tools/workbench-provisioner. "
                f"Supply the root of {SOURCE_REPO} at {SOURCE_COMMIT}."
            )
        raw = module.read_bytes()
        # A consumer may require an exact checkout in addition to our pin.
        if module_hashes is not None and hashlib.sha256(
            raw
        ).hexdigest() != module_hashes.get(filename):
            raise ValueError(
                f"Unexpected {filename}. Check the consumer's module hashes."
            )
        # Windows checkouts may have converted the line endings.
        code = raw.replace(b"\r\n", b"\n")
        if hashlib.sha256(code).hexdigest() != expected:
            raise ValueError(
                f"Unexpected {filename}. Use {SOURCE_REPO} at {SOURCE_COMMIT}."
            )
        (stage / filename).write_bytes(code)


def _run(
    stage: Path,
    *,
    node: Path | None = None,
    preview: bytes | None = None,
    timeout: int = 20,
    search_path: str | None = None,
) -> dict:
    executable = shutil.which("node") if node is None else node
    if not executable:
        raise ValueError("Hybrid requires Node.js. Install Node.js 24.11+ LTS.")
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot") if k in os.environ}
    if search_path is not None:
        env["PATH"] = search_path

    if preview is not None:
        args = ["--input-type=module", "--eval", _PREVIEW]
        target = nullcontext(subprocess.PIPE)
    else:
        args = ["cli.mjs", "spec.json", "--projects-dir", "."]
        # The CLI exits immediately after writing potentially large JSON.
        # Use a regular file so a buffered pipe cannot truncate its report.
        target = (stage / "result.json").open("xb")
    try:
        with target as stdout:
            result = subprocess.run(
                [str(Path(executable).absolute()), *args],
                cwd=stage,
                env=env,
                input=preview,
                stdin=subprocess.DEVNULL if preview is None else None,
                stdout=stdout,
                stderr=subprocess.PIPE,
                timeout=timeout,
            )
    except subprocess.TimeoutExpired:
        raise ValueError(f"Hybrid did not finish within {timeout} seconds.") from None
    if result.returncode:
        rejection = re.search(rb"REJECTED ([A-Z0-9_]+):", result.stderr)
        if rejection:
            code = rejection.group(1).decode("ascii")
            raise ValueError(
                f"Hybrid rejected the spec ({code}). Check examples/hybrid.json."
            )
        raise ValueError("Hybrid failed. Check the Node.js version and input spec.")
    raw = result.stdout if preview is not None else (stage / "result.json").read_bytes()
    report = json.loads(raw)
    if not isinstance(report, dict):
        raise ValueError("Invalid Hybrid report.")
    return report


def _check_manifest(spec: dict, manifest: dict, report: dict) -> None:
    key = spec["businessKey"]
    if (
        not isinstance(manifest, dict)
        or manifest.get("schemaVersion") != "workbench-project-manifest-v1"
        or manifest.get("businessKey") != key
        or manifest.get("domainId") != spec["domainId"]
        or manifest.get("title") != spec["title"]
        or manifest.get("workbenchId") != "wb-" + spec["domainId"]
        or manifest["workbenchId"] != report.get("workbenchId")
        or manifest.get("ownerBinding")
        != {
            "domainId": spec["domainId"],
            "domainOwnerAgentId": spec["domainOwnerAgentId"],
        }
        or manifest.get("directory") != f"projects/{key}"
        or manifest.get("routePath") != f"/w/{key}"
        or manifest.get("provenance") != spec["provenance"]
        or not isinstance(manifest.get("manifestSha256"), str)
        or not re.fullmatch("[a-f0-9]{64}", manifest["manifestSha256"])
        or manifest["manifestSha256"] != report.get("manifestSha256")
    ):
        raise ValueError("Hybrid manifest did not match the supplied spec or report.")


def provision(
    checkout: Path,
    spec: dict,
    output: Path | None = None,
    *,
    node: Path | None = None,
    module_hashes: Mapping[str, str] | None = None,
    policy: Callable[[dict], bool] | None = None,
    layout: str = "portal",
    timeout: int = 20,
    search_path: str | None = None,
) -> dict:
    """Preview without output, or stage a project in an empty directory.

    The 'projects' layout preserves the generator's relative manifest path
    and stores the input spec next to the projects folder. A trusted caller
    can require additional module hashes and an output policy in both modes.
    """
    key = spec.get("businessKey") if isinstance(spec, dict) else None
    if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", key):
        raise ValueError(
            "Use a lowercase businessKey of 1–64 letters, digits or hyphens."
        )
    if layout not in ("portal", "projects"):
        raise ValueError("Unknown Hybrid layout.")
    try:
        spec_bytes = (
            json.dumps(spec, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        ).encode()
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Hybrid expects a JSON object as the spec.") from None

    project = Path("projects") / key / _MANIFEST
    try:
        if output is not None and (
            output.is_symlink() or not output.is_dir() or any(output.iterdir())
        ):
            raise ValueError("Provide an empty staging directory for Hybrid.")
        with TemporaryDirectory(prefix="portal-hybrid-") as tmp:
            stage = Path(tmp)
            _stage_generator(checkout, stage, module_hashes)
            if output is not None:
                (stage / "spec.json").write_bytes(spec_bytes)
            report = _run(
                stage,
                node=node,
                preview=spec_bytes if output is None else None,
                timeout=timeout,
                search_path=search_path,
            )
            if output is None:
                manifest = report
            else:
                raw = (stage / project).read_bytes()
                manifest = json.loads(raw)
        _check_manifest(spec, manifest, report)
        if policy is not None and not policy(manifest):
            raise ValueError("Hybrid manifest rejected by the supplied policy.")
        if output is not None:
            spec_dir = output if layout == "projects" else output / "ui"
            destination = output / (project if layout == "projects" else _MANIFEST)
            if layout == "projects":
                destination.parent.mkdir(parents=True)
            else:
                spec_dir.mkdir()
            with (spec_dir / "workbench.spec.json").open("xb") as file:
                file.write(spec_bytes)
            with destination.open("xb") as file:
                file.write(raw)
        return manifest
    except (OSError, json.JSONDecodeError):
        raise ValueError(
            "Cannot materialize Hybrid files. Check checkout and staging directory."
        ) from None


def generate(checkout: Path, spec: dict, output: Path) -> dict:
    """Write the original project manifest and input spec into an empty stage."""
    return provision(checkout, spec, output)
