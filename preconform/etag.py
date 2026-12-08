"""Entity tags: syntax, list parsing and comparison.

RFC 9110 section 8.8.3::

    entity-tag = [ weak ] opaque-tag
    weak       = %s"W/"
    opaque-tag = DQUOTE *etagc DQUOTE
    etagc      = %x21 / %x23-7E / obs-text

Two details matter for interoperability and are both exercised by the corpus:

* The opaque tag may contain a comma, so a naive ``split(",")`` on a field value
  mangles valid tags such as ``"one,two"``.
* ``W/`` is defined with the case-sensitive ``%s`` rule, so ``w/"1"`` is not a
  weak entity tag.

Section 8.8.3.2 defines the two comparison functions used by the preconditions:
strong comparison requires both tags to be strong and their opaque tags to be
identical; weak comparison requires only the opaque tags to be identical.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Union

# etagc excludes DQUOTE but permits everything else in the visible range, plus
# obs-text (0x80-0xFF).
_ETAGC = r"[\x21\x23-\x7e\x80-\xff]"
_ENTITY_TAG = re.compile(r'^(W/)?"(' + _ETAGC + r'*)"$')


class EntityTagError(ValueError):
    """Raised when a value is not a syntactically valid entity-tag."""


@dataclass(frozen=True)
class EntityTag:
    """One parsed entity tag."""

    opaque: str
    weak: bool = False

    def render(self) -> str:
        return ('W/"%s"' if self.weak else '"%s"') % self.opaque


ParsedList = Union[str, List[EntityTag]]


def parse_entity_tag(value: str) -> EntityTag:
    """Parse a single entity-tag, raising on anything else."""

    if not isinstance(value, str):
        raise EntityTagError("entity-tag must be a string")
    match = _ENTITY_TAG.match(value)
    if match is None:
        raise EntityTagError("not an entity-tag: %r" % (value,))
    weak, opaque = match.groups()
    return EntityTag(opaque=opaque, weak=bool(weak))


def is_entity_tag(value: str) -> bool:
    return isinstance(value, str) and _ENTITY_TAG.match(value) is not None


def _split_outside_quotes(value: str) -> Optional[List[str]]:
    """Split a list value on commas that are not inside an opaque tag."""

    parts: List[str] = []
    current: List[str] = []
    in_quotes = False
    for character in value:
        if character == '"':
            in_quotes = not in_quotes
            current.append(character)
        elif character == "," and not in_quotes:
            parts.append("".join(current))
            current = []
        else:
            current.append(character)
    if in_quotes:
        return None
    parts.append("".join(current))
    return parts


def parse_etag_list(value: str) -> Optional[ParsedList]:
    """Parse the value of If-Match or If-None-Match.

    Returns ``"*"``, a list of entity tags (which may be empty when the field
    value is empty), or ``None`` when the value is not a valid field value.
    """

    if not isinstance(value, str):
        return None
    text = value.strip(" \t")
    if text == "*":
        return "*"
    if text == "":
        # The ABNF makes the list optional: If-Match = "*" / [ entity-tag
        # *( OWS "," OWS entity-tag ) ]. An empty value is therefore a
        # syntactically valid empty list, not a syntax error.
        return []
    parts = _split_outside_quotes(text)
    if parts is None:
        return None
    tags: List[EntityTag] = []
    for part in parts:
        candidate = part.strip(" \t")
        if not candidate:
            # A trailing or doubled comma produces an empty member, which the
            # grammar does not allow.
            return None
        if not is_entity_tag(candidate):
            return None
        tags.append(parse_entity_tag(candidate))
    return tags


def strong_match(left: EntityTag, right: EntityTag) -> bool:
    """RFC 9110 section 8.8.3.2 strong comparison."""

    return (not left.weak) and (not right.weak) and left.opaque == right.opaque


def weak_match(left: EntityTag, right: EntityTag) -> bool:
    """RFC 9110 section 8.8.3.2 weak comparison."""

    return left.opaque == right.opaque
