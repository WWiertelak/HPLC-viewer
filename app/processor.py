"""Data processing: RAX to DataFrame, cleaning, scaling, peak detection."""

from __future__ import annotations

import numpy as np
import pandas as pd


def rax_to_dataframe(values: list[int], run_time_minutes: float) -> pd.DataFrame:
    """Convert raw integer signal list to time-indexed fluorescence DataFrame."""
    n = len(values)
    if n == 0:
        return pd.DataFrame(columns=["Time [min]", "Flu"])
    return pd.DataFrame({
        "Time [min]": np.linspace(0, run_time_minutes, num=n),
        "Flu": np.array(values, dtype=float),
    })


def clean_and_scale(
    df: pd.DataFrame,
    start: float,
    stop: float,
    run_time_minutes: float | None = None,
) -> pd.DataFrame:
    """
    Filter to [start, stop] and min-max scale 'Flu' to [0, 1].
    Adds 'Flu_scaled' column.
    """
    out = df.copy()
    if "Time [min]" not in out.columns and run_time_minutes is not None:
        n = len(out)
        out["Time [min]"] = np.linspace(0, run_time_minutes, num=n)
    out = out[(out["Time [min]"] >= start) & (out["Time [min]"] <= stop)].copy()
    flu = out["Flu"]
    fmin, fmax = flu.min(), flu.max()
    out["Flu_scaled"] = (flu - fmin) / (fmax - fmin) if fmax > fmin else 0.0
    return out.reset_index(drop=True)


# ─── Peak detection ──────────────────────────────────────────────────────────

def _moving_average(arr: np.ndarray, window: int) -> np.ndarray:
    if window < 2:
        return arr.copy()
    kernel = np.ones(window) / window
    return np.convolve(arr, kernel, mode="same")


def _prominence(smooth: np.ndarray, peak: int, search_radius: int) -> float:
    """
    Prominence of a peak = its height above the highest valley between it
    and the nearest higher peak (approximated by a local search window).
    """
    left  = max(0, peak - search_radius)
    right = min(len(smooth) - 1, peak + search_radius)
    left_min  = float(smooth[left:peak].min())  if peak > left  else smooth[peak]
    right_min = float(smooth[peak+1:right+1].min()) if peak+1 <= right else smooth[peak]
    # Prominence uses the HIGHER of the two valleys (conservative)
    base = max(left_min, right_min)
    return float(smooth[peak]) - base


def detect_peaks(
    signal: np.ndarray,
    min_distance_pts: int = 150,
    min_prominence_frac: float = 0.015,
    smooth_window: int | None = None,
) -> np.ndarray:
    """
    Detect local maxima using prominence (local standout) rather than global height.

    Prominence measures how much a peak stands above its surrounding valleys.
    This correctly detects small late-eluting peaks even when early peaks are
    much taller, and rejects broad baseline noise.

    Parameters
    ----------
    signal              : raw fluorescence values
    min_distance_pts    : minimum separation between peaks in data points
    min_prominence_frac : minimum prominence as fraction of signal range
    smooth_window       : smoothing window; None = auto (signal_len // 300)
    """
    sig = signal.astype(float)
    n = len(sig)
    if n < 5:
        return np.array([], dtype=int)

    w = smooth_window if smooth_window is not None else max(5, n // 300)
    smooth = _moving_average(sig, w)

    sig_range = smooth.max() - smooth.min()
    if sig_range == 0:
        return np.array([], dtype=int)

    min_prom = min_prominence_frac * sig_range

    # Step 1: find all local maxima (strictly higher than immediate neighbours)
    candidates: list[int] = []
    for i in range(1, n - 1):
        if smooth[i] > smooth[i - 1] and smooth[i] >= smooth[i + 1]:
            candidates.append(i)

    if not candidates:
        return np.array([], dtype=int)

    # Step 2: filter by prominence (each peak must stand out from local valleys)
    prom_radius = min_distance_pts * 4
    kept = [c for c in candidates if _prominence(smooth, c, prom_radius) >= min_prom]

    if not kept:
        return np.array([], dtype=int)

    # Step 3: non-maximum suppression — greedily keep tallest within min_distance
    kept_sorted = sorted(kept, key=lambda i: smooth[i], reverse=True)
    selected: list[int] = []
    for idx in kept_sorted:
        if not any(abs(idx - s) < min_distance_pts for s in selected):
            selected.append(idx)
    selected.sort()
    return np.array(selected, dtype=int)


def build_gu_calibration(
    df: pd.DataFrame,
    start_gu: int = 1,
    min_distance_minutes: float = 0.8,
    min_prominence_frac: float = 0.015,
    max_search_minutes: float | None = None,
    skip_first_n_peaks: int = 0,
) -> tuple[pd.DataFrame, np.ndarray]:
    """
    Detect dextran ladder peaks and assign GU values.

    Parameters
    ----------
    df                   : DataFrame with 'Time [min]' and 'Flu'
    start_gu             : GU value of the first *retained* peak (default 1)
    min_distance_minutes : minimum peak separation in minutes
    min_prominence_frac  : prominence threshold as fraction of signal range
    max_search_minutes   : stop looking for peaks after this time (default = end of df)
    skip_first_n_peaks   : ignore first N detected peaks (e.g. 1 = contamination), then assign GU from start_gu

    Returns
    -------
    gu_df    : DataFrame with 'Time [min]' and 'GU'
    peak_idx : array of data-point indices (in df after time-limiting) of detected peaks
    """
    if df.empty:
        return pd.DataFrame(columns=["Time [min]", "GU"]), np.array([], dtype=int)

    # Optionally limit search window
    if max_search_minutes is not None:
        df_search = df[df["Time [min]"] <= max_search_minutes].copy()
    else:
        df_search = df

    if df_search.empty:
        return pd.DataFrame(columns=["Time [min]", "GU"]), np.array([], dtype=int)

    signal = df_search["Flu"].values
    times  = df_search["Time [min]"].values
    n = len(signal)

    total_time = times[-1] - times[0] if n > 1 else 1.0
    pts_per_min = n / total_time if total_time > 0 else 1.0
    min_dist_pts = max(20, int(min_distance_minutes * pts_per_min))

    peak_idx = detect_peaks(
        signal,
        min_distance_pts=min_dist_pts,
        min_prominence_frac=min_prominence_frac,
    )

    if len(peak_idx) == 0:
        return pd.DataFrame(columns=["Time [min]", "GU"]), np.array([], dtype=int)

    # Skip first N peaks (e.g. contamination); assign GU from start_gu to the rest
    if skip_first_n_peaks > 0:
        peak_idx = peak_idx[skip_first_n_peaks:]
    if len(peak_idx) == 0:
        return pd.DataFrame(columns=["Time [min]", "GU"]), np.array([], dtype=int)

    peak_times = times[peak_idx]
    gu_values  = np.arange(start_gu, start_gu + len(peak_idx), dtype=float)

    gu_df = pd.DataFrame({"Time [min]": peak_times, "GU": gu_values})

    # Map peak indices back into the original (full) df for visualisation.
    # df_search is a filtered view; its integer positions in df start at `row_offset`.
    if max_search_minutes is not None:
        row_offset = int((df["Time [min]"] <= max_search_minutes).sum() - len(df_search))
        # Simpler: find how many rows of df precede df_search
        row_offset = int(np.searchsorted(df["Time [min]"].values, df_search["Time [min]"].values[0]))
    else:
        row_offset = 0
    abs_peak_idx = (peak_idx + row_offset).astype(int)

    return gu_df, abs_peak_idx
