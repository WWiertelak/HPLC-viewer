# HPLC Glyco-Sep Viewer

Program do ładowania i wizualizacji danych z eksperymentów HPLC (High Performance Liquid Chromatography) z kolumną Glyco-Sep. Przykładowy eksperyment opisano w [Wiertelak et al. (2022)](https://doi.org/10.1016/j.bbrc.2022.10.019).

## Aplikacja webowa (Streamlit) w Dockerze

Aplikacja umożliwia wgrywanie standardu dextranu oraz wielu plików próbek w formatach **.RAX** i **.xlsx**, nakładanie wykresów, zmianę nazw próbek oraz eksport wykresów (PNG) i danych (CSV).

### Uruchomienie w Dockerze

**Wymagania:** [Docker](https://docs.docker.com/get-docker/) i [Docker Compose](https://docs.docker.com/compose/install/).

Opcjonalnie (funkcje AI): skopiuj `.env.example` do `.env` i ustaw klucz:

```bash
cp .env.example .env
# edytuj .env i ustaw OPENAI_API_KEY=...
```

W katalogu repozytorium:

```bash
docker compose up --build
```

Aplikacja będzie dostępna pod adresem: **http://localhost:8501**

Aby zatrzymać: `Ctrl+C`, a następnie `docker compose down`.

### Uruchomienie lokalne (bez Dockera)

```bash
pip install -r requirements.txt
cp .env.example .env  # opcjonalnie: dla funkcji AI
cd app && streamlit run main.py
```

Otwórz w przeglądarce: **http://localhost:8501**

### Obsługiwane formaty

- **.RAX** — sekcja `[Raw Data Points]` z wartościami liczbowymi (jedna liczba na linię).
- **.xlsx** — pliki Excel: dla próbek używane są wiersze z surowymi danymi fluorescencji (zgodnie z oryginalnym widokiem); dla standardu dextranu oczekiwane kolumny z czasem retencji i wartościami GU.

### Funkcje aplikacji

- **Panel boczny:** wgranie standardu dextranu, czas analizy [min], zakres czasu (Start/Stop), przełącznik „Nakładaj wykresy”.
- **Główny obszar:** wielokrotne wgrywanie plików próbek, pola do zmiany nazw próbek, inteligentne grupowanie/sortowanie nazw (AI), interaktywny wykres (Plotly), eksport PNG i CSV.

### Inteligentne sortowanie nazw próbek (AI)

- Funkcja jest aktywna tylko, gdy ustawisz `OPENAI_API_KEY` w `.env`.
- W sekcji **Próbki** kliknij przycisk **AI: pogrupuj i posortuj nazwy**.
- Aplikacja:
  - wysyła aktualne nazwy próbek do modelu OpenAI,
  - grupuje podobne próbki (np. genotyp/warunek/powtórzenie),
  - ustawia kolejność listy próbek pod wygodniejsze zaznaczanie.
- Jeśli klucz API nie jest ustawiony, pojawia się informacja, a aplikacja działa w pełni w trybie manualnym.
- Jeśli API zwróci błąd (np. timeout/limit), aplikacja automatycznie przechodzi na bezpieczny fallback (oryginalna kolejność nazw).

### Szybki test ręczny AI sortowania

1. **Bez klucza API:** usuń/zakomentuj `OPENAI_API_KEY` w `.env` i uruchom aplikację — przycisk AI nie powinien działać, aplikacja ma działać normalnie.
2. **Z kluczem API:** ustaw `OPENAI_API_KEY`, wgraj pliki o „brudnych” nazwach (np. różne separatory, `powt 1/2/3`, `WT`, `A2KO`) i kliknij przycisk AI — kolejność i grupy powinny zostać uporządkowane.
3. **Fallback błędu API:** zasymuluj błąd (np. błędny klucz) — aplikacja nie powinna się wywrócić; ma pozostać oryginalna kolejność próbek.

---

## Użycie biblioteki (HPLC_Viewer)

Do skryptów można nadal importować klasę `HPLC_Viewer` z pliku `HPLC_Viewer.py`.

### Wymagania

- pandas  
- numpy  
- matplotlib  

### Instalacja

Sklonuj repozytorium i zaimportuj klasę:

```python
from HPLC_Viewer import HPLC_Viewer
```

### Inicjalizacja

```python
my_hplc_viewer = HPLC_Viewer("My HPLC Model")
```

### Ładowanie danych

- **raw_data:** DataFrame z surowymi danymi HPLC  
- **run_time_minutes:** całkowity czas separacji [min]

```python
my_hplc_viewer.load_data(raw_data, run_time_minutes)
```

### Czyszczenie danych (zakres czasu)

```python
my_hplc_viewer.clean_data(start, stop)
```

### Skalowanie (min-max fluorescencji)

```python
my_hplc_viewer.scale()
```

### Standard dextranu (GU)

```python
my_hplc_viewer.load_GU(GU)  # DataFrame z kolumnami Time [min] i GU
```

### Wykres

```python
my_hplc_viewer.plot()
```

![Test Plot](https://github.com/WWiertelak/HPLC-viewer/blob/main/Result_plot.png)
