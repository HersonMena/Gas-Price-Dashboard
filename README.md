# RECOPE Gas Price Dashboard

An interactive web application built with **Python**, **Streamlit**, and **Plotly** that monitors, analyzes, and visualizes official consumer fuel prices in Costa Rica published by the **Refinadora Costarricense de Petróleo (RECOPE)** and regulated by **ARESEP**.

**NOTE: This project was created to demonstrate how a complete, functional software application can be designed, built, and debugged exclusively using Artificial Intelligence models, without any manual writing or editing of the source code—meaning 100% of the codebase was generated iteratively through AI prompts.**

---

## 📋 Overview

While RECOPE provides public tariff information via REST endpoints and open spreadsheets, raw data lacks immediate visual context for everyday consumers. This dashboard bridges that gap by combining:

1. **Real-Time Current Tariffs:** Live ingestion from RECOPE's public REST API (`https://api.recope.go.cr/ventas/precio/consumidor`) with a 15-minute cache (`@st.cache_data(ttl=900)`).
2. **Complete Historical Series (1994–Present):** Dynamic on-load downloading and parsing of RECOPE's official historical price spreadsheet (`https://docs.google.com/spreadsheets/d/1kdD53LyvRKK01IV4yDcsl-B-PYxq4JqssvQClPJe5oA/edit?usp=sharing`), handling multi-row headers, Spanish date formats (`"12 DE ENERO 1994"`, `"03 DE NOVIEMBRE DEL 2026"`), and tax/margin breakdowns.

---

## ✨ Key Features

* **Real-Time KPI Cards:** Displays current consumer prices per liter in Costa Rican Colones (`₡/L`), effective dates, and net/percentage variations (`Δ₡` and `Δ%`) against the previous tariff adjustment for **Super Gasoline (95 RON)**, **Regular Gasoline (91 RON)**, and **Diesel 50**.
* **Fault-Tolerant HTTP Layer:** Built-in exception handling (`Timeout`, `HTTPError`, `ConnectionError`) and manual cache-refresh controls to ensure smooth operation even during upstream API latency.
* **Interactive Multi-Product Filtering:** Dynamically filter visualizations across all available fuels (*Gasolina Súper*, *Gasolina Regular*, *Diésel 50*, *Queroseno*, *Jet A-1*, and *Av-Gas*).
* **Unrestricted Historical Date Range:** Filter from the earliest digital record (`12/01/1994`) up to the latest official resolution, with quick-select presets (*All History*, *Last 10 Years*, *Last 5 Years*, *Last 12 Months*) and custom calendar pickers.
* **Tank Fill-Up Impact Calculator:** Estimate exact refuel costs (by tank capacity in liters) or liters received (by fixed budget in `₡`), comparing today's tariff against the prior adjustment.
* **CSV Data Export:** Download filtered historical datasets in UTF-8 CSV format with a single click.

---

## 📊 Analytical Visualizations (Plotly)

The dashboard includes five interactive charts tailored for consumer decision-making:

| # | Visualization | Consumer Question Answered |
| :--- | :--- | :--- |
| **1** | **Multi-Series Historical Line Chart** | *What has the long-term price trend been, and are we currently at a peak or valley?* |
| **2** | **Grouped Bar Chart (Current vs. Previous)** | *How does today's price per liter compare directly against the previous ARESEP resolution?* |
| **3** | **Diverging Net Variation Bar Chart (`₡/L` & `%`)** | *Which fuel increased or decreased the most in the latest adjustment?* |
| **4** | **Stacked Tariff Structure Breakdown** | *What fraction of the final pump price goes to base plant cost, the Single Fuel Tax (Ley 8114), and retail/freight margins?* |
| **5** | **Super vs. Regular Price Gap Area Chart** | *What is the real price spread per liter between 95-octane and 91-octane gasoline over time?* |

---

## 🏗️ Project Architecture

