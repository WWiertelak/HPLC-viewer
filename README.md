# HPLC Glyco-Sep Viewer

HPLC Glyco-Sep Viewer loads HPLC (High Performance Liquid Chromatography) fluorescence data from Glyco-Sep column runs, calibrates retention times against a dextran standard in glucose units (GU), and plots and exports the samples.

The experiment behind the example data is described in [Wiertelak et al. (2022)](https://doi.org/10.1016/j.bbrc.2022.10.019).

![Single-sample chromatogram with a GU axis on top](screenshot.png)

*The sample chart is drawn from the example data in `data/`: fluorescence against time in minutes, with the dextran GU values on the top axis.*

## Features

- Upload one dextran standard (GU calibration) and any number of sample files (`.RAX` or `.xlsx`).
- Detect dextran peaks automatically from a `.RAX` standard and assign GU values, or read GU values from an `.xlsx` standard.
- Set the run time and the analysis window (Start/Stop, in minutes).
- Rename samples, pick their colours, and show or hide them.
- View an overlay chart of the selected samples and one chart per sample, each with the GU axis.
- Download each chart as PNG, and the selected samples' scaled data as one CSV file.
- Optionally group and sort sample names with an OpenAI model (see [Optional AI sorting](#optional-ai-sorting)).

The web interface labels are in Polish.

## Requirements

- **Docker route:** [Docker](https://docs.docker.com/get-docker/) with Docker Compose.
- **Local route:** Python 3.11 (the Docker image's version; the local route was checked on Python 3.13) and the packages in `requirements.txt`: Streamlit, pandas, NumPy, Matplotlib, openpyxl, the OpenAI SDK and python-dotenv.
- An OpenAI API key is optional and only needed for the AI sorting button.

## Installation and running

### Option 1: Docker

1. Clone the repository and enter it:

   ```bash
   git clone https://github.com/WWiertelak/HPLC-viewer.git
   cd HPLC-viewer
   ```

2. Create the `.env` file. Docker Compose requires it to exist, even if you do not use AI sorting:

   ```bash
   cp .env.example .env
   ```

   To enable AI sorting, edit `.env` and set `OPENAI_API_KEY=` to your key.

3. Build and start the app:

   ```bash
   docker compose up --build
   ```

4. Open <http://localhost:8501> in a browser.

To stop, press `Ctrl+C`, then run `docker compose down`.

### Option 2: Local Python

1. Clone the repository and enter it:

   ```bash
   git clone https://github.com/WWiertelak/HPLC-viewer.git
   cd HPLC-viewer
   ```

2. Install the dependencies (a virtual environment is recommended):

   ```bash
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. Optional: create `.env` in the repository root, as in step 2 of the Docker route, if you want AI sorting.

4. Start the app from the `app` folder:

   ```bash
   cd app
   streamlit run main.py
   ```

5. Open <http://localhost:8501> in a browser.

## Example: running on the included data

The `data/` folder contains an example standard and an example sample:

- `data/Dextran_standard.xlsx`: dextran standard, columns `Time [min]` and `GU` (16 rows).
- `data/data_test.xlsx`: one sample with raw fluorescence values.

With the app running:

1. In the sidebar, under **Standard dextranu**, upload `data/Dextran_standard.xlsx`. The app reports the GU values in the analysis window, for example "Standard GU wczytany — 11 punktów w zakresie · GU 6–16" (in Polish).
2. Under **Pliki próbek**, upload `data/data_test.xlsx`.
3. Keep the defaults, or set them explicitly: **Czas analizy** 40 min, **Start** 10 min, **Stop** 30 min. Start must be lower than Stop.

The page then shows the overlay chart of the selected samples, one chart per sample, and the CSV export. The sample chart above is this run.

The same data can be used from Python, as in `test.py`. Run it from the `data` folder:

```bash
cd data
python ../test.py
```

It loads the sample for a 40-minute run, keeps 10 to 30 minutes, scales the fluorescence, and plots it with the dextran GU axis. The library plot for this example is below.

![Output of HPLC_Viewer.plot() for the example data](Result_plot.png)

## Input file formats

### Samples

- **`.RAX`:** the file's `[Raw Data Points]` section, one integer fluorescence value per line. The reader stops at the next `[section]` header. The time axis is evenly spaced from 0 to the run time you enter.
- **`.xlsx`:** the first column of the sheet, without the first 49 rows and the last 118 rows, is taken as fluorescence values. The time axis is evenly spaced from 0 to the run time you enter.

### Dextran standard

- **`.xlsx`:** a sheet with a column whose name contains `time` (read as retention time in minutes) and a column named `GU`. Rows with empty values are dropped. Each row is one standard point: the app plots its GU label at that retention time.
- **`.RAX`:** the same `[Raw Data Points]` format as samples. The app detects the standard's peaks and assigns GU values to them. The sidebar controls:
  - **Pomiń pierwsze N szczytów** (skip first N peaks, default 1): the first peaks are treated as contamination and skipped.
  - **Pierwszy wykryty szczyt = GU** (default 1): GU value given to the first retained peak. The rest get consecutive GU values.
  - **Min. odstęp między szczytami** (minimum peak spacing, default 0.8 min), **Min. prominence szczytu** (minimum prominence, default 1.5 % of the signal range), and **Max czas poszukiwania szczytów** (search limit, default 30 min).

  A preview of the standard, with detected peaks marked and labelled, appears before the sample charts. Check it, and adjust the parameters if the peaks are wrong.

## What you can do

- Set the run time, Start and Stop, and see the window's GU range.
- Select or deselect samples (**Zaznacz wszystkie** / **Odznacz wszystkie**), rename them, and change their colour in the **Zarządzaj próbkami** panel.
- Download the overlay chart as PNG, or each sample's chart as PNG, at 180 dpi.
- Download the scaled data of the selected samples as one CSV file with the columns `sample`, `Time [min]` and `Flu_scaled`.
- Use the Python class `HPLC_Viewer` (in `HPLC_Viewer.py`) in scripts. Its methods are `load_data(raw_data, run_time_minutes)`, `clean_data(start, stop)`, `load_GU(GU)`, `scale()` and `plot()`. `test.py` calls them in this order, and `plot()` needs the earlier steps first. `load_GU` takes a DataFrame with `Time [min]` and `GU` columns. `plot()` opens a Matplotlib window and does not save a file.

## Optional AI sorting

- The button **AI: pogrupuj i posortuj nazwy** (AI: group and sort names) appears only when `OPENAI_API_KEY` is set.
- It sends the current sample names to the OpenAI API (default model `gpt-4.1-mini`, changeable with `OPENAI_MODEL`). The model returns groups and a sort order for the list. Only the names are sent, not the data.
- If the key is missing or the API call fails, the app keeps the original order and shows a message. The rest of the app works without AI.

## Known limitations

- **Fixed positions in `.xlsx` samples:** the reader takes rows 50 to the 118th row from the end of the first column, as in the instrument export this tool was built for. Other layouts produce wrong data without an error.
- **Run time is typed in, not read from the file:** the time axis is spaced evenly over the run time you enter, so it must match the method used.
- **`.xls` is not supported in practice:** the upload accepts `.xls`, but `xlrd` (needed by pandas to read it) is not in `requirements.txt`. Save files as `.xlsx`.
- **GU calibration depends on peak detection:** for `.RAX` standards, GU values are assigned to detected peaks in order. Wrong detection gives a wrong calibration. Check the standard preview.
- **No calibration fit:** GU values are shown at the standard's retention times. The app does not fit a calibration curve or convert sample times to GU values.
- **No peak analysis for samples:** the app does not detect peaks in samples, integrate areas or report retention times.
- **No `.RAX` example in the repository:** the `.RAX` reader follows the format described above, but the repository's examples are `.xlsx` files.
- **No access control:** the app has no login, so anyone who can reach its port can use it. The Docker setup serves on all network interfaces at port 8501; run it only on networks you trust.
- **Library output:** `HPLC_Viewer.plot()` needs `clean_data` and `load_GU` to be called first, and it only shows the plot.

## License

This repository has no license file, so no license is granted by default. Ask the author before reusing the code.
