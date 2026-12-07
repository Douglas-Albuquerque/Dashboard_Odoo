"""Dashboard Helpdesk — tela (Streamlit).

Cálculos e filtros ficam em `dados.py`; visual e gráficos em `graficos.py`.

Dois modos:
- normal: barra lateral com filtros e todas as páginas de gráficos em sequência;
- TV (`?tv=1`): sem barra lateral, letras maiores e uma página de gráficos por
  vez, trocando sozinha a cada ROTACAO_TV_S (a TV não rola a tela).
"""

import html
import os
import time
from datetime import datetime

import streamlit as st

import coleta
import dados
import graficos

LOGO_PATH = os.path.join(dados.BASE_DIR, "logo.png")
INTERVALO_VERIFICACAO_S = 10  # de quanto em quanto tempo procura dados novos
ROTACAO_TV_S = 20  # tempo de cada página de gráficos no modo TV
ALTURA_GRAFICO_TV = 250  # 2 linhas de gráficos + KPIs cabem em 1080p

MODO_TV = st.query_params.get("tv") == "1"

st.set_page_config(
    page_title="Dashboard Helpdesk",
    layout="wide",
    page_icon="📊",
    initial_sidebar_state="collapsed" if MODO_TV else "auto",
)
st.markdown(graficos.CSS_GLOBAL, unsafe_allow_html=True)
if MODO_TV:
    st.markdown(graficos.CSS_TV, unsafe_allow_html=True)


# ===== Dados =====
if not os.path.exists(dados.CSV_PATH):
    st.error("❌ Arquivo de dados ainda não foi gerado. Rode a coleta do Odoo.")
    st.stop()

df = dados.load_data(os.path.getmtime(dados.CSV_PATH))
atualizado_em = datetime.fromtimestamp(os.path.getmtime(dados.CSV_PATH))

min_date = df["Criado em"].min().date()
max_date = df["Criado em"].max().date()

# ===== Sidebar - Filtros =====
# No modo TV a barra lateral fica escondida e os filtros ficam no padrão.
st.sidebar.header("🔍 Filtros")
if st.sidebar.button("🔄 Recarregar Dados", type="primary"):
    st.cache_data.clear()
    st.rerun()

# ===== Atualização a partir do Odoo (coleta manual) =====
ESPERA_INICIO_COLETA_S = 20  # o coletor leva alguns segundos para pegar o lock


def secao_coleta_odoo():
    st.sidebar.caption(
        f"📅 Dados de {atualizado_em:%d/%m/%Y %H:%M}"
        " · coleta automática às 08:00 e 14:30 (seg–sex)"
    )
    recem_disparada = (
        time.time() - st.session_state.get("coleta_disparada_em", 0) < ESPERA_INICIO_COLETA_S
    )
    if coleta.coleta_em_andamento() or recem_disparada:
        st.sidebar.info("⏳ Coletando do Odoo… (cerca de 30 s). A tela atualiza sozinha ao terminar.")
        return

    falta = coleta.segundos_para_liberar()
    liberado_as = datetime.fromtimestamp(time.time() + falta)
    if st.sidebar.button(
        "☁️ Atualizar do Odoo agora",
        width="stretch",
        disabled=falta > 0,
        help=f"Liberado às {liberado_as:%H:%M} (intervalo mínimo entre coletas)" if falta else None,
    ):
        ok, motivo = coleta.disparar_coleta(origem="web")
        if ok:
            st.session_state["coleta_disparada_em"] = time.time()
        else:
            st.session_state["aviso_coleta"] = motivo
        st.rerun()
    if aviso := st.session_state.pop("aviso_coleta", None):
        st.sidebar.warning(aviso)

    resultado = coleta.ultimo_resultado()
    if resultado and not resultado["ok"]:
        # Detalhe técnico fica só no log do servidor
        st.sidebar.error(
            f"A última coleta falhou ({resultado['quando']:%d/%m %H:%M}). "
            "Detalhes em coletor_odoo.log, no servidor."
        )


secao_coleta_odoo()

