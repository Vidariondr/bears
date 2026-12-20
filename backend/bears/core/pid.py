"""Mirrors Navidrome's Persistent ID (PID) expression system so Bears can tell, before
committing a tag edit or album move, whether that edit would change a track's or album's PID
and risk orphaning favorites/playlists/ratings in Navidrome.

Navidrome expression syntax: "priority_field|fallback_field1,fallback_field2,...". The
priority field wins when present on the track; otherwise the PID is derived from the
concatenation of the fallback fields. See docs/navidrome-pid.md for the research behind this.

Cover art (embedded pictures, Folder covers) is in no PID expression, so cover-only writes skip
this check (docs/navidrome-pid.md, "Cover art is exempt").
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class PidExpression:
    priority_field: str | None
    fallback_fields: tuple[str, ...]


@dataclass(frozen=True)
class PidImpact:
    changes: bool
    reason: str


def parse_pid_expression(expr: str) -> PidExpression:
    expr = expr.strip()
    if "|" in expr:
        priority_field, fallback_part = expr.split("|", 1)
        priority_field = priority_field.strip() or None
    else:
        priority_field, fallback_part = None, expr
    fallback_fields = tuple(f.strip() for f in fallback_part.split(",") if f.strip())
    return PidExpression(priority_field=priority_field, fallback_fields=fallback_fields)


def check_pid_impact(
    expr: PidExpression,
    current_tags: dict[str, str | None],
    edited_fields: set[str],
) -> PidImpact:
    """Given the expression, the track's/album's current tag values, and the set of tag
    names a pending edit would touch, decide whether the PID would change."""

    if expr.priority_field is not None:
        if expr.priority_field in edited_fields:
            return PidImpact(
                changes=True,
                reason=f"edit changes the priority PID field '{expr.priority_field}' directly",
            )

        priority_present = bool(current_tags.get(expr.priority_field))
        if not priority_present:
            touched = edited_fields & set(expr.fallback_fields)
            if touched:
                return PidImpact(
                    changes=True,
                    reason=(
                        f"priority field '{expr.priority_field}' is absent, so the PID falls "
                        f"back to {sorted(touched)}, which this edit changes"
                    ),
                )
            return PidImpact(
                changes=False,
                reason=(
                    f"priority field '{expr.priority_field}' is absent, so the PID falls "
                    f"back to {sorted(expr.fallback_fields)}, which this edit doesn't change"
                ),
            )
        return PidImpact(changes=False, reason="priority field present and untouched")

    touched = edited_fields & set(expr.fallback_fields)
    if touched:
        return PidImpact(
            changes=True, reason=f"edit changes fallback PID field(s) {sorted(touched)}"
        )
    return PidImpact(changes=False, reason="edit does not touch any PID field")
