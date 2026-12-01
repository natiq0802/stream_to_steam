"""Small chart builders shared by both pages."""

import altair as alt
import pandas as pd

from data import AXIS, NAVY, STEAM


def hover_line(
    data: pd.DataFrame,
    x: str,
    y: str,
    y_title: str | None,
    tooltip: list[alt.Tooltip],
    height: int = 240,
    color: str = STEAM,
) -> alt.LayerChart:
    """A line with a crosshair: hovering anywhere snaps to the nearest hour and shows its values."""
    hover = alt.selection_point(
        fields=[x], nearest=True, on="pointermove", empty=False, clear="pointerout"
    )
    base = alt.Chart(data).encode(x=alt.X(f"{x}:T", title=None))
    line = base.mark_line(color=color).encode(
        y=alt.Y(f"{y}:Q", title=y_title, axis=alt.Axis(format="~s"))
    )
    # Invisible, oversized points give the pointer something to snap to.
    targets = base.mark_point(opacity=0, size=400).encode(y=f"{y}:Q").add_params(hover)
    rule = base.mark_rule(color=AXIS, strokeWidth=1).encode(
        opacity=alt.condition(hover, alt.value(1), alt.value(0)), tooltip=tooltip
    )
    dot = base.mark_point(filled=True, size=70, color=color, stroke=NAVY, strokeWidth=2).encode(
        y=f"{y}:Q", opacity=alt.condition(hover, alt.value(1), alt.value(0))
    )
    return alt.layer(line, targets, rule, dot).properties(height=height)
