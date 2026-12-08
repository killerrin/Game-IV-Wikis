"""Extract current page source and matching uploads from phpMyAdmin dumps."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import shutil

WIKIS = {"eotiv": "killerri_eotW", "fotv": "killerri_fotv", "home": "killerri_mediawiki_home"}
INSERT = re.compile(rb"(?m)^INSERT INTO `(page|revision|text|image|categorylinks)` \(([^\r\n]+)\) VALUES\s*")
TOKEN = re.compile(rb"""\s*(?:(?P<string>'(?:[^'\\]|\\[\s\S]|'')*')|(?P<hex>0[xX][\da-fA-F]+)|(?P<number>-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|(?P<null>NULL)|(?P<punct>[(),;]))""")
ESCAPES = {b"0": b"\0", b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"Z": b"\x1a"}


def sql_rows(data):
    for statement in INSERT.finditer(data):
        table = statement[1].decode()
        columns = [name.decode() for name in re.findall(rb"`([a-z0-9_]+)`", statement[2])]
        position = statement.end()
        values = []
        while True:
            match = TOKEN.match(data, position)
            if match is None:
                raise ValueError(f"Unsupported SQL token in {table} at byte {position}")
            position = match.end()
            kind = match.lastgroup
            value = match[kind]
            if kind == "punct":
                if value == b")":
                    if len(values) != len(columns):
                        raise ValueError(f"Wrong column count in {table} at byte {position}")
                    yield table, dict(zip(columns, values))
                    values = []
                if value == b";":
                    break
                continue
            if kind == "string":
                value = re.sub(rb"\\([\s\S])|''", lambda m: ESCAPES.get(m[1], m[1] or b"'"), value[1:-1])
            elif kind == "hex":
                value = bytes.fromhex(value[2:].decode())
            elif kind == "null":
                value = None
            values.append(value)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def extract(dump, image_root, output):
    tables = {name: [] for name in ("page", "revision", "text", "image", "categorylinks")}
    for table, row in sql_rows(dump.read_bytes()):
        tables[table].append(row)
    revisions = {row["rev_id"]: row for row in tables["revision"]}
    texts = {row["old_id"]: row for row in tables["text"]}
    categories = {}
    for row in tables["categorylinks"]:
        categories.setdefault(row["cl_from"], []).append(row["cl_to"].decode())
    (output / "pages").mkdir(parents=True)
    (output / "uploads").mkdir()
    pages = []
    for page in tables["page"]:
        page_id = page["page_id"]
        title = page["page_title"].decode()
        revision = revisions.get(page["page_latest"])
        entry = {
            "id": int(page_id), "namespace": int(page["page_namespace"]), "title": title,
            "revision": int(page["page_latest"]), "redirect": page["page_is_redirect"] == b"1",
            "categories": sorted(categories.get(page_id, [])),
        }
        pages.append(entry)
        if revision is None or revision["rev_page"] != page_id:
            entry["status"] = "missing_revision"
        elif int(revision["rev_deleted"]) & 1:
            entry["status"] = "hidden_text"
        else:
            row = texts.get(revision["rev_text_id"])
            if row is None:
                entry["status"] = "missing_text"
                continue
            flags = row["old_flags"].split(b",")
            if flags != [b"utf-8"]:
                entry["status"] = "unsupported_text_encoding"
                continue
            content = row["old_text"]
            content.decode("utf-8")
            if page["page_len"] is not None and len(content) != int(page["page_len"]):
                entry["length_mismatch"] = True
            entry["model"] = (revision["rev_content_model"] or page["page_content_model"] or b"wikitext").decode()
            entry["timestamp"] = revision["rev_timestamp"].decode()
            entry["source"] = f"pages/{int(page_id)}.{'wiki' if entry['model'] == 'wikitext' else 'txt'}"
            (output / entry["source"]).write_bytes(content)
            entry["status"] = "exported"
    uploads = []
    for row in tables["image"]:
        name = row["img_name"].decode()
        entry = {"name": name, "bytes": int(row["img_size"])}
        uploads.append(entry)
        if name in ("", ".", "..") or any(char in name for char in "/\\:"):
            entry["status"] = "unsupported_filename"
            continue
        digest = hashlib.md5(row["img_name"], usedforsecurity=False).hexdigest()
        source = image_root / digest[0] / digest[:2] / name
        if not source.is_file():
            entry["status"] = "missing_local_file"
            continue
        data = source.read_bytes()
        sha1 = hashlib.sha1(data, usedforsecurity=False).hexdigest()
        original_sha1 = row["img_sha1"]
        if len(data) != entry["bytes"] or (original_sha1 and int(sha1, 16) != int(original_sha1, 36)):
            entry["status"] = "file_mismatch"
            continue
        path = Path("uploads", digest[0], digest[:2], name)
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        entry.update(status="exported", source=path.as_posix(), sha1=sha1)
    write_json(output / "pages.json", pages)
    write_json(output / "uploads.json", uploads)
    return {
        "pages": dict(Counter(page["status"] for page in pages)),
        "length_mismatches": sum(page.get("length_mismatch", False) for page in pages),
        "uploads": dict(Counter(upload["status"] for upload in uploads)),
        "largest_upload_bytes": max((upload["bytes"] for upload in uploads if upload["status"] == "exported"), default=0),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dumps", type=Path, help="Folder containing the extracted localhost_*.sql dumps")
    parser.add_argument("wiki_root", type=Path, help="MediaWiki farm folder containing environments/")
    parser.add_argument("output", type=Path, help="New folder for the export")
    args = parser.parse_args()
    args.output.mkdir()
    report = {}
    for wiki, schema in WIKIS.items():
        report[wiki] = extract(
            args.dumps / f"localhost_{schema}.sql",
            args.wiki_root / "environments" / wiki / "images",
            args.output / wiki,
        )
    write_json(args.output / "summary.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
