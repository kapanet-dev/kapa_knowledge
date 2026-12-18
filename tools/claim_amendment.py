# SPDX-License-Identifier: AGPL-3.0-only
"""Preview one externally verified paragraph change against accepted claim links.

Paragraph IDs must be fully qualified kapa_skills references. The caller
supplies applicability findings, including any transitional-rule uncertainty.
"""

from dataclasses import dataclass
from datetime import date
from typing import Iterable, Literal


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
    role: Literal["support", "counterevidence", "background", "unverified-citation"]
    condition: str
    as_of: date
    uncertainty: str = ""


@dataclass(frozen=True)
class Review:
    link: ClaimLink
    amendment: Amendment
    hold_reason: str | None


def preview(change: Amendment, links: Iterable[ClaimLink]) -> tuple[Review, ...]:
    """Return one item per distinct affected link, preserving input order.

    Only confirmed non-dependencies qualify as background. Dates are
    evidence for the reviewer and do not decide legal applicability.
    """
    if not all(s.strip() for s in (change.paragraph, change.before, change.after)):
        raise ValueError("missing amendment identifier")
    if change.before == change.after:
        raise ValueError("expected distinct source revisions")

    items = []
    for link in dict.fromkeys(links):
        if not all(
            s.strip()
            for s in (
                link.claim_revision,
                link.relation_revision,
                link.paragraph,
                link.source_revision,
            )
        ):
            raise ValueError("missing claim link identifier")
        if (link.paragraph, link.source_revision) != (change.paragraph, change.before):
            continue
        if link.role == "background":
            continue
        reason = link.uncertainty.strip() or None
        if link.role == "unverified-citation":
            reason = reason or "dependency unverified"
        elif link.role not in ("support", "counterevidence"):
            raise ValueError("unknown relation role")
        items.append(Review(link, change, reason))
    return tuple(items)
