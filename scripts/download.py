#!/usr/bin/env python3
"""Download and verify the Hillstrom MineThatData e-mail experiment dataset.

Source of truth is Kevin Hillstrom's public MineThatData E-Mail Analytics and
Data Mining Challenge CSV (2008): 64,000 randomised customers, 12 columns.

The file is fetched to data/raw/hillstrom.csv and accepted only if BOTH checksums
match the published values for the original file:

    MD5     0af45f3c7ee495ed5654b398b1aab809
    SHA-256 0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece

Several mirrors of the identical file are tried in order (publisher first, then
GitHub mirrors, including a tarball fallback for networks that block raw file
hosts). If data/raw/hillstrom.csv already exists with a matching checksum it is
kept as-is. Any checksum mismatch aborts loudly — downstream scripts must never
analyse an unverified file.
"""

import hashlib
import io
import pathlib
import sys
import tarfile
import urllib.request

OUT = pathlib.Path("data/raw/hillstrom.csv")
EXPECTED_MD5 = "0af45f3c7ee495ed5654b398b1aab809"
EXPECTED_SHA256 = "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece"
EXPECTED_ROWS = 64_000
HEADER = "recency,history_segment,history,mens,womens,zip_code,newbie,channel,segment,visit,conversion,spend"

PUBLISHER_URL = (
    "http://www.minethatdata.com/"
    "Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv"
)
DIRECT_URLS = [
    PUBLISHER_URL,
    "https://raw.githubusercontent.com/AryanPatial/Email-Campaign-A-B-Test-Analysis-Uplift-Modeling/main/data/raw/hillstrom.csv",
    "https://raw.githubusercontent.com/OhOmah/email-uplift-study/main/data/raw/hillstrom_email.csv",
    "https://raw.githubusercontent.com/d4nish01/marketlift-causal-marketing-analytics/main/data/raw/hillstrom.csv",
]
# (repo, member suffix) fallbacks fetched as tarballs via codeload.github.com
TARBALL_FALLBACKS = [
    ("OhOmah/email-uplift-study", "data/raw/hillstrom_email.csv"),
    ("AryanPatial/Email-Campaign-A-B-Test-Analysis-Uplift-Modeling", "data/raw/hillstrom.csv"),
]

UA = {"User-Agent": "email-experiment-audit/1.0"}


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def fetch_from_tarball(repo: str, suffix: str) -> bytes:
    blob = fetch(f"https://codeload.github.com/{repo}/tar.gz/refs/heads/main")
    with tarfile.open(fileobj=io.BytesIO(blob)) as tf:
        for member in tf.getmembers():
            if member.name.endswith("/" + suffix):
                return tf.extractfile(member).read()
    raise RuntimeError(f"{suffix} not found in {repo} tarball")


def verify(data: bytes) -> bool:
    md5 = hashlib.md5(data).hexdigest()
    sha256 = hashlib.sha256(data).hexdigest()
    text = data.decode("utf-8", errors="strict")
    lines = text.strip().splitlines()
    ok = (
        md5 == EXPECTED_MD5
        and sha256 == EXPECTED_SHA256
        and len(lines) == EXPECTED_ROWS + 1
        and lines[0].strip() == HEADER
    )
    if not ok:
        print(
            f"  checksum/shape mismatch: md5={md5} sha256={sha256} "
            f"lines={len(lines)} header={lines[0][:40]!r}",
            file=sys.stderr,
        )
    return ok


def main() -> int:
    if OUT.exists() and verify(OUT.read_bytes()):
        print(f"OK already present and verified: {OUT}")
        return 0

    attempts = [(f"direct {u}", (lambda u=u: fetch(u))) for u in DIRECT_URLS]
    attempts += [
        (f"tarball {repo}:{suffix}", (lambda r=repo, s=suffix: fetch_from_tarball(r, s)))
        for repo, suffix in TARBALL_FALLBACKS
    ]

    errors = []
    for label, getter in attempts:
        try:
            print(f"Trying {label} ...")
            data = getter()
        except Exception as exc:  # network errors on one mirror must not abort the rest
            errors.append(f"{label}: {exc!r}")
            continue
        if verify(data):
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_bytes(data)
            print(f"Wrote {OUT} ({len(data):,} bytes, MD5 {EXPECTED_MD5})")
            return 0
        errors.append(f"{label}: checksum mismatch")

    print("ERROR: no source returned a file matching the published checksums.", file=sys.stderr)
    for err in errors:
        print(f"  - {err}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
