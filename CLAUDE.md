# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Visão geral

Dashboard em **Streamlit** (Python) com KPIs de chamados de helpdesk exportados do **Odoo** (`helpdesk.ticket.csv`). É exibido em tela/TV de forma contínua (auto-refresh). Código, UI, nomes de colunas e comentários estão em português — mantenha esse padrão.

## Comandos

```bash
# Ambiente virtual do projeto: env/ (ignorado pelo git)
source env/bin/activate
pip install -r requirements-dev.txt   # requirements.txt (streamlit, pandas, numpy, plotly) + pytest

streamlit run dashboard_helpdesk.py

python -m pytest                                   # todos os testes (tests/)
python -m pytest tests/test_dados.py -k sla        # um teste específico
```

O `pyproject.toml` só configura o pytest (`pythonpath = ["."]`). Não há linter nem build. O código segue o estilo do Black (linha de 88 colunas).

Para validar a tela sem navegador, use `streamlit.testing.v1.AppTest`. Dois cuidados:
- Com o auto-refresh ligado (padrão), `at.run()` entra em loop e estoura o timeout. Rode uma cópia temporária com o checkbox em `value=False`, salva na raiz do repo para que `__file__` resolva o CSV e o logo.
- O `AppTest`, ao contrário do `streamlit run`, não põe a pasta do script no `sys.path`, então é preciso `PYTHONPATH=.` para importar `dados`/`graficos`.

```bash
sed 's/seg)", value=True)/seg)", value=False)/' dashboard_helpdesk.py > _apptest_tmp.py
PYTHONPATH=. python -c "from streamlit.testing.v1 import AppTest; at=AppTest.from_file('_apptest_tmp.py', default_timeout=120); at.run(); print(list(at.exception), len(at.get('plotly_chart')))"
rm _apptest_tmp.py
```

## Arquitetura

Três módulos, em camadas. Só `dashboard_helpdesk.py` desenha tela:

- **`dados.py`** — regras de negócio, sem layout:
  - `load_data(mtime)` (`@st.cache_data`) lê `helpdesk.ticket.csv` da pasta do módulo (`CSV_PATH`) e chama `preparar_dados()`. A data de modificação do arquivo entra na chave do cache, então o CSV só é reprocessado quando muda em disco; o botão "Recarregar Dados" limpa o cache.
  - `preparar_dados()` cria `Tempo Resolução (horas)` via `horas_uteis_entre()` (horas úteis seg–sex, 08h–17h, sem feriados, entre `Criado em` e `Última Atualização de Estágio`), `Mês/Ano`/`Mês`/`Ano` e `Cumpriu SLA` ∈ {`Sim`, `Não`, `Sem SLA`} via `status_sla()`.
  - `periodo_padrao()` define o período inicial: o mês corrente, limitado ao intervalo do CSV.
  - `aplicar_filtros(df, {coluna: selecionados}, periodo)` trata a opção `"Todos"`; `calcular_kpis()` devolve um dict com os KPIs; `contagem_top()`, `horas_por_usuario()` etc. preparam os DataFrames dos gráficos.
- **`graficos.py`** — visual: constantes `COR_*`, `CSS_GLOBAL`, `cartao_kpi()` (HTML dos cartões, não `st.metric`), `aplicar_tema_grafico()`, `grafico_barras()` (horizontal ou vertical, com rótulos e tema) e `grafico_linha()`. Todo gráfico novo deve passar por `aplicar_tema_grafico()`, o que essas funções já fazem.
- **`dashboard_helpdesk.py`** — tela Streamlit, executada de cima para baixo a cada rerun: sidebar de filtros → KPIs → linhas de gráficos em `st.columns(2)` → exportação CSV → auto-refresh.

Fluxo que exige atenção:
- **Dois DataFrames filtrados:** `df_filtered` (todos os filtros) alimenta KPIs e gráficos; `df_ano_completo` usa os mesmos `filtros_coluna` com `periodo=None` e só serve à "Evolução Mensal" (histórico completo). Filtro novo entra no dict `filtros_coluna` para valer nos dois.
- **Auto-refresh:** o checkbox (ligado por padrão) faz `time.sleep(TIME_SLEEP)` (10 s) + `st.rerun()`. Precisa continuar sendo o último bloco do script, porque nada abaixo dele seria renderizado.

## Pontos de atenção

- Valores de estágio são literais em maiúsculas: `"CONCLUÍDO"`, `"CANCELADO"`; qualquer outro estágio conta como "Em Aberto". Gráficos de manutenção filtram `Tarefa == "MANUTENÇÃO REMOTA"`. `Marcadores` representa o contrato.
- Use `width="stretch"` em `st.plotly_chart`; `use_container_width` está descontinuado na versão instalada do Streamlit.
- `horas_uteis_entre` roda por linha via `df.apply` (lento). Por isso fica em `preparar_dados()`, chamada só pela função com cache.
- `helpdesk.ticket.csv` é atualizado externamente (exportação do Odoo) e está no `.gitignore`. Colunas: `Número do Chamado`, `Título`, `Tarefa`, `Usuário Atribuído`, `Projeto`, `Estágio`, `Prioridade`, `Criado em`, `Última Atualização de Estágio`, `SLA Deadline`, `Horas Planejadas`, `Horas Totais`, `Horas Restantes`, `Atrasos`, `Motivo do Chamado`, `Marcadores`; datas em `YYYY-MM-DD HH:MM:SS`.