date_range = st.sidebar.date_input(
    "Período",
    value=dados.periodo_padrao(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
    format="DD/MM/YYYY",
)

filtros_coluna = {
    "Estágio": st.sidebar.multiselect(
        "Estágio", dados.opcoes_filtro(df, "Estágio"), default=[dados.OPCAO_TODOS]
    ),
    "Prioridade": st.sidebar.multiselect(
        "Prioridade", dados.opcoes_filtro(df, "Prioridade"), default=[dados.OPCAO_TODOS]
    ),
    "Usuário Atribuído": st.sidebar.multiselect(
        "Usuário",
        dados.opcoes_filtro(df, "Usuário Atribuído"),
        default=[dados.OPCAO_TODOS],
    ),
}


# ===== Cabeçalho =====
def resumo_filtros():
    """'Período 01/12/2026 – 31/12/2026 · Estágio: X' (só filtros em uso)."""
    partes = []
    if len(date_range) == 2:
        partes.append(f"Período {date_range[0]:%d/%m/%Y} – {date_range[1]:%d/%m/%Y}")
    for coluna, selecionados in filtros_coluna.items():
        if selecionados and dados.OPCAO_TODOS not in selecionados:
            partes.append(f"{coluna}: {', '.join(map(str, selecionados))}")
    return " · ".join(partes)


col_logo, col_titulo = st.columns([1, 8], vertical_alignment="center")
with col_logo:
    st.image(LOGO_PATH, width=130)
with col_titulo:
    st.markdown(
        "<div class='cabecalho-titulo'>Chamados do Helpdesk</div>"
        f"<div class='cabecalho-info'>{html.escape(resumo_filtros())}"
        f" · Dados de {atualizado_em:%d/%m %H:%M}</div>",
        unsafe_allow_html=True,
    )

df_filtered = dados.aplicar_filtros(df, filtros_coluna, periodo=date_range)
if df_filtered.empty:
    st.warning("Nenhum chamado encontrado para os filtros selecionados.")
    st.stop()

# Mesmos filtros, sem o de data: usado SOMENTE na Evolução Mensal (histórico completo)
df_ano_completo = dados.aplicar_filtros(df, filtros_coluna, periodo=None)

# ===== KPIs =====
k = dados.calcular_kpis(df_filtered)
g = graficos  # atalho para os cartões abaixo
cartoes = [
    g.cartao_kpi("Total de chamados", g.fmt_int(k["total"]), "no período"),
    g.cartao_kpi(
        "Em aberto", g.fmt_int(k["em_aberto"]),
        f"{g.fmt_perc(k['perc_em_aberto'])} do total", g.STATUS_ALERTA,
    ),
    g.cartao_kpi(
        "Concluídos", g.fmt_int(k["concluidos"]),
        f"{g.fmt_perc(k['perc_concluidos'])} do total", g.STATUS_BOM,
    ),
    g.cartao_kpi(
        "Cancelados", g.fmt_int(k["cancelados"]),
        f"{g.fmt_perc(k['perc_cancelados'])} do total",
    ),
    g.cartao_kpi(
        "Dentro do SLA", g.fmt_perc(k["perc_dentro_sla"]),
        "dos encerrados com prazo", g.COR_SERIE,
    ),
]
st.markdown(graficos.grade_kpis(cartoes), unsafe_allow_html=True)

# ===== Gráficos =====
# Cada gráfico: id -> (título, subtítulo, função que monta a figura).
# A função recebe a altura (None = automática) e devolve None se não há dados.
df_manutencao = df_filtered[df_filtered["Tarefa"] == dados.TAREFA_MANUTENCAO_REMOTA]
df_concluidos = df_filtered[df_filtered["Estágio"] == dados.ESTAGIO_CONCLUIDO]


def ranking(df_base, coluna, nome, **kwargs):
    contagem = dados.contagem_top(df_base, coluna, nome)

    def montar(altura):
        if contagem.empty:
            return None
        return graficos.grafico_barras(
            contagem, nome, "Quantidade", altura=altura, tv=MODO_TV, **kwargs
        )

    return montar


def horas(altura):
    tabela = dados.horas_por_usuario(df_filtered)
    tabela = tabela[tabela["Horas Totais"] > 0]  # quem não lançou horas não entra
    if tabela.empty:
        return None
    return graficos.grafico_barras(
        tabela, "Usuário", "Horas Totais", formato="%{x:,.1f}", unidade=" h",
        altura=altura, tv=MODO_TV,
    )


def dia_semana(altura):
    tabela = dados.chamados_por_dia_semana(df_filtered).fillna(0)
    return graficos.grafico_barras(
        tabela, "Dia", "Quantidade", horizontal=False, altura=altura, tv=MODO_TV
    )


def evolucao(altura):
    tabela = dados.chamados_por_mes(df_ano_completo)
    if tabela.empty:
        return None
    return graficos.grafico_linha(
        tabela, "Mês/Ano", "Quantidade", altura=altura or 340, tv=MODO_TV
    )


GRAFICOS = {
    "usuarios": ("Chamados por usuário", "Top 10 do período",
                 ranking(df_filtered, "Usuário Atribuído", "Usuário")),
    "horas": ("Horas por usuário", "Horas lançadas, top 10", horas),
    "concluidos": ("Concluídos por usuário", "Top 10 do período",
                   ranking(df_concluidos, "Usuário Atribuído", "Usuário")),
    "dia_semana": ("Chamados por dia da semana", "Abertura no período", dia_semana),
    "contratos": ("Top 10 contratos", "Por marcador do chamado",
                  ranking(df_filtered, "Marcadores", "Contrato")),
    "motivos": ("Top 10 motivos", "Motivo do chamado",
                ranking(df_filtered, "Motivo do Chamado", "Motivo")),
    "manut_usuarios": ("Manutenção remota por usuário", "Top 10 do período",
                       ranking(df_manutencao, "Usuário Atribuído", "Usuário")),
    "manut_contratos": ("Manutenção remota por contrato", "Top 10 do período",
                        ranking(df_manutencao, "Marcadores", "Contrato")),
    "evolucao": ("Evolução mensal", "Histórico completo, sem o filtro de período · o último mês ainda está em andamento",
                 evolucao),
}

# Páginas: título e linhas de gráficos (cada linha com 1 ou 2 gráficos)
PAGINAS = [
    ("Equipe", [["usuarios", "dia_semana"], ["concluidos", "horas"]]),
    ("Contratos e motivos", [["contratos", "motivos"], ["manut_usuarios", "manut_contratos"]]),
    ("Evolução", [["evolucao"]]),
]


ALTURA_PADRAO = 320  # quando nenhum gráfico da linha tem dados


def mostrar_grafico(id_grafico, fig, altura):
    titulo, subtitulo, _ = GRAFICOS[id_grafico]
    with st.container(border=True):
        st.markdown(
            f"<div class='titulo-grafico'>{titulo}</div>"
            f"<div class='subtitulo-grafico'>{subtitulo}</div>",
            unsafe_allow_html=True,
        )
        if fig is None:
            # Mesma altura de um gráfico, para o cartão acompanhar o vizinho
            st.markdown(
                f"<div class='vazio-grafico' style='height: {altura}px;'>"
                "Nenhum chamado neste recorte.</div>",
                unsafe_allow_html=True,
            )
        else:
            st.plotly_chart(
                fig, width="stretch", theme=None, config=graficos.CONFIG_PLOTLY,
                key=f"grafico_{id_grafico}",
            )


def montar_linha(linha, altura=None):
    """Figuras de uma linha, todas com a mesma altura: a fixa ou a do maior.

    Sem altura fixa, cada gráfico é montado na sua altura automática, e a linha
    toda é refeita na maior delas. O menor fica com espaço vazio, mas as barras
    dele não engordam (espessura limitada em graficos.ESPESSURA_MAX_BARRA).
    """
    if altura is None:
        automaticas = [GRAFICOS[i][2](None) for i in linha]
        alturas = [f.layout.height for f in automaticas if f is not None]
        altura = max(alturas, default=ALTURA_PADRAO)
    return [(i, GRAFICOS[i][2](altura)) for i in linha], altura


def mostrar_pagina(linhas, altura=None):
    for linha in linhas:
        altura_linha = altura
        if len(linha) == 1 and altura:
            altura_linha = altura * 2 + 110  # gráfico único ocupa as duas linhas
        figuras, altura_linha = montar_linha(linha, altura_linha)
        for coluna, (id_grafico, fig) in zip(st.columns(len(linha)), figuras):
            with coluna:
                mostrar_grafico(id_grafico, fig, altura_linha)


@st.fragment(run_every=ROTACAO_TV_S)
def carrossel_tv():
    """Modo TV: uma página por vez, trocando a cada ROTACAO_TV_S segundos."""
    indice = (st.session_state.get("pagina_tv", -1) + 1) % len(PAGINAS)
    st.session_state["pagina_tv"] = indice
    titulo, linhas = PAGINAS[indice]
    mostrar_pagina(linhas, altura=ALTURA_GRAFICO_TV)
    pontos = "".join(
        f"<span class='ponto{' ativo' if i == indice else ''}'></span>"
        for i in range(len(PAGINAS))
    )
    st.markdown(
        f"<div class='paginas'>{pontos} &nbsp;{titulo}</div>", unsafe_allow_html=True
    )


if MODO_TV:
    carrossel_tv()
else:
    for titulo, linhas in PAGINAS:
        st.markdown(f"<div class='secao'>{titulo}</div>", unsafe_allow_html=True)
        mostrar_pagina(linhas)

# ===== Exportar =====
st.sidebar.markdown("---")
st.sidebar.header("📥 Exportar Dados")
st.sidebar.download_button(
    label="Download CSV Filtrado",
    data=dados.csv_para_exportar(df_filtered),
    file_name=f'helpdesk_filtrado_{datetime.now().strftime("%Y%m%d")}.csv',
    mime="text/csv",
)
st.sidebar.caption("Modo TV (tela cheia, páginas alternando): adicione `?tv=1` ao endereço.")


# ===== Auto-atualização =====
# Em vez de rodar o script inteiro a cada N segundos, um fragmento leve só confere
# se o CSV mudou ou se a coleta começou/terminou, e aí sim recarrega a tela toda.
def assinatura_dados():
    recem_disparada = (
        time.time() - st.session_state.get("coleta_disparada_em", 0)
        < ESPERA_INICIO_COLETA_S
    )
    return (
        os.path.getmtime(dados.CSV_PATH),
        coleta.coleta_em_andamento() or recem_disparada,
        coleta.segundos_para_liberar() == 0,  # reabilita o botão de coleta
        datetime.now().date(),  # virada do dia: período padrão (mês corrente)
    )


@st.fragment(run_every=INTERVALO_VERIFICACAO_S)
def vigiar_atualizacoes(assinatura_inicial):
    if os.path.exists(dados.CSV_PATH) and assinatura_dados() != assinatura_inicial:
        st.rerun(scope="app")


ROTULO_AUTO = f"🔄 Auto-atualizar (verifica a cada {INTERVALO_VERIFICACAO_S} seg)"
if st.sidebar.checkbox(ROTULO_AUTO, value=True):
    vigiar_atualizacoes(assinatura_dados())
