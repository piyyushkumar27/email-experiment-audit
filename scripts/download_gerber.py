"""Fetch the Gerber–Green–Larimer (2008) voter-mobilisation CSV and verify it.

Source: public GitHub mirror github.com/TarekDib03/Analytics
(Week4-Trees/Data/gerber.csv), a course replication CSV of the Michigan
August 2006 primary social-pressure mail experiment. The raw CSV is not
redistributed in this repo (data/raw/ is gitignored) — this script re-fetches it.

Usage: python scripts/download_gerber.py [--out data/raw/gerber.csv]
Verifies MD5 56161c22ffa80cfc8637334891d6d402 / SHA-256 in data/manifest.json;
exits non-zero on any mismatch.
"""

import argparse
import hashlib
import pathlib
import sys
import urllib.request

URL = "https://raw.githubusercontent.com/TarekDib03/Analytics/master/Week4-Trees/Data/gerber.csv"
EXPECTED_MD5 = "56161c22ffa80cfc8637334891d6d402"
EXPECTED_SHA256 = "b04b5bb7519d4ad3b00c69c5b2d32e9f04fddee36d8f9e5d2b2f7a6054311b1c"


def digest(path: pathlib.Path, algo: str) -> str:
    h = hashlib.new(algo)
    h.update(path.read_bytes())
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data/raw/gerber.csv")
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not (out.exists() and digest(out, "md5") == EXPECTED_MD5):
        req = urllib.request.Request(URL, headers={"User-Agent": "experiment-audit/1.0"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            out.write_bytes(resp.read())
    md5, sha = digest(out, "md5"), digest(out, "sha256")
    if md5 != EXPECTED_MD5 or sha != EXPECTED_SHA256:
        print(f"CHECKSUM MISMATCH for {out}: md5={md5} sha256={sha}; refusing to keep file.",
              file=sys.stderr)
        out.unlink(missing_ok=True)
        return 1
    print(f"verified {out} (md5 {md5})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
