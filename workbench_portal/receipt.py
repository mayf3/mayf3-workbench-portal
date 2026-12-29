"""Compare an offline handoff record with its registered route and local artifact."""

import hashlib
import json
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path


_HEADER = {
    "schemaVersion",
    "from",
    "to",
    "artifact",
    "file",
    "request",
    "revision",
    "sha256",
    "events",
}
_EVENT = {"id", "kind", "by", "request", "revision", "sha256"}
_RECEIPT_LIMIT = 64 * 1024
_ARTIFACT_LIMIT = 4 * 1024 * 1024


def _result(status, reason):
    return {"status": status, "reason": reason, "businessAccepted": False}


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Repeated JSON field")
    return obj


@contextmanager
def _directory(parent):
    """Pin the directory so both files are read from the same location."""
    if ".." in parent.parts:
        raise ValueError("Parent traversal is not supported")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(parent.anchor or ".", flags)
    try:
        for part in parent.parts[1:] if parent.anchor else parent.parts:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _read(directory, name, limit):
    meta = os.stat(name, dir_fd=directory, follow_symlinks=False)
    if not stat.S_ISREG(meta.st_mode) or not 0 < meta.st_size <= limit:
        raise ValueError("Expected a bounded regular file")
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        current = os.fstat(fd)
        if not stat.S_ISREG(current.st_mode) or not os.path.samestat(meta, current):
            raise ValueError("File changed while opening")
        data = stream.read(limit + 1)
        after = os.fstat(fd)
        if (
            len(data) != meta.st_size
            or after.st_size != len(data)
            or meta.st_mtime_ns != after.st_mtime_ns
        ):
            raise ValueError("File changed while reading")
        return data


def _route_registered(doc, boards):
    source = [board for board in boards if board["id"] == doc["from"]]
    targets = [board for board in boards if board["id"] == doc["to"]]
    if len(source) != 1 or len(targets) != 1 or doc["from"] == doc["to"]:
        return False
    return any(
        edge["to"] == doc["to"] and edge["artifact"] == doc["artifact"]
        for edge in source[0].get("handoffs", [])
    )


def _check(directory, doc, boards):
    if (
        not isinstance(doc, dict)
        or set(doc) != _HEADER
        or doc["schemaVersion"] != "handoff-receipt-v1"
    ):
        return _result("mismatch", "invalid_receipt")
    if (
        not all(
            isinstance(doc[key], str) and doc[key].strip()
            for key in ("from", "to", "request", "artifact")
        )
        or type(doc["revision"]) is not int
        or doc["revision"] < 1
        or not re.fullmatch("[a-f0-9]{64}", doc["sha256"])
        or not isinstance(doc["events"], list)
    ):
        return _result("mismatch", "invalid_receipt")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", doc["file"]):
        return _result("mismatch", "invalid_filename")
    if not _route_registered(doc, boards):
        return _result("mismatch", "unregistered_handoff")

    steps = (
        ("approved", "owner"),
        ("picked_up", doc["to"]),
        ("read_back", doc["from"]),
    )
    if len(doc["events"]) > len(steps):
        return _result("mismatch", "unexpected_events")
    ids = set()
    previous = None
    for i, (kind, actor) in enumerate(steps):
        if i == len(doc["events"]):
            return _result("pending", "awaiting_" + kind)
        event = doc["events"][i]
        fields = _EVENT | {"after"} if i else _EVENT
        if (
            not isinstance(event, dict)
            or set(event) != fields
            or not isinstance(event["id"], str)
            or not event["id"].strip()
            or event["id"] in ids
            or event.get("after") != previous
            or event["kind"] != kind
            or event["by"] != actor
            or type(event["revision"]) is not int
            or any(
                event[field] != doc[field]
                for field in ("request", "revision", "sha256")
            )
        ):
            return _result("mismatch", "invalid_" + kind)
        previous = event["id"]
        ids.add(previous)

    data = _read(directory, doc["file"], _ARTIFACT_LIMIT)
    if hashlib.sha256(data).hexdigest() != doc["sha256"]:
        return _result("mismatch", "artifact_changed")
    return _result("verified", "route_events_and_file_match")


def check_receipt(path: Path, boards: list[dict]) -> dict:
    """Evidence consistency only. No network, signature checks or business acceptance."""
    if (
        not hasattr(os, "O_NOFOLLOW")
        or not hasattr(os, "O_DIRECTORY")
        or os.open not in os.supports_dir_fd
    ):
        return _result("pending", "unsupported_platform")
    try:
        with _directory(path.parent) as directory:
            raw = _read(directory, path.name, _RECEIPT_LIMIT)
            doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
            return _check(directory, doc, boards)
    except FileNotFoundError:
        return _result("pending", "file_missing")
    except PermissionError:
        return _result("pending", "permission_required")
    except (ValueError, TypeError, KeyError, RecursionError, OSError):
        return _result("mismatch", "invalid_receipt_or_file")
