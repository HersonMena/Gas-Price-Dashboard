import csv
import io
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import pytest
from playwright.sync_api import Page, expect

STREAMLIT_PORT = 8501
STREAMLIT_URL = f"http://localhost:{STREAMLIT_PORT}"


def _esperar_servidor_listo(url: str, timeout: int = 45) -> None:
    """Sondea el endpoint interno de salud de Streamlit hasta que esté operativo."""
    health_url = f"{url}/_stcore/health"
    inicio = time.time()
    while time.time() - inicio < timeout:
        try:
            with urllib.request.urlopen(health_url, timeout=2) as resp:
                if resp.status == 200:
                    return
        except (urllib.error.URLError, ConnectionResetError, TimeoutError):
            time.sleep(0.5)
    raise RuntimeError(f"El servidor Streamlit no inició en {url} tras {timeout}s.")


@pytest.fixture(scope="session", autouse=True)
def servidor_streamlit():
    """Inicia Streamlit en segundo plano para toda la sesión E2E y lo detiene al cerrar."""
    proceso = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "streamlit",
            "run",
            "app.py",
            "--server.port",
            str(STREAMLIT_PORT),
            "--server.headless",
            "true",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        _esperar_servidor_listo(STREAMLIT_URL, timeout=45)
        yield STREAMLIT_URL
    finally:
        proceso.terminate()
        try:
            proceso.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proceso.kill()


@pytest.fixture
def pagina_app(page: Page, servidor_streamlit: str) -> Page:
    """Abre la aplicación y espera a que desaparezcan los spinners iniciales."""
    page.goto(servidor_streamlit, wait_until="networkidle")
    expect(
        page.get_by_role("heading", name=re.compile("Monitor de Precios de Combustibles"))
    ).to_be_visible(timeout=30000)
    # Esperar a que finalice la carga de datos y aparezca la sección KPI principal
    expect(
        page.get_by_role("heading", name=re.compile("Precios Vigentes por Litro"))
    ).to_be_visible(timeout=45000)
    return page


@pytest.mark.e2e
def test_renderizado_3_tarjetas_kpi_principales(pagina_app: Page):
    """Valida que las 3 tarjetas KPI principales (Súper, Regular, Diésel 50) se muestren."""
    area_principal = pagina_app.locator('[data-testid="stAppViewContainer"]')

    for combustible in ["Gasolina Súper", "Gasolina Regular", "Diésel 50"]:
        tarjeta = area_principal.locator('[data-testid="stMetric"]').filter(
            has_text=combustible
        ).first
        expect(tarjeta).to_be_visible()
        # Verifica formato monetario en colones por litro (₡XXX.XX / L)
        expect(tarjeta).to_contain_text(re.compile(r"₡[\d,]+\.\d{2}\s*/\s*L"))


@pytest.mark.e2e
def test_5_graficos_plotly_son_visibles(pagina_app: Page):
    """Valida que los 5 contenedores de gráficos interactivos Plotly se rendericen."""
    graficos = pagina_app.locator('[data-testid="stPlotlyChart"]')
    expect(graficos).to_have_count(5, timeout=20000)

    for idx in range(5):
        grafico = graficos.nth(idx)
        grafico.scroll_into_view_if_needed()
        expect(grafico).to_be_visible()
        # Confirmar que Plotly inyectó el lienzo SVG principal
        expect(grafico.locator("svg.main-svg").first).to_be_visible()


@pytest.mark.e2e
def test_calculadora_llenado_actualiza_costo_al_cambiar_litros(pagina_app: Page):
    """Valida que al cambiar los litros en la barra lateral, el costo total se recalcule."""
    sidebar = pagina_app.locator('[data-testid="stSidebar"]')

    # Obtener el precio vigente por litro de Gasolina Súper desde la tarjeta KPI principal
    tarjeta_super = (
        pagina_app.locator('[data-testid="stAppViewContainer"] [data-testid="stMetric"]')
        .filter(has_text="Gasolina Súper")
        .first
    )
    texto_kpi = tarjeta_super.inner_text()
    match_precio = re.search(r"₡([\d,]+\.\d{2})\s*/\s*L", texto_kpi)
    assert match_precio is not None, f"No se pudo extraer precio de KPI: {texto_kpi}"
    precio_litro = float(match_precio.group(1).replace(",", ""))

    # Localizar input numérico de "Litros a cargar:" y actualizar a 60 litros
    input_litros = sidebar.get_by_label("Litros a cargar:")
    expect(input_litros).to_be_visible()
    input_litros.fill("60")
    input_litros.press("Enter")

    # Verificar que la métrica de la calculadora se actualice con el nuevo monto exacto
    metrica_calc = sidebar.locator('[data-testid="stMetric"]').filter(
        has_text="Costo llenar 60 L hoy"
    )
    expect(metrica_calc).to_be_visible(timeout=10000)

    costo_esperado = f"₡{60 * precio_litro:,.2f}"
    expect(metrica_calc).to_contain_text(costo_esperado)


@pytest.mark.e2e
def test_boton_descarga_csv_genera_archivo_valido(pagina_app: Page):
    """Valida que el botón de descarga CSV exporte un archivo válido con encabezados y filas."""
    sidebar = pagina_app.locator('[data-testid="stSidebar"]')
    boton_csv = sidebar.get_by_role("button", name=re.compile(r"Descargar CSV"))
    boton_csv.scroll_into_view_if_needed()
    expect(boton_csv).to_be_visible()

    with pagina_app.expect_download(timeout=20000) as download_info:
        boton_csv.click()

    descarga = download_info.value
    assert descarga.suggested_filename.startswith("historico_recope_")
    assert descarga.suggested_filename.endswith(".csv")

    ruta_temporal = descarga.path()
    assert ruta_temporal is not None

    with open(ruta_temporal, mode="r", encoding="utf-8-sig") as f:
        contenido = f.read()

    lector = list(csv.reader(io.StringIO(contenido)))
    assert len(lector) > 1, "El archivo CSV descargado no contiene filas de datos."

    encabezados = lector[0]
    columnas_esperadas = {
        "fecha",
        "producto",
        "precio_sin_impuesto",
        "impuesto_unico",
        "margen_comercializacion",
        "precio_total",
    }
    assert columnas_esperadas.issubset(set(encabezados))