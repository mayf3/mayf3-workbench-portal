"""Optional offline adapter for the upstream Hybrid workbench provisioner.

The caller handles catalog ownership, locking, and publication of the staging
directory. Only the two pinned generator modules run, with a single input spec.
"""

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


def _stage_generator(checkout: Path, stage: Path) -> None:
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
        # Windows checkouts may have converted the line endings.
        code = module.read_bytes().replace(b"\r\n", b"\n")
        if hashlib.sha256(code).hexdigest() != expected:
            raise ValueError(
                f"Unexpected {filename}. Use {SOURCE_REPO} at {SOURCE_COMMIT}."
            )
        (stage / filename).write_bytes(code)


def _run(stage: Path) -> None:
    node = shutil.which("node")
    if not node:
        raise ValueError("Hybrid requires Node.js. Install Node.js 24.11+ LTS.")
    # Keep the subprocess independent of ambient Node options and user profiles.
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot") if k in os.environ}
    try:
        result = subprocess.run(
            [str(Path(node).absolute()), "cli.mjs", "spec.json", "--projects-dir", "."],
            cwd=stage,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Hybrid did not finish within 20 seconds.") from None
    if result.returncode:
        rejection = re.search(rb"REJECTED ([A-Z0-9_]+):", result.stderr)
        if rejection:
            code = rejection.group(1).decode("ascii")
            raise ValueError(
                f"Hybrid rejected the spec ({code}). Check examples/hybrid.json."
            )
        raise ValueError("Hybrid failed. Check the Node.js version and input spec.")


def generate(checkout: Path, spec: dict, output: Path) -> dict:
    """Write the original project manifest and input spec into an empty stage."""
    key = spec.get("businessKey") if isinstance(spec, dict) else None
    if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", key):
        raise ValueError(
            "Use a lowercase businessKey of 1–64 letters, digits or hyphens."
        )
    try:
        spec_bytes = (
            json.dumps(spec, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
        ).encode()
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Hybrid expects a JSON object as the spec.") from None

    try:
        if output.is_symlink() or not output.is_dir() or any(output.iterdir()):
            raise ValueError("Provide an empty staging directory for Hybrid.")
        with TemporaryDirectory(prefix="portal-hybrid-") as tmp:
            stage = Path(tmp)
            _stage_generator(checkout, stage)
            (stage / "spec.json").write_bytes(spec_bytes)
            _run(stage)
            raw = (stage / "projects" / key / _MANIFEST).read_bytes()
        manifest = json.loads(raw)
        if (
            manifest.get("schemaVersion") != "workbench-project-manifest-v1"
            or manifest.get("businessKey") != key
            or manifest.get("domainId") != spec["domainId"]
            or manifest.get("title") != spec["title"]
            or manifest.get("ownerBinding", {}).get("domainOwnerAgentId")
            != spec["domainOwnerAgentId"]
            or manifest.get("provenance") != spec["provenance"]
            or not re.fullmatch("[a-f0-9]{64}", manifest.get("manifestSha256", ""))
        ):
            raise ValueError("Hybrid manifest did not match the supplied spec.")

        (output / "ui").mkdir()
        with (output / "ui" / "workbench.spec.json").open("xb") as file:
            file.write(spec_bytes)
        with (output / _MANIFEST).open("xb") as file:
            file.write(raw)
        return manifest
    except (OSError, json.JSONDecodeError):
        raise ValueError(
            "Cannot materialize Hybrid files. Check checkout and staging directory."
        ) from None
