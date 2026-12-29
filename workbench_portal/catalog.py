"""Portable directory rules. Registration, reachability and acceptance are separate facts."""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
KEY = re.compile(r"[a-z][a-z0-9_-]*(?:\.[a-z][a-z0-9_-]*)+")
FIELDS = {
    "id",
    "name",
    "primaryKey",
    "alsoOwns",
    "aliases",
    "role",
    "deliverable",
    "boundary",
    "acceptance",
    "entry",
    "handoffs",
}
LIMIT = 4 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _object(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "Duplicate JSON field")
    return result


def loads(raw):
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_object,
            parse_constant=lambda _: require(False, "Invalid number"),
        )
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("Expected UTF-8 JSON") from exc


def read(path: Path):
    with os.fdopen(
        os.open(path, os.O_NOFOLLOW | os.O_RDONLY | os.O_NONBLOCK), "rb"
    ) as fp:
        require(stat.S_ISREG(os.fstat(fp.fileno()).st_mode), "Expected a regular file")
        raw = fp.read(LIMIT + 1)
        require(len(raw) <= LIMIT, "File too large")
        return raw


def dump(doc):
    return (
        json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2) + "\n"
    ).encode()


def digest(doc):
    return hashlib.sha256(
        json.dumps(doc, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def text(x):
    return (
        isinstance(x, str) and 1 <= len(x) <= 512 and x == x.strip() and x.isprintable()
    )


def names(values):
    return (
        isinstance(values, list)
        and all(text(s) for s in values)
        and len(set(values)) == len(values)
    )


def responsibilities(b):
    return [b["primaryKey"], *b.get("alsoOwns", [])]


def identity(b, normalize=None):
    fold = normalize or norm
    return {
        key for t in [b["id"], b["name"], *b.get("aliases", [])] if (key := fold(t))
    }


def validate_board(b, registered=False):
    require(
        isinstance(b, dict) and set(b) == (FIELDS | {"kind"} if registered else FIELDS),
        "Invalid board fields. See examples/new.json",
    )
    require(
        all(
            text(b[k])
            for k in [
                "id",
                "name",
                "role",
                "deliverable",
                "boundary",
                "acceptance",
                "primaryKey",
            ]
        ),
        "Missing or invalid board text",
    )
    require(ID.fullmatch(b["id"]), "Expected a lowercase board ID")
    require(
        names(b["aliases"]) and names(b["alsoOwns"]),
        "Invalid aliases or additional keys",
    )
    keys = responsibilities(b)
    require(
        len(keys) == len(set(keys)) and all(KEY.fullmatch(k) for k in keys),
        "Expected unique object.action keys",
    )
    if registered:
        require(b["kind"] in ("demo", "hybrid", "local"), "Unknown board kind")
    if b["entry"] is not None:
        url = b["entry"]
        require(
            text(url) and "\\" not in url and not any(c.isspace() for c in url),
            "Invalid entry",
        )
        parsed = urlsplit(url)
        require(
            parsed.scheme in ("http", "https")
            and parsed.hostname
            and not parsed.username
            and not parsed.password
            and "@" not in parsed.netloc
            and parsed.port != 0,
            "Use an HTTP(S) entry without credentials",
        )
    require(isinstance(b["handoffs"], list), "Expected handoffs")
    seen = set()
    for h in b["handoffs"]:
        require(
            isinstance(h, dict)
            and set(h) == {"to", "artifact"}
            and text(h["to"])
            and ID.fullmatch(h["to"])
            and text(h["artifact"]),
            "Invalid handoff",
        )
        pair = h["to"], h["artifact"]
        require(
            pair not in seen and h["to"] != b["id"],
            "Duplicate or self-directed handoff",
        )
        seen.add(pair)


def validate(doc):
    require(
        isinstance(doc, dict)
        and set(doc) == {"schemaVersion", "name", "required", "workbenches"}
        and type(doc["schemaVersion"]) is int
        and doc["schemaVersion"] == 1
        and text(doc["name"])
        and isinstance(doc["workbenches"], list),
        "Expected catalog schema 1",
    )
    require(
        names(doc["required"]) and all(KEY.fullmatch(k) for k in doc["required"]),
        "Invalid required keys",
    )
    for b in doc["workbenches"]:
        validate_board(b, True)
    return doc


def norm(s, *, ignore=()):
    """Normalize a search label. A caller may specify extra generic words."""
    s = unicodedata.normalize("NFKC", s or "").casefold()
    words = ("工作台", "控制台", "workbench", "dashboard", *ignore)
    pattern = "|".join(map(re.escape, words)) + r"|(?:v|版本)\s*\d+$"
    s = re.sub(pattern, "", s)
    return "".join(c for c in s if c.isalnum())


def bigrams(s):
    return {s[i : i + 2] for i in range(len(s) - 1)} or {s}


def ranked(boards, queries, *, normalize=norm, extras=None, substring=True):
    """Rank projected records. Return all scores so the caller owns cutoffs."""
    queries = [(s, bigrams(s)) for q in queries if (s := normalize(q))]

    def similarity(q, a, v, b):
        if substring:
            if not v:
                return 0
            if q == v:
                return 1
            if q in v:
                return 0.9
            if v in q and len(v) >= (4 if v.isascii() else 2):
                return 0.85
        return 2 * len(a & b) / (len(a) + len(b))

    def score(board):
        fields = [board[k] for k in ("id", "name", "role", "deliverable")]
        fields.extend(board.get("aliases", []))
        fields.extend(responsibilities(board))
        if extras is not None:
            fields.extend(extras(board))
        values = [normalize(s) for s in fields]
        return max(
            (similarity(q, a, v, bigrams(v)) for v in values for q, a in queries),
            default=0,
        )

    return sorted(
        ((score(b), b) for b in boards), key=lambda item: (-item[0], item[1]["id"])
    )


def rank(boards, query):
    require(norm(query), "Enter an object or action to find")
    hits = ranked(
        boards, [query], extras=lambda b: [h["artifact"] for h in b["handoffs"]]
    )
    return [board for score, board in hits if score >= 0.24]


def same_label(value, labels, normalize=norm):
    key = normalize(value)
    return bool(key) and any(key == normalize(label) for label in labels)


def match_reasons(
    boards, request, *, normalize=norm, separate_names=False, extra_labels=None
):
    """Explain exact matches. Optional namespaced IDs stay distinct from titles."""
    reasons = defaultdict(list)
    keys = set(responsibilities(request))
    ident = request["id"]
    for b in boards:
        bid = b["id"]
        aliases = b.get("aliases", [])
        if keys.intersection(responsibilities(b)):
            reasons[bid].append("responsibility")
        if separate_names:
            ids = [bid, *aliases]
            if ident in ids or same_label(ident, ids, normalize):
                reasons[bid].append("id")
            if same_label(request["name"], [b["name"], *aliases], normalize):
                reasons[bid].append("title")
        elif ident == bid or identity(request, normalize) & identity(b, normalize):
            reasons[bid].append("identity")
        if extra_labels is not None:
            for label, values in extra_labels(b).items():
                if any(
                    same_label(v, values, normalize) for v in (request["name"], ident)
                ):
                    reasons[bid].append(label)
        if same_label(request["deliverable"], [b["deliverable"]], normalize):
            reasons[bid].append("deliverable")
    return reasons


def owner_index(boards):
    """Preserve declaration order and repeated claims for conflict reporting."""
    owners = defaultdict(list)
    for board in boards:
        for key in responsibilities(board):
            owners[key].append(board["id"])
    return owners


def ownership_matrix(
    required, owners, *, include_unlisted=True, ordered=False, empty="gap"
):
    """Count owners in a declared scope, optionally including out-of-scope claims."""
    keys = list(required)
    if include_unlisted:
        keys = dict.fromkeys([*keys, *owners])
    result = []
    for key in keys:
        ids = list(owners.get(key, []))
        if not ordered:
            ids.sort()
        state = empty if not ids else ("unique" if len(ids) == 1 else "overlap")
        result.append(dict(key=key, ids=ids, state=state))
    return result


def broken_handoffs(board, ids):
    return [
        link
        for link in board["handoffs"]
        if link["to"] not in ids or not link.get("artifact")
    ]


def register_board(boards, required, board):
    """Apply a reviewed addition to a draft catalog. The caller owns I/O and locking."""
    require(all(b["id"] != board["id"] for b in boards), "Duplicate board ID")
    keys = responsibilities(board)
    require(len(keys) == len(set(keys)), "Duplicate responsibility")
    require(
        not set(keys).intersection(owner_index(boards)), "Responsibility already owned"
    )
    require(not broken_handoffs(board, {b["id"] for b in boards}), "Invalid handoff")
    boards.append(board)
    for key in keys:
        if key not in required:
            required.append(key)


def filter_boards(boards, params, *, contains=(), exact=(), groups=()):
    """Apply opt-in read filters without changing records or their order."""
    rows = list(boards)
    for mode, fields in (("contains", contains), ("exact", exact), ("groups", groups)):
        for key, field in fields:
            value = (params.get(key) or [""])[0].strip().lower()
            if not value:
                continue
            if mode == "groups":
                rows = [
                    b
                    for b in rows
                    if any(
                        item == "*" or value in item.lower()
                        for item in b.get(field) or []
                    )
                ]
            elif mode == "exact":
                rows = [b for b in rows if (b.get(field) or "").lower() == value]
            else:
                rows = [b for b in rows if value in (b.get(field) or "").lower()]
    return rows


def inventory(root):
    """Only immediate children in the workspace's dedicated boards folder."""
    parent = root / "boards"
    require(not parent.is_symlink() and parent.is_dir(), "Missing boards directory")
    found = {}
    for p in sorted(parent.iterdir()):
        if p.name.startswith("."):
            continue
        require(not p.is_symlink(), "Linked folders are not supported in boards")
        if not p.is_dir():
            continue
        require(ID.fullmatch(p.name), "Use canonical board IDs as directory names")
        manifest = p / "workbench.manifest.json"
        if not manifest.exists() and not manifest.is_symlink():
            found[p.name] = {"id": p.name, "name": p.name, "format": "unknown"}
            continue
        d = loads(read(manifest))
        require(isinstance(d, dict), "Invalid manifest")
        if d.get("schemaVersion") == "workbench-project-manifest-v1":
            key, title, domain = d.get("businessKey"), d.get("title"), d.get("domainId")
            require(text(domain), "Missing Hybrid domain")
            fmt = "hybrid"
        else:
            require(d.get("schemaVersion") == "portal-local-v1", "Unsupported manifest")
            key, title, domain = d.get("id"), d.get("name"), None
            fmt = "local"
        require(
            key == p.name and text(title),
            "Manifest ID or title does not match its directory",
        )
        found[key] = {
            "id": key,
            "name": title,
            "domain": domain,
            "format": fmt,
            "hash": digest(d),
        }
    return found


def coverage(doc, found):
    rows = doc["workbenches"]
    ids = Counter(b["id"] for b in rows)
    owners = owner_index(rows)
    labels = defaultdict(set)
    domains = defaultdict(list)
    issues = []

    def issue(code, detail, keys):
        issues.append(dict(code=code, detail=detail, ids=sorted(keys)))

    for k, count in ids.items():
        if count > 1:
            issue("duplicate_id", k, [k])
    for k, info in found.items():
        if info.get("domain"):
            domains[info["domain"]].append(k)
    for k, bs in domains.items():
        if len(bs) > 1:
            issue("duplicate_domain", k, bs)
    for b in rows:
        bid = b["id"]
        for word in identity(b):
            labels[word].add(bid)
        for h in broken_handoffs(b, ids):
            issue("missing_receiver", h["to"], [bid])
        if b["kind"] != "demo" and bid not in found:
            issue("missing_manifest", bid, [bid])
        if bid in found:
            info = found[bid]
            if info["format"] != b["kind"] or info["name"] != b["name"]:
                issue("manifest_mismatch", bid, [bid])
    for word, bs in labels.items():
        if len(bs) > 1:
            issue("ambiguous_alias", word, bs)
    matrix = ownership_matrix(doc["required"], owners)
    for row in matrix:
        key, bs, state = row["key"], row["ids"], row["state"]
        if state != "unique":
            issue(state, key, bs)
        if key not in doc["required"]:
            issue("unlisted_key", key, bs)
    balance = Counter(m["state"] for m in matrix)
    candidates = [
        {"id": k, "name": item["name"]} for k, item in found.items() if k not in ids
    ]
    return dict(
        matrix=matrix,
        issues=issues,
        candidates=candidates,
        balance={k: balance[k] for k in ("unique", "gap", "overlap")},
    )
