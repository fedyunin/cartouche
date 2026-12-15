"""Render a sheet to PNG with matplotlib, to check the result without a GIS (optional extra)."""

from __future__ import annotations

from pathlib import Path

from cartouche.model import Line, Picture, Sheet, Text


def render_png(sheet: Sheet, path: Path, dpi: int = 150) -> Path:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("preview needs matplotlib: pip install 'cartouche[preview]'") from exc

    w, h = max(sheet.width, 1), max(sheet.height, 1)
    fig = plt.figure(figsize=(w / 72, h / 72))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    ax.axis("off")
    for it in sheet.items:
        if isinstance(it, Line):
            ax.plot([it.x0, it.x1], [it.top, it.bottom], color="black", lw=it.width)
        elif isinstance(it, Text):
            ax.text(
                it.x0,
                it.bottom,
                it.text,
                fontsize=it.size,
                fontfamily=[it.font, "DejaVu Sans"],
                fontweight="bold" if it.bold else "normal",
                fontstyle="italic" if it.italic else "normal",
                va="baseline",
                ha="left",
            )
        elif isinstance(it, Picture):
            ax.imshow(it.image, extent=(it.x0, it.x1, it.bottom, it.top))
    ax.set_xlim(0, w)
    ax.set_ylim(h, 0)
    fig.savefig(path, dpi=dpi, facecolor="white")
    plt.close(fig)
    return path
