"""Fetch the Cookie Cats A/B-test CSV and verify its checksum.

Source: public GitHub mirror
github.com/ryanschaub/Mobile-Games-A-B-Testing-with-Cookie-Cats
(cookie_cats.csv, master branch). The underlying dataset is the
DataCamp/Kaggle release of Tactile Entertainment's gate_30/gate_40 test;
no publisher licence file is available, so the raw CSV is not redistributed
in this repo (data/raw/ is gitignored) — this script re-fetches it.

Usage: python scripts/download_cookie_cats.py [--out data/raw/cookie_cats.csv]
Verifies MD5 99b48ea3d4a552fa6b27aac60a8cfddf / SHA-256 in data/manifest.json;
exits non-zero on any mismatch.
"""

import argparse
import hashlib
import pathlib
import sys
import urllib.request

URL = ("https://raw.githubusercontent.com/ryanschaub/"
       "Mobile-Games-A-B-Testing-with-Cookie-Cats/master/cookie_cats.csv")
EXPECTED_MD5 = "99b48ea3d4a552fa6b27aac60a8cfddf"
EXPECTED_SHA256 = "5ab54d761fbddcd50de7b88e4eaf7837cba4569474f50c043a4d17ee342c46bd"


def digest(path: pathlib.Path, algo: str) -> str:
    h = hashlib.new(algo)
    h.update(path.read_bytes())
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data/raw/cookie_cats.csv")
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