```text
├── app.py                              # Main application
├── requirements.txt                    # Core dependencies
├── requirements-test.txt               # Tests dependencies
├── pytest.ini                          # Tests config file
├── README.md                           # Project documentation
└── tests/
    ├── __init__.py
    ├── conftest.py                     # Shared fixtures
    ├── test_unit_parsers_unittest.py   # Unit tests (unittest) for data parsing, transformations & calculations
    ├── test_integration_pytest.py      # Integration tests & code coverage checks (pytest)
    └── test_e2e_streamlit.py           # End-to-end UI tests using Playwright & Chromium
```

### Data Pipeline
* **Ingestion Layer (`requests` + `openpyxl`):** Fetches JSON payloads from RECOPE's consumer price endpoint and streams the `.xlsx` historical workbook directly into memory (`io.BytesIO`) on startup.
* **Transformation Layer (`pandas` + `numpy`):** Normalizes fuel names, parses localized Spanish date strings and Excel serial dates, converts decimal separators, and melts wide-format spreadsheet columns into a tidy analytical schema (`fecha`, `producto`, `precio_sin_impuesto`, `impuesto_unico`, `margen_comercializacion`, `precio_total`).
* **Presentation Layer (`streamlit` + `plotly`):** Renders responsive KPI metrics, sidebar controls, interactive range sliders, and downloadable data tables.

---

## 🚀 Installation & Local Setup

### Prerequisites
* **Python 3.10+** (Standard Windows, macOS, or Linux installation)

### Step-by-Step Guide

1. **Clone the repository:**
   ```bash
   git clone https://github.com/HersonMena/Gas-Price-Dashboard.git
   cd Gas-Price-Dashboard
   ```

2. **Create and activate a virtual environment:**
   * **Windows (PowerShell):**
     ```powershell
     py -m venv venv
     .\venv\Scripts\Activate.ps1
     ```
   * **macOS / Linux:**
     ```bash
     python3 -m venv venv
     source venv/bin/activate
     ```

3. **Install dependencies:**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. **Run the application:**
   ```bash
   streamlit run app.py
   ```
   The dashboard will open automatically in your default browser at `http://localhost:8501`.

---

## 🧪 Automated Testing & Quality Assurance

The repository includes a multi-layered automated test suite under `tests/` covering **unit tests** (`unittest`), **integration tests with coverage reporting** (`pytest` + `pytest-cov`), and **end-to-end UI tests** (`pytest` + `playwright`).

### Running the Test Suite

1. **Activate your existing virtual environment:**
   * **Windows (PowerShell):**
     ```powershell
     .\venv\Scripts\Activate.ps1
     ```
   * **macOS / Linux:**
     ```bash
     source venv/bin/activate
     ```

2. **Install testing libraries and the Chromium browser for Playwright:**
   ```bash
   pip install -r requirements-test.txt
   playwright install chromium
   ```

3. **Run unit tests (`unittest`):**
   ```bash
   python -m unittest discover -s tests -p "test_unit_*.py" -v
   ```

4. **Run unit & integration tests with coverage report (`pytest`):**
   ```bash
   pytest tests/test_integration_pytest.py -v --cov=app --cov-report=term-missing
   ```

5. **Run end-to-end UI tests (`Playwright`):**
   ```bash
   pytest tests/test_e2e_streamlit.py -v --browser chromium
   ```

---

## 🔗 Data Sources

* **Current Consumer Prices API:** [RECOPE Public Sales API](https://api.recope.go.cr/ventas/precio/consumidor)
* **Historical Prices Dataset (1994–Present):** [RECOPE Open Historical Tariff Spreadsheet](https://docs.google.com/spreadsheets/d/1kdD53LyvRKK01IV4yDcsl-B-PYxq4JqssvQClPJe5oA/edit?usp=sharing)
* **Regulatory Authority:** [Autoridad Reguladora de los Servicios Públicos (ARESEP)](https://aresep.go.cr/)

---

## 📄 License

This project is open-source and available under the **MIT License**.