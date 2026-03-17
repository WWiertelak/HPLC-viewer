"""
Matplotlib-based chart generation — exactly replicates HPLC_Viewer.plot() logic.
GU axis via ax.twiny(), same as original code.
"""

from io import BytesIO

import numpy as np
import matplotlib
matplotlib.use("Agg")  # non-interactive backend for server use
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import pandas as pd


# Same color cycle as matplotlib default
TRACE_COLORS = [
    "#1f77b4", "#ff7f0e", "#2ca02c", "#d62728",
    "#9467bd", "#8c564b", "#e377c2", "#7f7f7f",
    "#bcbd22", "#17becf",
]


def _setup_axes(ax1, start: float, stop: float, title: str = "") -> None:
    """Apply common axis styling."""
    ax1.set_xlim(start, stop)
    ax1.set_yticks([])
    ax1.set_xlabel("Time [min]", fontsize=12)
    ax1.set_ylabel("Fluorescence", fontsize=12)
    ax1.tick_params(axis="x", labelsize=10)
    ax1.grid(True, axis="x", linestyle="--", alpha=0.25)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.spines["left"].set_visible(False)
    if title:
        ax1.set_title(title, fontsize=13, pad=6)


def _add_gu_axis(ax1, gu_df: pd.DataFrame, start: float, stop: float) -> None:
    """
    Add GU ticks on a shared top x-axis — exactly as in HPLC_Viewer.plot():
        ax2 = plt.twiny()
        ax2.set_xlim(ax1.get_xlim())
        ax2.set_xticks(GU['Time [min]'])
        ax2.set_xticklabels(GU['GU'])
    """
    if gu_df is None or gu_df.empty:
        return
    gf = gu_df[
        (gu_df["Time [min]"] >= start) & (gu_df["Time [min]"] <= stop)
    ].dropna(subset=["GU"])
    if gf.empty:
        return

    ax2 = ax1.twiny()
    ax2.set_xlabel("GU", fontsize=12)
    ax2.set_xlim(ax1.get_xlim())
    ax2.set_xticks(gf["Time [min]"].tolist())
    ax2.set_xticklabels([str(int(round(v))) for v in gf["GU"].tolist()])
    ax2.tick_params(axis="x", labelsize=10)


def build_overlay_figure(
    samples: list[pd.DataFrame],
    names: list[str],
    gu_df: pd.DataFrame | None,
    start: float,
    stop: float,
    selected_indices: list[int],
    colors: list[str] | None = None,
) -> plt.Figure:
    """
    Single figure with all selected samples overlaid.
    GU axis on top via twiny().
    colors: optional list of hex colors, one per selected sample (same order as selected_indices).
    """
    has_gu = gu_df is not None and not gu_df.empty and gu_df["GU"].notna().any()
    top = 0.82 if has_gu else 0.92

    fig, ax1 = plt.subplots(figsize=(13, 4.5))
    fig.subplots_adjust(top=top, bottom=0.14, left=0.06, right=0.80)

    for k, idx in enumerate(selected_indices):
        if idx >= len(samples):
            continue
        df = samples[idx]
        color = (colors[k] if colors and k < len(colors) else None) or TRACE_COLORS[idx % len(TRACE_COLORS)]
        ax1.plot(
            df["Time [min]"], df["Flu_scaled"],
            color=color, linewidth=1.6, label=names[idx],
        )

    _setup_axes(ax1, start, stop)

    if selected_indices:
        ax1.legend(
            loc="upper left",
            bbox_to_anchor=(1.01, 1.0),
            borderaxespad=0,
            framealpha=0.9,
            fontsize=10,
        )

    if has_gu:
        _add_gu_axis(ax1, gu_df, start, stop)

    return fig


def build_single_figure(
    df: pd.DataFrame,
    name: str,
    color: str,
    gu_df: pd.DataFrame | None,
    start: float,
    stop: float,
) -> plt.Figure:
    """Single sample figure with GU axis, mimicking HPLC_Viewer.plot()."""
    has_gu = gu_df is not None and not gu_df.empty and gu_df["GU"].notna().any()
    top = 0.80 if has_gu else 0.92

    fig, ax1 = plt.subplots(figsize=(12, 3.5))
    fig.subplots_adjust(top=top, bottom=0.16, left=0.06, right=0.97)

    ax1.plot(df["Time [min]"], df["Flu_scaled"], color=color, linewidth=1.6)
    _setup_axes(ax1, start, stop, title=name)

    if has_gu:
        _add_gu_axis(ax1, gu_df, start, stop)

    return fig


def build_dextran_preview(
    df_dextran: pd.DataFrame,
    peak_idx: np.ndarray,
    gu_df: pd.DataFrame,
    run_time: float,
) -> plt.Figure:
    """
    Show the full dextran chromatogram with automatically detected peaks marked.
    Helps the user verify the peak detection before running sample analysis.
    """

    fig, ax = plt.subplots(figsize=(13, 3.2))
    fig.subplots_adjust(top=0.85, bottom=0.18, left=0.05, right=0.97)

    times = df_dextran["Time [min]"].values
    signal = df_dextran["Flu_scaled"].values

    ax.plot(times, signal, color="#555555", linewidth=1.2, label="Standard dextranu")

    if len(peak_idx) > 0 and len(gu_df) > 0:
        peak_times = gu_df["Time [min]"].values
        peak_heights = np.interp(peak_times, times, signal)
        ax.vlines(peak_times, 0, peak_heights, color="#e74c3c", linewidth=1.0, linestyle="--", alpha=0.7)
        ax.scatter(peak_times, peak_heights, color="#e74c3c", s=40, zorder=5)
        for t, h, gu in zip(peak_times, peak_heights, gu_df["GU"].values):
            ax.annotate(
                f"GU{int(gu)}",
                xy=(t, h),
                xytext=(0, 7),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=8,
                color="#c0392b",
            )

    ax.set_xlim(0, run_time)
    ax.set_yticks([])
    ax.set_xlabel("Time [min]", fontsize=11)
    ax.set_ylabel("Fluorescence", fontsize=11)
    ax.set_title(f"Standard dextranu — wykryto {len(peak_idx)} szczytów", fontsize=12)
    ax.grid(True, axis="x", linestyle="--", alpha=0.2)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_visible(False)
    return fig


def fig_to_png(fig: plt.Figure, dpi: int = 150) -> bytes:
    """Render matplotlib Figure to PNG bytes."""
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=dpi, bbox_inches="tight")
    buf.seek(0)
    data = buf.read()
    plt.close(fig)
    return data
