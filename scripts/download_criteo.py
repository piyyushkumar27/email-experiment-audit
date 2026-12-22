"""Fetch the Criteo uplift dataset (v2.1) and verify checksums.

Primary source: Criteo AI Lab official release (CC BY-NC-SA 4.0).
Fallback source: the byte-identical GitHub mirror in maks-sh/scikit-uplift-data
(release criteo-v1), file criteo10.csv.gz (documented 1/10 subsample,
1,397,960 rows). The full official file is criteo.csv.gz (13,979,592 rows).

Usage (needs unrestricted network egress):
    python scripts/download_criteo.py [--full] [--out data/raw/criteo.csv.gz]

The download is verified against published SHA-256 hashes before anything is
kept; on mismatch the file is discarded and the script exits non-zero.
"""

import argparse
import hashlib
import pathlib
import sys
import urllib.request

OFFICIAL = "https://go.criteo.net/criteo-research-uplift-v2.1.csv.gz"
MIRROR_10 = ("https://github.com/maks-sh/scikit-uplift-data/releases/"
             "download/criteo-v1/criteo10.csv.gz")
MIRROR_FULL = ("https://github.com/maks-sh/scikit-uplift-data/releases/"
               "download/criteo-v1/criteo.csv.gz")

SHA256_10 = "020cfae1dab2ab02fa3d0cea89eccbc6f1e8ad32de43afbe142fbce4aa8f8b44"
SHA256_FULL = "2716e1bf0fd157a93b5bf86924d9088419dfbac2022c6cd90030220634f616dc"


def fetch(url: str, dest: pathlib.Path) -> pathlib.Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "experiment-audit/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    tmp.rename(dest)
    return dest


def sha256_of(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--full", action="store_true",
                    help="fetch the full 13.98M-row file instead of the 1/10 subsample")
    ap.add_argument("--out", default=None, help="output path (default data/raw/criteo*.csv.gz)")
    args = ap.parse_args()

    if args.full:
        urls, expected = [OFFICIAL, MIRROR_FULL], SHA256_FULL
        default_out = pathlib.Path("data/raw/criteo.csv.gz")
    else:
        urls, expected = [MIRROR_10], SHA256_10
        default_out = pathlib.Path("data/raw/criteo10.csv.gz")
    out = pathlib.Path(args.out) if args.out else default_out

    if out.exists() and sha256_of(out) == expected:
        print(f"already present and verified: {out}")
        return 0

    last_error = None
    for url in urls:
        try:
            print(f"downloading {url} -> {out}")
            fetch(url, out)
        except Exception as exc:  # network error: try next source
            last_error = exc
            print(f"  failed: {exc}", file=sys.stderr)
            continue
        got = sha256_of(out)
        if got == expected:
            print(f"verified SHA-256 {got}")
            print("next: gunzip to data/raw/criteo.csv, then run the toolkit with configs/criteo.yaml")
            return 0
        print(f"  checksum mismatch: got {got}, expected {expected}", file=sys.stderr)
        out.unlink(missing_ok=True)
        last_error = RuntimeError("checksum mismatch")

    print(f"ERROR: could not fetch a verified Criteo file ({last_error}). "
          "Check network egress to go.criteo.net / github.com release assets.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
