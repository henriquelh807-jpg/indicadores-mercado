# Indicadores de mercado

Atualiza automaticamente, pelo GitHub Actions, de segunda a sexta (13:30, 17:00 e 19:30 de Brasília):

| indicador  | o que é                                   | fonte                    |
|------------|-------------------------------------------|--------------------------|
| `ptax`     | Dólar PTAX, venda, último fechamento      | BCB (Olinda; reserva SGS 1) |
| `acucar`   | Açúcar cristal branco SP, R$/saca 50 kg   | CEPEA/ESALQ              |
| `etanol`   | Etanol hidratado SP, R$/litro (semanal)   | CEPEA/ESALQ              |
| `igpm`     | IGP-M, variação do mês (%)                | FGV via BCB SGS 189      |
| `igpm_12m` | IGP-M acumulado em 12 meses (%)           | calculado sobre SGS 189  |

Saídas:
- `data/indicadores.json`: último valor de cada indicador, com o anterior e a variação (é o que o Worker lê).
- `data/historico.csv`: uma linha por indicador e data já coletados.

Cada indicador tem: `valor`, `data`, `periodo`, `valor_anterior`, `data_anterior`, `variacao`,
`variacao_pct` (em %, o Dataflow converte para fração), `unidade`, `fonte`, `erro`.
No IGP-M, `variacao` é a diferença em pontos percentuais e `variacao_pct` fica vazio.

Se uma fonte falhar, o último valor bom é mantido e o campo `erro` começa com "desatualizado".
A execução fica vermelha no GitHub (aba Actions) para você perceber.

Rodar na hora: aba **Actions** → **Atualizar indicadores** → **Run workflow**.
Rodar no computador: `python atualizar.py` (só biblioteca padrão, Python 3.9+).
