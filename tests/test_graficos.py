import pandas as pd

import graficos


def test_formatacao_pt_br():
    assert graficos.fmt_int(16394) == "16.394"
    assert graficos.fmt_dec(1234.56) == "1.234,6"
    assert graficos.fmt_perc(53.66) == "53,7%"
    assert graficos.fmt_horas(1.5) == "1,5 h"
    assert graficos.fmt_horas(float("nan")) == "–"
    assert graficos.fmt_mes_ano("2026-11") == "nov/26"


def test_encurtar():
    assert graficos.encurtar("curto") == "curto"
    longo = "CONTRATO DE MANUTENÇÃO MUITO LONGO DEMAIS"
    assert graficos.encurtar(longo, 20) == "CONTRATO DE MANUTEN…"


def test_cartao_kpi_escapa_html():
    html = graficos.cartao_kpi("<b>x</b>", "1", "<script>")
    assert "<b>x</b>" not in html and "&lt;script&gt;" in html


def test_barras_nomes_repetidos_apos_corte_continuam_separados():
    # Dois nomes que ficam iguais depois de cortados não podem virar uma barra só
    df = pd.DataFrame(
        {"Contrato": ["PREFEITURA MUNICIPAL DE CIDADE A", "PREFEITURA MUNICIPAL DE CIDADE B"],
         "Quantidade": [3, 5]}
    )
    fig = graficos.grafico_barras(df, "Contrato", "Quantidade")
    assert list(fig.data[0].y) == df["Contrato"].tolist()
    assert len(set(fig.layout.yaxis.ticktext)) == 1  # rótulo cortado igual, barras distintas


def test_barra_unica_nao_engorda():
    df = pd.DataFrame({"Usuário": ["Ana"], "Quantidade": [3]})
    fig = graficos.grafico_barras(df, "Usuário", "Quantidade", altura=250)
    espessura = (250 - 16) * (1 - fig.layout.bargap)
    assert espessura <= graficos.ESPESSURA_MAX_BARRA + 0.5
