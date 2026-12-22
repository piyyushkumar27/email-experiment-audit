"""Generate the synthetic dataset for EMAIL-2026-014.

The dataset is SYNTHETIC and illustrative: no real subscribers were used.
It is seeded and fully reproducible (``python3 src/generate_data.py``).

Design intent (documented so the audit scenario is transparent):
- 24,000 subscribers per arm, exact 50/50 assignment.
- Control click-through rate per delivered email ~2.9-3.0%.
- Variant B improves subject/preview appeal modestly: higher open
  probability and higher click-given-open, but the *true* uplift is
  deliberately set below the pre-registered 15% relative MDE, so an
  honest analysis is likely to land in the "inconclusive" zone unless
  sampling noise says otherwise. The decision memo must follow the
  pre-registered rule whatever the seeded sample produces.
- Apple Mail clients have inflated observed opens (MPP auto-opens),
  which is why opens are demoted to a diagnostic metric.
- Effects vary a little by tenure segment (dormant subscribers respond
  less to a louder subject line), enabling a pre-specified subgroup
  check -- labelled exploratory, never a basis for shipping.
"""

from __future__ import annotations

import csv
import random
from pathlib import Path

SEED = 20261201
N_PER_ARM = 24_000
OUT = Path(__file__).resolve().parent.parent / "data" / "email_experiment.csv"

SEGMENTS = ["new", "established", "dormant"]
SEGMENT_WEIGHTS = [0.28, 0.52, 0.20]
CLIENTS = ["apple_mail", "gmail", "outlook", "other"]
CLIENT_WEIGHTS = [0.46, 0.32, 0.12, 0.10]
DEVICES = ["mobile", "desktop"]
DEVICE_WEIGHTS = [0.68, 0.32]

# Per-segment behaviour. B multiplies open prob and click|open prob.
SEGMENT_PARAMS = {
    # segment: (delivered_p, open_p, click_given_open_A, click_given_open_B, direct_click_p)
    "new": (0.985, 0.240, 0.118, 0.126, 0.0020),
    "established": (0.983, 0.230, 0.108, 0.117, 0.0018),
    "dormant": (0.975, 0.150, 0.085, 0.086, 0.0010),
}
OPEN_BUMP_B = 1.045          # B subject line: +4.5% relative on open prob
APPLE_AUTO_OPEN_P = 0.30     # MPP: of Apple users who did not truly open, 30% record an auto-open
CONVERT_GIVEN_CLICK = {"A": 0.26, "B": 0.27}
CONVERT_GIVEN_NO_CLICK = 0.0008
UNSUB_P = {"A": 0.0018, "B": 0.0021}
SPAM_P = {"A": 0.00015, "B": 0.00020}
BOT_GIVEN_CLICK = 0.012      # fraction of clicks flagged suspected-bot (security scanners)


def main() -> None:
    rng = random.Random(SEED)
    variants = ["A"] * N_PER_ARM + ["B"] * N_PER_ARM
    rng.shuffle(variants)  # exact 50/50 allocation, shuffled order

    rows = []
    for i, variant in enumerate(variants, start=1):
        segment = rng.choices(SEGMENTS, SEGMENT_WEIGHTS)[0]
        client = rng.choices(CLIENTS, CLIENT_WEIGHTS)[0]
        device = rng.choices(DEVICES, DEVICE_WEIGHTS)[0]
        delivered_p, open_p, click_open_a, click_open_b, direct_p = SEGMENT_PARAMS[segment]

        delivered = 1 if rng.random() < delivered_p else 0
        bounced_hard = 0 if delivered else 1

        opened = 0
        clicked = 0
        converted = 0
        unsubscribed = 0
        spam = 0
        bot = 0
        hours_to_open = ""
        hours_to_click = ""

        if delivered:
            true_open_p = open_p * (OPEN_BUMP_B if variant == "B" else 1.0)
            true_open = rng.random() < true_open_p
            observed_open = true_open
            if client == "apple_mail" and not true_open and rng.random() < APPLE_AUTO_OPEN_P:
                observed_open = True  # MPP machine open
            opened = 1 if observed_open else 0

            click_p = (
                (click_open_b if variant == "B" else click_open_a)
                if true_open
                else direct_p
            )
            clicked = 1 if rng.random() < click_p else 0

            if clicked:
                converted = 1 if rng.random() < CONVERT_GIVEN_CLICK[variant] else 0
                bot = 1 if rng.random() < BOT_GIVEN_CLICK else 0
            else:
                converted = 1 if rng.random() < CONVERT_GIVEN_NO_CLICK else 0

            unsubscribed = 1 if rng.random() < UNSUB_P[variant] else 0
            spam = 1 if rng.random() < SPAM_P[variant] else 0

            if opened:
                hours_to_open = round(rng.uniform(0.1, 96), 1)
            if clicked:
                base = float(hours_to_open) if hours_to_open else rng.uniform(1, 48)
                hours_to_click = round(min(base + rng.uniform(0.05, 12), 167), 1)

        rows.append(
            {
                "user_id": f"U-{i:06d}",
                "variant": variant,
                "segment": segment,
                "mail_client": client,
                "device": device,
                "assigned_at": "2026-12-01T08:00:00+05:30",
                "delivered": delivered,
                "bounced_hard": bounced_hard,
                "opened": opened,
                "clicked": clicked,
                "converted": converted,
                "unsubscribed": unsubscribed,
                "spam_complaint": spam,
                "suspected_bot_click": bot,
                "hours_to_open": hours_to_open,
                "hours_to_click": hours_to_click,
            }
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows):,} rows -> {OUT} (seed={SEED})")


if __name__ == "__main__":
    main()
