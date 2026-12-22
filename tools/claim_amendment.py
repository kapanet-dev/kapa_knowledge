# SPDX-License-Identifier: AGPL-3.0-only
"""Preview one externally verified paragraph change against accepted claim links.

Paragraph IDs must be fully qualified kapa_skills references. The caller
supplies applicability findings, including any transitional-rule uncertainty.
"""

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Literal, get_args

Role = Literal["support", "counterevidence", "background", "unverified-citation"]


@dataclass(frozen=True)
class Amendment:
    paragraph: str
    before: str
    after: str
    effective: date


@dataclass(frozen=True)
class ClaimLink:
    claim_revision: str
    relation_revision: str
    paragraph: str
    source_revision: str
    role: Role
    condition: str
    as_of: date
    uncertainty: str = ""


@dataclass(frozen=True)
class Review:
    link: ClaimLink
    amendment: Amendment
    hold_reason: str | None


def _check_ids(*values: str) -> None:
    if any(not isinstance(v, str) or not v or v != v.strip() for v in values):
        raise ValueError("missing or padded identifier")


def preview(change: Amendment, links: Iterable[ClaimLink]) -> tuple[Review, ...]:
    """Return one item per distinct affected link, preserving input order.

    Only confirmed non-dependencies qualify as background. Dates are
    evidence for the reviewer and do not decide legal applicability.
    """
    _check_ids(change.paragraph, change.before, change.after)
    if type(change.effective) is not date:
        raise ValueError("expected effective date")
    if change.before == change.after:
        raise ValueError("expected distinct source revisions")

    items = []
    seen = set()
    for link in links:
        _check_ids(
            link.claim_revision,
            link.relation_revision,
            link.paragraph,
            link.source_revision,
        )
        if type(link.as_of) is not date:
            raise ValueError("expected as_of date")
        if not isinstance(link.condition, str) or not isinstance(link.uncertainty, str):
            raise ValueError("expected condition and uncertainty text")
        if link.role not in get_args(Role):
            raise ValueError("unknown relation role")
        if link in seen:
            continue
        seen.add(link)
        if (link.paragraph, link.source_revision) != (change.paragraph, change.before):
            continue
        if link.role == "background":
            continue
        reason = link.uncertainty.strip() or None
        if link.role == "unverified-citation":
            reason = reason or "dependency unverified"
        items.append(Review(link, change, reason))
    return tuple(items)


def merge_preview(
    existing: Iterable[Review], incoming: Iterable[Review]
) -> tuple[Review, ...]:
    """Keep the first occurrence of each complete review without persisting it."""
    queue = dict.fromkeys(existing)
    queue.update(dict.fromkeys(incoming))
    return tuple(queue)
