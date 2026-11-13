# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Visão geral

Dashboard em **Streamlit** (Python) com KPIs de chamados de helpdesk exportados do **Odoo** (`helpdesk.ticket.csv`). É exibido em tela/TV de forma contínua (auto-refresh). Código, UI, nomes de colunas e comentários estão em português — mantenha esse padrão.

## Comandos

```bash
# Ambiente virtual do projeto: env/ (ignorado pelo git)
source env/bin/activate
pip install -r requirements.txt   # streamlit, pandas, numpy, plotly (sem versões fixadas)

streamlit run dashboard_helpdesk.py
```

Não há testes, linter ou build configurados. O código parece formatado com Black (linha de 88 colunas).

Para validar o script sem navegador, use `streamlit.testing.v1.AppTest`. Com o auto-refresh ligado (padrão), `at.run()` entra em loop e estoura o timeout. Rode antes uma cópia temporária com o checkbox em `value=False`, salva na raiz do repo para que `__file__` resolva o CSV e o logo:

```bash
sed 's/seg)", value=True)/seg)", value=False)/' dashboard_helpdesk.py > _apptest_tmp.py
python -c "from streamlit.testing.v1 import AppTest; at=AppTest.from_file('_apptest_tmp.py', default_timeout=120); at.run(); print(list(at.exception), len(at.get('plotly_chart')))"
rm _apptest_tmp.py
```

## Arquitetura

Tudo está em um único script, `dashboard_helpdesk.py`, executado de cima para baixo pelo Streamlit a cada rerun:

1. **CSS global e constantes de cor** (`COR_*`) no topo; `aplicar_tema_grafico()` aplica o tema azul escuro a toda figura Plotly — use-a em qualquer gráfico novo.
2. **`load_data(mtime)`** (`@st.cache_data`) lê `helpdesk.ticket.csv` do mesmo diretório do script (`CSV_PATH`/`LOGO_PATH` derivados de `__file__`). A data de modificação do arquivo entra na chave do cache, então o CSV só é reprocessado quando muda em disco; "Recarregar Dados" força a limpeza do cache. Colunas derivadas:
   - `Tempo Resolução (horas)` via `horas_uteis_entre()` — horas úteis seg–sex, 08h–17h (sem feriados), entre `Criado em` e `Última Atualização de Estágio`.
   - `Mês/Ano`, `Mês`, `Ano`.
   - `Cumpriu SLA` ∈ {`Sim`, `Não`, `Sem SLA`} comparando `Última Atualização de Estágio` com `SLA Deadline`.
3. **Filtros na sidebar** (período, estágio, prioridade, usuário). O período padrão é o **mês corrente**, limitado ao intervalo de datas do CSV. Multiselects usam a opção sentinela `"Todos"`.
4. **Dois DataFrames filtrados**:
   - `df_filtered` — todos os filtros; alimenta KPIs e quase todos os gráficos.
   - `df_ano_completo` — mesmos filtros **exceto o de data**; usado só no gráfico "Evolução Mensal" (histórico completo). Ao adicionar um filtro novo, aplique-o nos dois.
5. **KPIs** renderizados como HTML via `st.markdown(..., unsafe_allow_html=True)` (não `st.metric`), depois linhas de gráficos em `st.columns(2)`.
6. **Exportação CSV** na sidebar e, por último, o **auto-refresh**: checkbox (ligado por padrão) faz `time.sleep(TIME_SLEEP)` (10 s) + `st.rerun()`. Ele precisa continuar sendo o último bloco do script, porque nada abaixo dele seria renderizado.

## Pontos de atenção

- Valores de estágio são literais em maiúsculas: `"CONCLUÍDO"`, `"CANCELADO"`; qualquer outro estágio conta como "Em Aberto". Gráficos de manutenção filtram `Tarefa == "MANUTENÇÃO REMOTA"`. `Marcadores` representa o contrato.
- Use `width="stretch"` em `st.plotly_chart`; `use_container_width` está descontinuado na versão instalada do Streamlit.
- `horas_uteis_entre` roda por linha via `df.apply` (lento). Por isso ela fica dentro da função com cache.
- `helpdesk.ticket.csv` é atualizado externamente (exportação do Odoo) e está no `.gitignore`. Colunas: `Número do Chamado`, `Título`, `Tarefa`, `Usuário Atribuído`, `Projeto`, `Estágio`, `Prioridade`, `Criado em`, `Última Atualização de Estágio`, `SLA Deadline`, `Horas Planejadas`, `Horas Totais`, `Horas Restantes`, `Atrasos`, `Motivo do Chamado`, `Marcadores`; datas em `YYYY-MM-DD HH:MM:SS`.
