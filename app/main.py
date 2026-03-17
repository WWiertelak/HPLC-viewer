"""HPLC Glyco-Sep Viewer — Streamlit frontend."""

from io import BytesIO

import pandas as pd
import streamlit as st

from parser import parse_rax, parse_xlsx_sample, parse_xlsx_dextran, is_rax_filename
from processor import rax_to_dataframe, clean_and_scale, build_gu_calibration
from ai_sorting import is_ai_available, group_and_sort_sample_names
from plotter import (
    TRACE_COLORS,
    build_overlay_figure,
    build_single_figure,
    build_dextran_preview,
    fig_to_png,
)


st.set_page_config(
    page_title="HPLC Glyco-Sep Viewer",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
section[data-testid="stSidebar"] { background: #f8f9fa; }
div[data-testid="stDownloadButton"] button {
    background: #1a3a5c; color: white;
    border-radius: 6px; border: none; width: 100%; padding: 0.45rem 1rem;
}
div[data-testid="stDownloadButton"] button:hover { background: #2c5282; }
/* Kompaktowa tabela próbek */
div[data-testid="stHorizontalBlock"] > div { padding-top: 0.1rem; padding-bottom: 0.1rem; }
.stCompact .stCheckbox label, .stCompact .stTextInput label { min-height: 1.2rem; }
section[data-testid="stExpander"] div[data-testid="stHorizontalBlock"] { align-items: center; }
section[data-testid="stExpander"] .stCaption { margin-bottom: 0; padding-top: 0; }
</style>
""", unsafe_allow_html=True)


def file_ext(f) -> str:
    return (getattr(f, "name", "") or "").lower().rsplit(".", 1)[-1]


def read_bytes(f) -> bytes:
    raw = f.read()
    return raw if isinstance(raw, bytes) else raw.encode()


def load_sample(f, run_time: float) -> pd.DataFrame:
    bio = BytesIO(read_bytes(f))
    if file_ext(f) == "rax":
        return rax_to_dataframe(parse_rax(bio), run_time)
    return parse_xlsx_sample(bio)


# ─── SIDEBAR ─────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## HPLC Glyco-Sep Viewer")
    st.divider()

    st.markdown("**Standard dextranu**")
    dextran_file = st.file_uploader(
        "Wgraj standard GU (.RAX lub .xlsx)",
        type=["xlsx", "xls", "rax"],
        key="dextran",
    )

    # Peak-detection controls (only for RAX dextran)
    dextran_is_rax = dextran_file is not None and is_rax_filename(dextran_file.name)
    if dextran_is_rax:
        st.markdown("**Parametry wykrywania szczytów**")
        skip_first_peaks = st.number_input(
            "Pomiń pierwsze N szczytów (zanieczyszczenia)",
            min_value=0, max_value=5, value=1,
            help="Pierwszy(e) wykryty(e) szczyty to zanieczyszczenia — pomiń je i przypisz GU od 1 do następnego.",
        )
        start_gu = st.number_input(
            "Pierwszy wykryty szczyt = GU", min_value=1, max_value=30, value=1,
            help="GU wartość przypisana do pierwszego szczytu (po pominięciu zanieczyszczeń)",
        )
        min_dist_min = st.slider(
            "Min. odstęp między szczytami [min]",
            min_value=0.3, max_value=5.0, value=0.8, step=0.1,
            help="Zwiększ jeśli wykrywa za dużo, zmniejsz jeśli za mało",
        )
        min_prom = st.slider(
            "Min. prominence szczytu [% zakresu]",
            min_value=0.5, max_value=20.0, value=1.5, step=0.5,
            help="Jak bardzo szczyt musi wystawać ponad otoczenie. "
                 "Zmniejsz by łapać małe szczyty, zwiększ by odfiltrować szum.",
        )
        max_search = st.number_input(
            "Max czas poszukiwania szczytów [min]",
            min_value=1.0, max_value=300.0, value=30.0, step=0.5,
            help="Zatrzymaj wykrywanie po tym czasie. "
                 "Ustaw na ≥ czas ostatniego szczytu GU.",
        )
    else:
        skip_first_peaks = 0
        start_gu = 1
        min_dist_min = 0.8
        min_prom = 1.5
        max_search = None

    st.divider()
    st.markdown("**Parametry analizy**")
    run_time = st.number_input("Czas analizy [min]", 1.0, 300.0, 40.0, 0.5)
    c1, c2 = st.columns(2)
    with c1:
        start = st.number_input("Start [min]", 0.0, run_time, 10.0, 0.5)
    with c2:
        stop = st.number_input("Stop [min]", 0.0, run_time, 30.0, 0.5)
    if start >= stop:
        st.error("Start ≥ Stop")

    st.divider()
    st.caption("Formaty: .RAX · .xlsx")


# ─── HEADER ──────────────────────────────────────────────────────────────────
st.title("HPLC Glyco-Sep Viewer")
st.divider()

# ─── DEXTRAN STANDARD ────────────────────────────────────────────────────────
gu_df: pd.DataFrame | None = None

if dextran_file is not None and start < stop:
    try:
        dextran_file.seek(0)
        raw_dex = read_bytes(dextran_file)

        if dextran_is_rax:
            # ── RAX dextran: auto-detect peaks ────────────────────────────
            values_dex = parse_rax(BytesIO(raw_dex))
            df_dex_full = rax_to_dataframe(values_dex, run_time)
            df_dex_scaled = clean_and_scale(df_dex_full, 0, run_time, run_time)

            gu_df_full, peak_idx = build_gu_calibration(
                df_dex_full,
                start_gu=int(start_gu),
                min_distance_minutes=float(min_dist_min),
                min_prominence_frac=float(min_prom) / 100.0,
                max_search_minutes=float(max_search) if max_search else None,
                skip_first_n_peaks=int(skip_first_peaks),
            )

            if gu_df_full.empty:
                st.warning("Nie wykryto żadnych szczytów dextranu. Zmień parametry wykrywania.")
            else:
                st.sidebar.success(f"Wykryto {len(peak_idx)} szczytów dextranu (GU {int(gu_df_full['GU'].min())}–{int(gu_df_full['GU'].max())})")

                # Show dextran preview
                st.markdown("### Podgląd standardu dextranu")
                prev_fig = build_dextran_preview(df_dex_scaled, peak_idx, gu_df_full, run_time)
                st.pyplot(prev_fig, clear_figure=True)

                # Filter GU calibration to analysis range
                gu_df = gu_df_full[
                    (gu_df_full["Time [min]"] >= start) &
                    (gu_df_full["Time [min]"] <= stop)
                ].reset_index(drop=True)

                if gu_df.empty:
                    st.info(
                        f"Brak szczytów GU w zakresie {start}–{stop} min. "
                        f"Szczyty wykryte w zakresie "
                        f"{gu_df_full['Time [min]'].min():.1f}–{gu_df_full['Time [min]'].max():.1f} min."
                    )
                    gu_df = None
                else:
                    st.success(
                        f"Kalibracja GU w zakresie analizy: "
                        f"GU {int(gu_df['GU'].min())}–{int(gu_df['GU'].max())} "
                        f"({len(gu_df)} punktów)"
                    )

        else:
            # ── Excel dextran: read Time [min] + GU columns ───────────────
            gu_df_full = parse_xlsx_dextran(BytesIO(raw_dex))
            gu_df = gu_df_full[
                (gu_df_full["Time [min]"] >= start) &
                (gu_df_full["Time [min]"] <= stop)
            ].reset_index(drop=True)
            st.sidebar.success(f"Standard GU: {len(gu_df_full)} punktów")
            if gu_df.empty:
                st.info(f"Brak punktów GU w zakresie {start}–{stop} min.")
                gu_df = None
            else:
                st.success(
                    f"Standard GU wczytany — {len(gu_df)} punktów w zakresie · "
                    f"GU {int(gu_df['GU'].min())}–{int(gu_df['GU'].max())}"
                )

    except Exception as e:
        st.sidebar.error(f"Błąd standardu: {e}")
        st.exception(e)
        gu_df = None

else:
    st.info("Brak standardu dextranu — oś GU nie będzie wyświetlana. Wgraj plik w panelu bocznym.")

# ─── SAMPLE UPLOAD ───────────────────────────────────────────────────────────
st.markdown("### Pliki próbek")
sample_files = st.file_uploader(
    "Wgraj pliki .RAX lub .xlsx",
    type=["rax", "xlsx", "xls"],
    accept_multiple_files=True,
    key="samples",
)

if not sample_files or start >= stop:
    if not sample_files:
        st.write("Wgraj pliki próbek powyżej, aby rozpocząć analizę.")
    st.stop()

# ─── LOAD SAMPLES ────────────────────────────────────────────────────────────
raw_dfs: list[pd.DataFrame | None] = []
for uf in sample_files:
    try:
        uf.seek(0)
        df = load_sample(uf, run_time)
        df = clean_and_scale(df, start, stop, run_time)
        raw_dfs.append(df)
    except Exception as e:
        st.error(f"Błąd: {getattr(uf, 'name', '?')} — {e}")
        raw_dfs.append(None)

# ─── SAMPLE SELECTION ────────────────────────────────────────────────────────
st.markdown("### Próbki")

# Lista bazowych nazw po indeksie oryginalnego pliku
base_names_by_index: list[str] = []
for i, uf in enumerate(sample_files):
    fname = getattr(uf, "name", f"Próbka {i+1}") or f"Próbka {i+1}"
    base_names_by_index.append(fname.rsplit(".", 1)[0] if "." in fname else fname)

file_signature = "||".join(base_names_by_index)
if st.session_state.get("ai_sort_file_signature") != file_signature:
    st.session_state["ai_sort_file_signature"] = file_signature
    st.session_state["ai_sort_order_indices"] = list(range(len(base_names_by_index)))
    st.session_state["ai_sort_group_by_index"] = {}
    st.session_state["ai_sort_last_error"] = ""
    st.session_state["ai_sort_used"] = False

if is_ai_available():
    if st.button("AI: pogrupuj i posortuj nazwy"):
        ai_result = group_and_sort_sample_names(base_names_by_index)
        ordered_names = ai_result.get("global_order", base_names_by_index)
        groups = ai_result.get("groups", [])

        # Zamiana kolejności nazw na kolejność indeksów (obsługa duplikatów nazw)
        queue_by_name: dict[str, list[int]] = {}
        for idx, name in enumerate(base_names_by_index):
            queue_by_name.setdefault(name, []).append(idx)

        ordered_indices: list[int] = []
        for name in ordered_names:
            idx_queue = queue_by_name.get(name, [])
            if idx_queue:
                ordered_indices.append(idx_queue.pop(0))

        # Fallback dla brakujących elementów
        remaining = [idx for idx_list in queue_by_name.values() for idx in idx_list]
        ordered_indices.extend(remaining)
        if len(ordered_indices) != len(base_names_by_index):
            ordered_indices = list(range(len(base_names_by_index)))

        # Mapowanie grupy na indeks próbki
        group_by_index: dict[int, str] = {}
        queue_by_name_for_groups: dict[str, list[int]] = {}
        for idx, name in enumerate(base_names_by_index):
            queue_by_name_for_groups.setdefault(name, []).append(idx)

        for group in groups:
            group_name = str(group.get("group_name", "")).strip()
            items = group.get("items", [])
            if not group_name or not isinstance(items, list):
                continue
            for item in items:
                idx_queue = queue_by_name_for_groups.get(str(item), [])
                if idx_queue:
                    sample_idx = idx_queue.pop(0)
                    group_by_index[sample_idx] = group_name

        st.session_state["ai_sort_order_indices"] = ordered_indices
        st.session_state["ai_sort_group_by_index"] = group_by_index
        st.session_state["ai_sort_last_error"] = str(ai_result.get("error", "")).strip()
        st.session_state["ai_sort_used"] = bool(ai_result.get("used_ai", False))
        st.rerun()
else:
    st.caption("AI sorting niedostępne (brak OPENAI_API_KEY).")

if st.session_state.get("ai_sort_used"):
    st.caption("Użyto AI do grupowania i sortowania nazw próbek.")
elif st.session_state.get("ai_sort_last_error"):
    st.warning(f"AI sorting fallback: {st.session_state['ai_sort_last_error']}")

order_indices = st.session_state.get(
    "ai_sort_order_indices",
    list(range(len(base_names_by_index))),
)
group_by_index = st.session_state.get("ai_sort_group_by_index", {})
sample_items = [(i, base_names_by_index[i]) for i in order_indices if 0 <= i < len(base_names_by_index)]

# Inicjalizacja stanu (checkbox, domyślny kolor)
for i, base in sample_items:
    if f"sel_{i}" not in st.session_state:
        st.session_state[f"sel_{i}"] = True
    if f"color_{i}" not in st.session_state:
        st.session_state[f"color_{i}"] = TRACE_COLORS[i % len(TRACE_COLORS)]
    if f"name_{i}" not in st.session_state:
        st.session_state[f"name_{i}"] = base

# Przyciski i podsumowanie
b1, b2, b3 = st.columns([1, 1, 4])
with b1:
    if st.button("Zaznacz wszystkie"):
        for i, _ in sample_items:
            st.session_state[f"sel_{i}"] = True
        st.rerun()
with b2:
    if st.button("Odznacz wszystkie"):
        for i, _ in sample_items:
            st.session_state[f"sel_{i}"] = False
        st.rerun()
with b3:
    n_sel = sum(1 for i, _ in sample_items if st.session_state.get(f"sel_{i}", True))
    st.caption(f"Zaznaczonych: **{n_sel}** / {len(sample_items)}")

# Zwarta tabelka próbek (jedna linia na próbkę)
with st.expander("Zarządzaj próbkami (nazwa, kolor, widoczność)", expanded=(len(sample_items) <= 8)):
    # Nagłówek tabeli
    h1, h2, h3, h4, h5 = st.columns([0.5, 0.45, 2.8, 0.9, 1.2])
    with h1:
        st.caption("**Pokaż**")
    with h2:
        st.caption("**Lp.**")
    with h3:
        st.caption("**Nazwa**")
    with h4:
        st.caption("**Kolor**")
    with h5:
        st.caption("**Grupa AI**")
    for lp, (i, base) in enumerate(sample_items, start=1):
        c1, c2, c3, c4, c5 = st.columns([0.5, 0.45, 2.8, 0.9, 1.2])
        with c1:
            st.checkbox("Pokaż", key=f"sel_{i}", label_visibility="collapsed")
        with c2:
            st.caption(f"{lp}")
        with c3:
            st.text_input("Nazwa", key=f"name_{i}", label_visibility="collapsed", placeholder=base)
        with c4:
            st.color_picker("Kolor", key=f"color_{i}", label_visibility="collapsed")
        with c5:
            st.caption(group_by_index.get(i, ""))

sample_names_by_index = [
    st.session_state.get(f"name_{i}", base_names_by_index[i]) or base_names_by_index[i]
    for i in range(len(base_names_by_index))
]
sample_selected_by_index = [
    st.session_state.get(f"sel_{i}", True)
    for i in range(len(base_names_by_index))
]

# Build filtered lists in display order (AI sort order), drop failed loads
valid = [
    (i, raw_dfs[i], sample_names_by_index[i], sample_selected_by_index[i])
    for i in order_indices
    if i < len(raw_dfs) and raw_dfs[i] is not None
]
valid_dfs    = [df  for _, df, _, _ in valid]
valid_names  = [n   for _, _, n, _ in valid]
valid_sel    = [s   for _, _, _, s in valid]
orig_indices = [oi  for oi, _, _, _ in valid]

selected_indices = [j for j, s in enumerate(valid_sel) if s]

if not selected_indices:
    st.warning("Zaznacz co najmniej jedną próbkę.")
    st.stop()

# Kolory dla zaznaczonych próbek (w kolejności overlay)
overlay_colors = [
    st.session_state.get(f"color_{orig_indices[j]}", TRACE_COLORS[orig_indices[j] % len(TRACE_COLORS)])
    for j in selected_indices
]

# ─── OVERLAY CHART ───────────────────────────────────────────────────────────
st.divider()
st.markdown("### Chromatogram — nałożone próbki")

overlay_fig = build_overlay_figure(valid_dfs, valid_names, gu_df, start, stop, selected_indices, colors=overlay_colors)
st.pyplot(overlay_fig, clear_figure=True)

# Rebuild for PNG (pyplot consumes the figure)
overlay_fig2 = build_overlay_figure(valid_dfs, valid_names, gu_df, start, stop, selected_indices, colors=overlay_colors)
st.download_button(
    "⬇ Pobierz wykres (PNG)",
    data=fig_to_png(overlay_fig2, dpi=180),
    file_name="hplc_overlay.png",
    mime="image/png",
)

# ─── INDIVIDUAL CHARTS ───────────────────────────────────────────────────────
st.divider()
st.markdown("### Wykresy pojedyncze")

for k, j in enumerate(selected_indices):
    color = overlay_colors[k] if k < len(overlay_colors) else TRACE_COLORS[orig_indices[j] % len(TRACE_COLORS)]
    sfig = build_single_figure(valid_dfs[j], valid_names[j], color, gu_df, start, stop)
    st.pyplot(sfig, clear_figure=True)

    sfig2 = build_single_figure(valid_dfs[j], valid_names[j], color, gu_df, start, stop)
    st.download_button(
        f"⬇ Pobierz PNG — {valid_names[j]}",
        data=fig_to_png(sfig2, dpi=180),
        file_name=f"hplc_{valid_names[j].replace(' ', '_')}.png",
        mime="image/png",
        key=f"dl_{j}",
    )

# ─── CSV EXPORT ──────────────────────────────────────────────────────────────
st.divider()
st.markdown("### Eksport danych")

parts = []
for j in selected_indices:
    out = valid_dfs[j][["Time [min]", "Flu_scaled"]].copy()
    out.insert(0, "sample", valid_names[j])
    parts.append(out)
csv_bytes = pd.concat(parts, ignore_index=True).to_csv(index=False).encode("utf-8")
st.download_button(
    "⬇ Pobierz dane (CSV)",
    data=csv_bytes,
    file_name="hplc_data.csv",
    mime="text/csv",
)

st.divider()
st.caption("HPLC Glyco-Sep Viewer")
