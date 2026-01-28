# Dashboard Odoo 📊

Aplicação em **Streamlit** para monitorar e analisar chamados de helpdesk a partir de um arquivo `helpdesk.ticket.csv`, com filtros dinâmicos e KPIs em tempo real. [web:37][web:39]

## Funcionalidades

- Filtros por período, estágio, prioridade e usuário atribuído. [web:41]  
- KPIs de:
  - Total de chamados
  - Em aberto, concluídos e cancelados (com percentuais)
  - Percentual de chamados encerrados dentro do SLA
- Cálculo de tempo de resolução em **horas úteis** (seg–sex, 08h–17h).
- Gráficos interativos (Plotly) de:
  - Chamados por usuário
  - Top 10 contratos (marcadores)
  - Horas totais por usuário
  - Ranking de concluídos por usuário
  - Top 10 motivos de chamados
  - Chamados por dia da semana
  - Usuários e contratos de “Manutenção Remota”
  - Evolução mensal de chamados (histórico completo).
- Exportação do dataset filtrado para CSV pela própria interface. [web:37]

## Tecnologias utilizadas

- Python 3.10+
- Streamlit
- Pandas
- NumPy
- Plotly (express e graph_objects) [web:39][web:43]

## Estrutura esperada dos dados

O projeto lê um arquivo `helpdesk.ticket.csv` com, pelo menos, as seguintes colunas (nomes podem ser ajustados no código):

- `Criado em`
- `Última Atualização de Estágio`
- `SLA Deadline`
- `Estágio`
- `Prioridade`
- `Usuário Atribuído`
- `Marcadores`
- `Motivo do Chamado`
- `Tarefa`
- `Horas Totais` [web:41]

As colunas de data devem estar em um formato legível pelo `pandas.to_datetime` (por exemplo, `YYYY-MM-DD HH:MM:SS`). [web:29]
