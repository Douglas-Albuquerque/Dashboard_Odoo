"""Camada visual: cores, CSS, cartões de KPI, formatação e gráficos Plotly.

Paleta escura (azul-marinho da marca). Cores validadas com o validador da skill
dataviz contra a superfície dos cartões (SUPERFICIE): a série azul passa 3:1, e
as cores de status (bom/alerta/crítico) também. Regras seguidas:
- texto nunca usa a cor da série/status; a cor vai numa marca ao lado (faixa, ponto);
- uma série por gráfico, sem legenda (o título diz o que é);
- barras finas com ponta arredondada, rótulo de valor na ponta, grade discreta.
"""

import html

import plotly.graph_objects as go

# ==== Tokens de cor ====
PAGINA = "#0B1A30"  # fundo da página
SUPERFICIE = "#132A4C"  # cartões e gráficos
BORDA = "rgba(255,255,255,0.10)"
TEXTO = "#EEF2F8"
TEXTO_SECUNDARIO = "#A3B3CC"
GRADE = "rgba(255,255,255,0.08)"
EIXO = "rgba(255,255,255,0.22)"

COR_SERIE = "#519CED"  # única série dos gráficos
STATUS_BOM = "#0AAC23"
STATUS_ALERTA = "#FBB315"
STATUS_CRITICO = "#DC3C3D"
STATUS_NEUTRO = "#5B6B88"

# Aspas simples: o Plotly põe isto num atributo style="..." do SVG
FONTE = "'Source Sans', 'Source Sans Pro', 'Source Sans 3', system-ui, sans-serif"
MESES_PT = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

MAX_CARACTERES_ROTULO = 28  # rótulos maiores são cortados com "…" (inteiro no hover)


# ==== Formatação pt-BR ====
def fmt_int(n):
    """16394 -> '16.394'."""
    return f"{int(n):,}".replace(",", ".")


def fmt_dec(x, casas=1):
    """1234.5 -> '1.234,5'."""
    return f"{x:,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def fmt_perc(x):
    return f"{fmt_dec(x)}%"


def fmt_horas(x):
    return "–" if x is None or x != x else f"{fmt_dec(x)} h"  # x != x: NaN


def fmt_mes_ano(periodo):
    """'2026-11' -> 'nov/26'."""
    ano, mes = periodo.split("-")
    return f"{MESES_PT[int(mes) - 1]}/{ano[2:]}"


def encurtar(texto, limite=MAX_CARACTERES_ROTULO):
    texto = str(texto)
    return texto if len(texto) <= limite else texto[: limite - 1].rstrip() + "…"


