"""experiment_audit: a reusable pre-registered A/B-test audit toolkit.

Pipeline per experiment: loader (CSV + schema + arm mapping + quality) ->
prereg (DESIGN.md generated before analysis) -> stats / CUPED / sequential /
uplift analyses -> report (memo + site) with every number generated from
reports/*.csv. See `python -m experiment_audit run --help`.
"""

__version__ = "1.0.0"

__all__ = ["__version__"]
