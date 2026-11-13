"""Camada visual: cores, CSS, cartões de KPI e construção dos gráficos Plotly."""

import plotly.express as px

# 1F3F6E ; #5B6B88 ; #1F4070 ; #ACB4BF ; #122440
# ==== CORES PERSONALIZÁVEIS ====
COR_TEXTO_KPI = "#000"
COR_BARRAS = "#fff"
COR_BARRAS_HORAS = "#fff"
COR_PERCENTUAL_CONCLUIDOS = "#04875B"
COR_PERCENTUAL_CANCELADOS = "#ef4444"
COR_PERCENTUAL_EM_ABERTO = "#7f7d26"
TAMANHO_PERCENTUAL = "16px"
COR_FUNDO_KPI = "#fff"
COR_FUNDO_GRAFICO = "#1F4070"
COR_GRADE_GRAFICO = "#334155"

MARGEM_PADRAO = dict(t=80, b=50, l=50, r=50)

# background-image: radial-gradient(circle at center, #284A88 0%, #1F3F6E 50% ,#122440 100%);
CSS_GLOBAL = f"""
    <style>
    .stApp {{
        background-image: radial-gradient(circle at center, #3F6FB5 0%, #1F3F6E 50%, #122440 100%);
    }}

    .stMetric {{
        background-color: #fff;
        padding: 20px;
        border-radius: 10px;
        box-shadow: 2px 2px 5px rgba(0,0,0,0.1);
    }}
    .stMetric label {{
        font-size: 18px !important;
        font-weight: 600 !important;
        color: {COR_TEXTO_KPI} !important;
    }}

    .stMetric [data-testid="stMetricValue"] {{
        font-size: 70px !important;
        font-weight: 700 !important;
        color: {COR_TEXTO_KPI} !important;
    }}

    .stMetric [data-testid="stMetricDelta"] {{
        font-size: 24px !important;
        font-weight: 600 !important;
        color: {COR_TEXTO_KPI} !important;
    }}
    </style>
    """


def cartao_kpi(titulo, valor, percentual=None, cor_percentual=None):
    """HTML de um cartão de KPI. `valor` já formatado como texto."""
    complemento = ""
    if percentual is not None:
        complemento = (
            f"<span style='font-size: {TAMANHO_PERCENTUAL}; color: {cor_percentual};'>"
            f"({percentual:.1f}%)</span>"
        )
    return f"""
        <div style='background-color: {COR_FUNDO_KPI}; padding: 20px; border-radius: 10px; box-shadow: 2px 2px 5px rgba(0,0,0,0.1);'>
            <p style='font-size: 18px; font-weight: 600; color: {COR_TEXTO_KPI}; margin: 0;'>{titulo}</p>
            <h1 style='margin: 10px 0 0 0; font-size: 65px; font-weight: 700; color: {COR_TEXTO_KPI};'>
                {valor} {complemento}
            </h1>
        </div>
        """


def aplicar_tema_grafico(fig):
    fig.update_layout(
        plot_bgcolor=COR_FUNDO_GRAFICO,
        paper_bgcolor=COR_FUNDO_GRAFICO,
        font=dict(color="#ffffff"),
        title_font=dict(color="#ffffff", size=18),
        xaxis=dict(gridcolor=COR_GRADE_GRAFICO, color="#ffffff"),
        yaxis=dict(gridcolor=COR_GRADE_GRAFICO, color="#ffffff"),
    )
    return fig


def grafico_barras(
    df,
    categoria,
    valor,
    horizontal=True,
    cor=COR_BARRAS,
    formato_texto="%{text}",
    altura=None,
    titulo_eixo_x=None,
    titulo_eixo_y=None,
    margem=MARGEM_PADRAO,
    bargap=None,
):
    """Barras com rótulo de valor, já com o tema do dashboard aplicado.

    horizontal=True: categoria no eixo Y; False: categoria no eixo X, com folga
    de 15% no topo para o rótulo não ser cortado.
    """
    eixos = dict(x=valor, y=categoria, orientation="h") if horizontal else dict(x=categoria, y=valor)
    extras = {"height": altura} if altura else {}
    fig = px.bar(df, title=" ", text=valor, **eixos, **extras)

    fig.update_traces(
        marker_color=cor,
        texttemplate=formato_texto,
        textposition="outside",
        textfont=dict(size=14, color="white"),
    )

    layout = {}
    if margem is not None:
        layout["margin"] = margem
    if bargap is not None:
        layout["bargap"] = bargap
    if titulo_eixo_x:
        layout["xaxis_title"] = titulo_eixo_x
    if titulo_eixo_y:
        layout["yaxis_title"] = titulo_eixo_y
    if not horizontal and len(df):
        layout["yaxis"] = dict(range=[0, df[valor].max() * 1.15])
    fig.update_layout(**layout)

    return aplicar_tema_grafico(fig)


def grafico_linha(df, x, y, titulo_eixo_x=None, titulo_eixo_y=None):
    fig = px.line(df, x=x, y=y, markers=True, title=" ", text=y)
    fig.update_traces(
        line_color=COR_BARRAS,
        marker=dict(color=COR_BARRAS, size=8),
        textposition="top center",
        textfont=dict(size=12, color="white"),
    )
    fig.update_layout(xaxis_title=titulo_eixo_x, yaxis_title=titulo_eixo_y)
    return aplicar_tema_grafico(fig)
