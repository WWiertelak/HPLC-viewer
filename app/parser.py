"""RAX and XLSX file parsers for HPLC Glyco-Sep Viewer."""

from pathlib import Path
from io import BytesIO

import pandas as pd


def parse_rax(file: str | Path | BytesIO) -> list[int]:
    """
    Extract numeric values from the [Raw Data Points] section of a .RAX file.
    Accepts a file path, file-like object, or Streamlit UploadedFile.
    """
    if hasattr(file, "read"):
        content = file.read()
        if isinstance(content, bytes):
            content = content.decode("utf-8", errors="replace")
        lines = content.splitlines()
    else:
        path = Path(file)
        with path.open("r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

    in_section = False
    values: list[int] = []

    for line in lines:
        stripped = line.strip()
        if stripped == "[Raw Data Points]":
            in_section = True
            continue
        if not in_section:
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            break
        if not stripped:
            continue
        try:
            values.append(int(stripped))
        except ValueError:
            continue

    if not values:
        raise ValueError("Nie znaleziono danych w sekcji [Raw Data Points].")
    return values


def parse_xlsx_sample(file: str | Path | BytesIO) -> pd.DataFrame:
    """
    Read HPLC raw fluorescence data from Excel.
    The raw data section starts at row index 49 and ends 118 rows from end,
    matching the original HPLC_Viewer.load_data() logic.
    """
    bio = _to_bio(file)
    raw = pd.read_excel(bio, header=None)
    flu = raw.iloc[49:-118].reset_index(drop=True)
    return pd.DataFrame({"Flu": pd.to_numeric(flu.iloc[:, 0], errors="coerce")})


def parse_xlsx_dextran(file: str | Path | BytesIO) -> pd.DataFrame:
    """
    Read dextran GU calibration from Excel.
    Expects columns 'Time [min]' (retention time) and 'GU' (Glucose Units).
    Returns DataFrame with those two columns, NaN rows dropped.
    """
    bio = _to_bio(file)
    df = pd.read_excel(bio)

    # Robust column detection: strip whitespace, case-insensitive search
    cols = {str(c).strip(): c for c in df.columns}

    time_col = None
    for k, orig in cols.items():
        if "time" in k.lower():
            time_col = orig
            break

    gu_col = None
    for k, orig in cols.items():
        if k.upper() == "GU":
            gu_col = orig
            break

    if time_col is None or gu_col is None:
        raise ValueError(
            f"Plik standardu dextranu nie zawiera wymaganych kolumn "
            f"'Time [min]' i 'GU'. Znalezione kolumny: {list(df.columns)}"
        )

    return pd.DataFrame({
        "Time [min]": pd.to_numeric(df[time_col], errors="coerce"),
        "GU": pd.to_numeric(df[gu_col], errors="coerce"),
    }).dropna()


def is_rax_filename(filename: str) -> bool:
    return (filename or "").lower().endswith(".rax")


def _to_bio(file: str | Path | BytesIO) -> BytesIO:
    """Ensure we have a fresh BytesIO regardless of input type."""
    if hasattr(file, "read") and callable(file.read):
        data = file.read()
        return BytesIO(data if isinstance(data, bytes) else data.encode())
    if isinstance(file, BytesIO):
        file.seek(0)
        return BytesIO(file.read())
    with open(file, "rb") as f:
        return BytesIO(f.read())
