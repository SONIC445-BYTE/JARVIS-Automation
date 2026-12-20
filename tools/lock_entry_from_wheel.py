"""Build one package's entry for the Level6 sandbox lock from an official wheel.

Why: re-baselining a single package (e.g. a security upgrade) should not
require trusting whatever happens to be installed on some machine. A wheel
downloaded from PyPI, checked against PyPI's published sha256, contains the
exact bytes pip installs. This reads the wheel's RECORD, hashes each listed
file the same way sandbox_env._hash_file does ("sha256:<hex>" of the bytes),
and applies the same exclusions as sandbox_env._iter_distribution_files
(__pycache__, and the D22 install-marker files). Each file's bytes are also
checked against the wheel's own RECORD hash.

Validated (v3.22): run on the official pillow-11.3.0 cp312 win_amd64 wheel,
it reproduces the committed lock's pillow entry exactly -- same 118 paths,
same hashes.

Usage: python tools/lock_entry_from_wheel.py WHEEL --expect-sha256 HEX
Prints the JSON entry: {"name", "version", "files"}.
"""
import argparse
import base64
import csv
import hashlib
import io
import json
import sys
import zipfile
from pathlib import PurePosixPath

MARKERS = {"INSTALLER", "REQUESTED", "RECORD", "direct_url.json"}


def is_excluded(rel: str) -> bool:
    parts = PurePosixPath(rel).parts
    if "__pycache__" in parts:
        return True
    return len(parts) == 2 and parts[0].endswith(".dist-info") and parts[1] in MARKERS


def entry_from_wheel(path: str) -> dict:
    with zipfile.ZipFile(path) as zf:
        record_name = next(n for n in zf.namelist() if n.endswith(".dist-info/RECORD") and n.count("/") == 1)
        dist_info = record_name.split("/")[0]
        name, version = dist_info[: -len(".dist-info")].rsplit("-", 1)
        files = {}
        rows = csv.reader(io.StringIO(zf.read(record_name).decode("utf-8")))
        for rel, digest, _size in rows:
            if is_excluded(rel):
                continue
            if ".data/" in rel:
                raise SystemExit(f"{rel}: .data/ install schemes are not handled")
            data = zf.read(rel)
            algo, _, b64 = digest.partition("=")
            want = base64.urlsafe_b64decode(b64 + "=" * (-len(b64) % 4))
            if algo != "sha256" or hashlib.sha256(data).digest() != want:
                raise SystemExit(f"{rel}: bytes do not match the wheel's RECORD")
            files[rel] = "sha256:" + hashlib.sha256(data).hexdigest()
    return {"name": name.lower(), "version": version, "files": files}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("wheel")
    ap.add_argument("--expect-sha256", required=True, help="sha256 PyPI publishes for this wheel")
    a = ap.parse_args()
    got = hashlib.sha256(open(a.wheel, "rb").read()).hexdigest()
    if got != a.expect_sha256:
        sys.exit(f"wheel sha256 {got} != expected {a.expect_sha256}")
    json.dump(entry_from_wheel(a.wheel), sys.stdout, indent=2, sort_keys=True)