# ==== CSS ====
CSS_GLOBAL = f"""
<style>
.stApp {{
    background: radial-gradient(ellipse at top, #16335E 0%, {PAGINA} 60%);
}}
/* Cartões de gráfico: st.container(border=True), que no Streamlit 1.65 é um
   stVerticalBlock com borda; o ">" pega só o bloco que contém o título direto */
[data-testid="stVerticalBlock"]:has(> [data-testid="stElementContainer"] .titulo-grafico) {{
    background: {SUPERFICIE};
    border-color: {BORDA} !important;
    border-radius: 12px;
}}
.titulo-grafico {{
    font-size: 1.05rem; font-weight: 600; color: {TEXTO}; margin: 0;
}}
.subtitulo-grafico {{
    font-size: 0.85rem; color: {TEXTO_SECUNDARIO}; margin: 0 0 0.25rem 0;
}}
.vazio-grafico {{
    color: {TEXTO_SECUNDARIO}; display: flex; align-items: center; justify-content: center;
}}

/* Cabeçalho */
.cabecalho-titulo {{ font-size: 1.6rem; font-weight: 700; color: {TEXTO}; margin: 0; }}
.cabecalho-info {{ font-size: 0.95rem; color: {TEXTO_SECUNDARIO}; margin: 0.15rem 0 0 0; }}
.secao {{
    font-size: 0.8rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase;
    color: {TEXTO_SECUNDARIO}; margin: 1.25rem 0 0.25rem 0;
}}

/* Cartões de KPI: grade que se ajusta à largura e mantém a mesma altura */
.kpi-grade {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    gap: 12px;
    margin: 0.5rem 0 0.75rem 0;
}}
.kpi {{
    background: {SUPERFICIE};
    border: 1px solid {BORDA};
    border-top: 4px solid var(--kpi-cor, {STATUS_NEUTRO});
    border-radius: 12px;
    padding: 14px 16px 12px 16px;
    display: flex; flex-direction: column; justify-content: space-between;
    min-width: 0;
}}
.kpi-rotulo {{ font-size: 0.9rem; font-weight: 600; color: {TEXTO_SECUNDARIO}; margin: 0; }}
.kpi-valor {{
    font-size: clamp(1.9rem, 2.6vw, 3.4rem); font-weight: 700; color: {TEXTO};
    line-height: 1.1; margin: 0.35rem 0 0.2rem 0; white-space: nowrap;
}}
.kpi-detalhe {{ font-size: 0.85rem; color: {TEXTO_SECUNDARIO}; margin: 0; }}

/* Indicador de página do modo TV */
.paginas {{ text-align: center; color: {TEXTO_SECUNDARIO}; font-size: 0.9rem; margin-top: 0.25rem; }}
.paginas .ponto {{
    display: inline-block; width: 8px; height: 8px; border-radius: 50%;
    background: {EIXO}; margin: 0 4px; vertical-align: middle;
}}
.paginas .ponto.ativo {{ background: {TEXTO}; }}
</style>
"""

# Modo TV: sem barra lateral nem menus, margens mínimas, letras maiores.
CSS_TV = f"""
<style>
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stHeader"], [data-testid="stToolbar"] {{ display: none !important; }}
.block-container {{ padding: 1rem 1.5rem 0.5rem 1.5rem !important; max-width: 100% !important; }}
.kpi-valor {{ font-size: clamp(2.2rem, 3vw, 4.2rem); }}
.kpi-rotulo {{ font-size: 1.05rem; }}
.kpi-detalhe {{ font-size: 1rem; }}
.titulo-grafico {{ font-size: 1.3rem; }}
.cabecalho-titulo {{ font-size: 2rem; }}
.cabecalho-info {{ font-size: 1.1rem; }}
</style>
"""


# ==== Cartões de KPI ====
def cartao_kpi(rotulo, valor, detalhe=None, cor=STATUS_NEUTRO):
    """HTML de um cartão. `valor`/`detalhe` já formatados; `cor` vai na faixa do topo."""
    detalhe_html = (
        f"<div class='kpi-detalhe'>{html.escape(detalhe)}</div>" if detalhe else ""
    )
    return (
        f"<div class='kpi' style='--kpi-cor: {cor};'>"
        f"<div class='kpi-rotulo'>{html.escape(rotulo)}</div>"
        f"<div class='kpi-valor'>{html.escape(valor)}</div>"
        f"{detalhe_html}</div>"
    )


def grade_kpis(cartoes):
    return f"<div class='kpi-grade'>{''.join(cartoes)}</div>"


# ==== Gráficos ====
CONFIG_PLOTLY = {"displayModeBar": False, "responsive": True}


def aplicar_tema_grafico(fig, tv=False):
    base = 15 if tv else 13
    fig.update_layout(
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(family=FONTE, color=TEXTO_SECUNDARIO, size=base),
        separators=",.",  # decimal com vírgula, milhar com ponto
        showlegend=False,
        hoverlabel=dict(
            bgcolor=PAGINA, bordercolor=BORDA, font=dict(family=FONTE, color=TEXTO)
        ),
        xaxis=dict(gridcolor=GRADE, linecolor=EIXO, zeroline=False, automargin=True),
        yaxis=dict(gridcolor=GRADE, linecolor=EIXO, zeroline=False, automargin=True),
    )
    return fig


ESPESSURA_MAX_BARRA = 26  # px: com poucas categorias a barra não engorda


