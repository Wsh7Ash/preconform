"""Precondition evaluation in the order RFC 9110 section 13.2.2 requires.

The evaluator answers one question: given a request's conditional header
fields, the selected representation, and the status the request would have
produced without those fields, what should the server do?

Outcomes are normalised so the corpus is not tied to one server's status
mapping:

``perform``
    No precondition decided the result; apply the method and answer with the
    status the request would have had anyway.
``not-modified``
    If-None-Match or If-Modified-Since evaluated to false on GET/HEAD.
``precondition-failed``
    If-Match or If-Unmodified-Since evaluated to false.

Section 13.2.2 is implemented literally, including the two jumps that make the
"ignore" rules observable: step 1 continues to step 3 (skipping
If-Unmodified-Since) and step 3 continues to step 5 (skipping
If-Modified-Since). Step 5 is If-Range, which this project deliberately leaves
to the range corpus; a request that reaches step 5 raises ``OutOfScope`` rather
than guessing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Mapping, Optional, Tuple

from .dates import parse_http_date
from .etag import EntityTag, parse_etag_list, strong_match, weak_match


class OutOfScope(RuntimeError):
    """Raised for a request whose outcome is owned by another corpus."""


@dataclass(frozen=True)
class Representation:
    """The selected representation the preconditions are tested against."""

    exists: bool = True
    etag: Optional[str] = None
    last_modified: Optional[datetime] = None


@dataclass(frozen=True)
class Decision:
    outcome: str
    status: int
    step: int
    reason: str
    ignored: Tuple[str, ...] = field(default_factory=tuple)

    def as_dict(self) -> Dict[str, object]:
        return {
            "outcome": self.outcome,
            "status": self.status,
            "step": self.step,
            "reason": self.reason,
            "ignored": list(self.ignored),
        }


def _header(headers: Mapping[str, str], name: str) -> Optional[str]:
    wanted = name.lower()
    for key, value in headers.items():
        if key.lower() == wanted:
            return value
    return None


def _representation_tag(representation: Representation) -> Optional[EntityTag]:
    if representation.etag is None:
        return None
    parsed = parse_etag_list(representation.etag)
    if isinstance(parsed, list) and len(parsed) == 1:
        return parsed[0]
    return None


def _method_is_get_or_head(method: str) -> bool:
    return method.upper() in ("GET", "HEAD")


def _if_match_condition(value: str, representation: Representation) -> Tuple[bool, str]:
    """Evaluate If-Match. Truth means "the method may be applied"."""

    parsed = parse_etag_list(value)
    if parsed == "*":
        return representation.exists, "wildcard compared with representation existence"
    if parsed is None:
        # Step 3 of the If-Match evaluation: "Otherwise, the condition is false."
        return False, "field value is not a valid entity-tag list"
    tags = parsed
    if not tags:
        return False, "field value is an empty entity-tag list"
    if not representation.exists:
        return False, "the target resource has no current representation"
    current = _representation_tag(representation)
    if current is None:
        return False, "the selected representation has no usable ETag"
    for tag in tags:
        if strong_match(tag, current):
            return True, "strong comparison matched"
    return False, "no listed tag matched using strong comparison"


def _if_none_match_condition(
    value: str, representation: Representation
) -> Tuple[bool, str]:
    """Evaluate If-None-Match. Truth means "no listed tag matched"."""

    parsed = parse_etag_list(value)
    if parsed == "*":
        return (not representation.exists), "wildcard compared with representation existence"
    if parsed is None:
        # Step 3 of the If-None-Match evaluation: "Otherwise, the condition is
        # true." An unusable field value therefore does not block the request.
        return True, "field value is not a valid entity-tag list"
    tags = parsed
    if not tags:
        return True, "field value is an empty entity-tag list"
    if not representation.exists:
        return True, "the target resource has no current representation"
    current = _representation_tag(representation)
    if current is None:
        return True, "the selected representation has no usable ETag"
    for tag in tags:
        if weak_match(tag, current):
            return False, "weak comparison matched"
    return True, "no listed tag matched using weak comparison"


def evaluate(
    method: str,
    headers: Mapping[str, str],
    representation: Representation,
    unconditional_status: int = 200,
    *,
    now: Optional[datetime] = None,
) -> Decision:
    """Evaluate preconditions in RFC 9110 section 13.2.2 order.

    ``unconditional_status`` is what the same request would answer without any
    conditional header field, after normal request checks but before the method
    is applied.
    """

    method = method.upper()
    ignored = []

    # Section 13.2.1: preconditions are ignored when the response would not be
    # 2xx or 412, and for methods that neither select nor modify a selected
    # representation.
    if unconditional_status != 412 and not (200 <= unconditional_status <= 299):
        return Decision(
            outcome="perform",
            status=unconditional_status,
            step=0,
            reason=(
                "preconditions ignored: the unconditional response %d is neither "
                "2xx nor 412" % unconditional_status
            ),
        )
    if method in ("OPTIONS", "TRACE", "CONNECT"):
        return Decision(
            outcome="perform",
            status=unconditional_status,
            step=0,
            reason=(
                "preconditions ignored: %s does not select or modify a "
                "representation" % method
            ),
        )

    if_match = _header(headers, "If-Match")
    if_unmodified_since = _header(headers, "If-Unmodified-Since")
    if_none_match = _header(headers, "If-None-Match")
    if_modified_since = _header(headers, "If-Modified-Since")
    has_range = _header(headers, "Range") is not None
    has_if_range = _header(headers, "If-Range") is not None

    # Step 1.
    if if_match is not None:
        condition, note = _if_match_condition(if_match, representation)
        if not condition:
            return Decision(
                outcome="precondition-failed",
                status=412,
                step=1,
                reason="If-Match evaluated to false: %s" % note,
                ignored=tuple(ignored),
            )
        if if_unmodified_since is not None:
            # "A recipient MUST ignore If-Unmodified-Since if the request
            # contains an If-Match header field." Step 1 continues to step 3,
            # so the field is never reached.
            ignored.append("If-Unmodified-Since")

    # Step 2.
    elif if_unmodified_since is not None:
        if representation.last_modified is None:
            ignored.append("If-Unmodified-Since")
        else:
            limit = parse_http_date(if_unmodified_since, now=now)
            if limit is None:
                # Not a valid HTTP-date, which includes a list of dates.
                ignored.append("If-Unmodified-Since")
            elif representation.last_modified <= limit:
                pass
            else:
                return Decision(
                    outcome="precondition-failed",
                    status=412,
                    step=2,
                    reason="If-Unmodified-Since evaluated to false",
                    ignored=tuple(ignored),
                )

    # Step 3.
    if if_none_match is not None:
        condition, note = _if_none_match_condition(if_none_match, representation)
        if not condition:
            if _method_is_get_or_head(method):
                return Decision(
                    outcome="not-modified",
                    status=304,
                    step=3,
                    reason="If-None-Match evaluated to false: %s" % note,
                    ignored=tuple(ignored),
                )
            return Decision(
                outcome="precondition-failed",
                status=412,
                step=3,
                reason="If-None-Match evaluated to false: %s" % note,
                ignored=tuple(ignored),
            )
        if if_modified_since is not None:
            # Step 3 continues to step 5, so If-Modified-Since never runs.
            ignored.append("If-Modified-Since")

    # Step 4.
    elif _method_is_get_or_head(method) and if_modified_since is not None:
        if representation.last_modified is None:
            ignored.append("If-Modified-Since")
        else:
            limit = parse_http_date(if_modified_since, now=now)
            if limit is None:
                ignored.append("If-Modified-Since")
            elif representation.last_modified <= limit:
                return Decision(
                    outcome="not-modified",
                    status=304,
                    step=4,
                    reason="If-Modified-Since evaluated to false",
                    ignored=tuple(ignored),
                )
    elif if_modified_since is not None and not _method_is_get_or_head(method):
        # "A recipient MUST ignore the If-Modified-Since header field if ...
        # the request method is neither GET nor HEAD."
        ignored.append("If-Modified-Since")

    # Step 5 belongs to the range corpus.
    if has_range and has_if_range and method == "GET":
        raise OutOfScope(
            "If-Range evaluation is covered by the rangeconform corpus, not here"
        )

    # Step 6.
    return Decision(
        outcome="perform",
        status=unconditional_status,
        step=6,
        reason="no precondition decided the result",
        ignored=tuple(ignored),
    )
