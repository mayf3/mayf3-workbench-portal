"""A local-first directory for workbenches, handoffs and delivery evidence."""

import argparse
import json
import os
from pathlib import Path
import sys
import time

from workbench_portal import __version__


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--workspace",
        help="Workspace directory (default ./workspace or WORKBENCH_PORTAL_INDEX)",
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Initialize a new workspace").add_argument(
        "--demo", action="store_true"
    )
    sub.add_parser(
        "find", help="Search names, aliases, responsibilities and outputs"
    ).add_argument("query")
    sub.add_parser("show", help="Read back a single registration").add_argument("id")
    sub.add_parser(
        "plan", help="Compare a request against the current inventory"
    ).add_argument("request", type=Path)
    for action in ("create", "adopt"):
        a = sub.add_parser(
            action,
            help="Register a reviewed "
            + ("new" if action == "create" else "existing")
            + " workbench",
        )
        a.add_argument("request", type=Path)
        a.add_argument("--review", required=True, help="Digest returned by plan")
        a.add_argument(
            "--why", required=True, help="Why the output needs its own workbench"
        )
        if action == "create":
            a.add_argument("--hybrid", type=Path, help="Trusted Hybrid source checkout")
    sub.add_parser(
        "verify", help="Check evidence for a registered handoff"
    ).add_argument("receipt", type=Path)
    sub.add_parser("audit", help="Check coverage and local manifests").add_argument(
        "--every",
        type=int,
        metavar="SECONDS",
        help="Repeat while running (at least 10 s)",
    )
    sub.add_parser("serve", help="Start the read-only viewer").add_argument(
        "--port", type=int, default=8765
    )
    return p


def emit(value):
    print(json.dumps(value, ensure_ascii=False, indent=2), flush=True)


def run(a):
    from workbench_portal import workspace as ws
    from workbench_portal.catalog import rank, require
    from workbench_portal.receipt import check_receipt

    root = ws.root_for(a.workspace)
    cmd = a.command
    if cmd == "init":
        emit(ws.init(root, a.demo))
    elif cmd == "show":
        emit(ws.show(root, a.id))
    elif cmd == "find":
        doc = ws.snapshot(root)
        emit(
            dict(
                matches=rank(doc["workbenches"], a.query),
                candidates=doc["coverage"]["candidates"],
                issues=doc["coverage"]["issues"],
            )
        )
    elif cmd == "serve":
        from workbench_portal.server import serve

        require(0 <= a.port < 65536, "Use a port in 0..65535")
        serve(root, a.port)
    elif cmd == "verify":
        state = ws.snapshot(root)
        require(
            not any(
                i["code"] in ("duplicate_id", "missing_manifest", "manifest_mismatch")
                for i in state["coverage"]["issues"]
            ),
            "Resolve identity or manifest issues before verifying",
        )
        result = check_receipt(a.receipt, state["workbenches"])
        emit(result)
        return 0 if result["status"] == "verified" else 1
    elif cmd == "plan":
        result = ws.plan(root, ws.request(a.request))
        emit(result)
        return 1 if result["status"] == "blocked" else 0
    elif cmd in ("create", "adopt"):
        emit(
            ws.register(
                root,
                ws.request(a.request),
                cmd,
                a.review,
                a.why,
                getattr(a, "hybrid", None),
            )
        )
    elif cmd == "audit":
        require(
            a.every is None or 10 <= a.every <= 86400,
            "Choose an interval of 10..86400 seconds",
        )
        while True:
            data = ws.snapshot(root)
            cov = data["coverage"]
            clean = not cov["issues"] and not cov["candidates"]
            emit(
                dict(
                    status="ok" if clean else "review",
                    checkedAt=data["checkedAt"],
                    total=len(data["workbenches"]),
                    **cov,
                )
            )
            if not a.every:
                return 0 if clean else 1
            time.sleep(a.every)
    return 0


def main():
    args = parser().parse_args()
    if os.name != "posix":
        sys.exit("Use Python 3.10+ on macOS or Linux.")
    try:
        return run(args)
    except (ValueError, OSError, RecursionError) as exc:
        message = exc.strerror if isinstance(exc, OSError) else str(exc)
        print(
            json.dumps(dict(status="error", message=message), ensure_ascii=False),
            file=sys.stderr,
        )
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