def _bargap(altura, n):
    """Espaço entre barras horizontais para a espessura não passar do máximo."""
    faixa = max(altura - 16, 1) / max(n, 1)  # altura útil por categoria
    return min(max(1 - ESPESSURA_MAX_BARRA / faixa, 0.3), 0.9)


def grafico_barras(
    df, categoria, valor, horizontal=True, formato="%{x:,.0f}", unidade="",
    altura=None, tv=False,
):
    """Barras de uma série, com o valor na ponta e o tema aplicado.

    horizontal=True (ranking): categoria no eixo Y, maior em cima (df deve vir em
    ordem crescente). Rótulos longos são cortados no eixo; o nome inteiro aparece
    no hover. A escala de valores fica oculta, porque toda barra tem rótulo.
    """
    categorias = df[categoria].astype(str).tolist()
    valores = df[valor].tolist()
    eixo_valor = "x" if horizontal else "y"
    formato = formato.replace("%{x", "%{" + eixo_valor)
    texto_hover = f"<b>%{{customdata}}</b><br>{formato}{unidade}<extra></extra>"

    barra = go.Bar(
        x=valores if horizontal else categorias,
        y=categorias if horizontal else valores,
        orientation="h" if horizontal else "v",
        marker=dict(color=COR_SERIE, cornerradius=4),
        texttemplate=formato + unidade,
        textposition="outside",
        textfont=dict(color=TEXTO, size=15 if tv else 13),
        cliponaxis=False,
        customdata=categorias,
        hovertemplate=texto_hover,
    )
    fig = go.Figure(barra)

    n = max(len(categorias), 1)
    if altura is None:
        altura = max(34 * n + 60, 200) if horizontal else 320
    maximo = max(valores) if valores else 1
    escala = dict(range=[0, maximo * 1.18], showticklabels=False, showgrid=False)
    rotulos = dict(
        tickmode="array",
        tickvals=categorias,
        ticktext=[encurtar(c) for c in categorias],
        showgrid=False,
        ticks="",
        tickfont=dict(color=TEXTO, size=14 if tv else 12),
    )
    fig.update_layout(
        height=altura,
        margin=dict(t=8, b=8, l=8, r=8),
        bargap=_bargap(altura, n) if horizontal else 0.6,
    )
    aplicar_tema_grafico(fig, tv=tv)
    fig.update_xaxes(**(escala if horizontal else rotulos))
    fig.update_yaxes(**(rotulos if horizontal else escala))
    return fig


def grafico_linha(df, x, y, altura=320, tv=False):
    """Linha de uma série ao longo dos meses. Rótulo só no último ponto e no pico."""
    rotulos_x = [fmt_mes_ano(p) for p in df[x]]
    valores = df[y].tolist()
    destaque = set()
    if valores:
        destaque = {len(valores) - 1, valores.index(max(valores))}
    textos = [fmt_int(v) if i in destaque else "" for i, v in enumerate(valores)]

    fig = go.Figure(
        go.Scatter(
            x=rotulos_x,
            y=valores,
            mode="lines+markers+text",
            line=dict(color=COR_SERIE, width=2, shape="linear"),
            marker=dict(color=COR_SERIE, size=8, line=dict(color=SUPERFICIE, width=2)),
            fill="tozeroy",
            fillcolor="rgba(81,156,237,0.10)",
            text=textos,
            textposition="top center",
            textfont=dict(color=TEXTO, size=15 if tv else 13),
            cliponaxis=False,
            hovertemplate="<b>%{x}</b><br>%{y:,.0f} chamados<extra></extra>",
        )
    )
    fig.update_layout(height=altura, margin=dict(t=24, b=8, l=8, r=16))
    aplicar_tema_grafico(fig, tv=tv)
    fig.update_xaxes(showgrid=False, ticks="", tickfont=dict(color=TEXTO_SECUNDARIO))
    fig.update_yaxes(rangemode="tozero", tickformat=",.0f", nticks=5)
    return fig
