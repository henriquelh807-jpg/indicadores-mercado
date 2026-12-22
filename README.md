# Indicadores de mercado para Power BI / Fabric

Coleta automática, sem servidor próprio e sem custo, de indicadores de mercado brasileiros para alimentar relatórios (Power BI, Microsoft Fabric, Excel ou qualquer ferramenta que leia JSON).

| indicador | o que é | fonte |
|---|---|---|
| `ptax` | Dólar PTAX, venda, último fechamento | BCB (Olinda; reserva SGS 1) |
| `acucar` | Açúcar cristal branco SP, R$/saca 50 kg | CEPEA/ESALQ |
| `etanol` | Etanol hidratado SP, R$/litro (semanal) | CEPEA/ESALQ |
| `igpm` | IGP-M, variação do mês (%) | FGV via BCB SGS 189 |
| `igpm_12m` | IGP-M acumulado em 12 meses (%) | calculado sobre SGS 189 |

## Por que essa arquitetura

O Banco Central bloqueia (erro 403) servidores de nuvem como o Cloudflare Workers, então o Worker não consegue buscar o PTAX direto. O GitHub Actions consegue. Por isso o fluxo é:

```
GitHub Actions (atualizar.py, 3x ao dia)
   → grava data/indicadores.json no repositório
      → Cloudflare Worker lê o arquivo e entrega em /tabela
         → Dataflow Gen2 (Fabric / Power Query) → Warehouse → Power BI
```

## Como usar o seu próprio

1. **Fork** deste repositório (botão Fork, canto superior direito).
2. No seu fork, aba **Actions**, habilite os workflows. Depois abra *Atualizar indicadores* → **Run workflow** para gerar o primeiro `data/indicadores.json`.
   - Os horários (13:30, 17:00 e 19:30 de Brasília, dias úteis) ficam em `.github/workflows/atualizar.yml`.
3. Na Cloudflare, crie um **Worker** e cole o conteúdo de `worker/worker.js`. Troque `SEU_USUARIO/SEU_REPOSITORIO` pelo seu usuário e nome do repositório e faça o **Deploy**.
   - `/tabela` entrega a lista de indicadores; `/debug` mostra de onde veio cada um.
4. No Power BI / Fabric, crie uma consulta que leia o Worker (exemplo abaixo).
5. Agende a atualização do Dataflow para alguns minutos depois de cada execução do GitHub.

### Consulta Power Query (M)

```
let
    Fonte = Json.Document(Web.Contents("https://SEU-WORKER.workers.dev/tabela")),
    Tabela = Table.FromRecords(Fonte, {"indicador","valor","data","periodo","valor_anterior","data_anterior","variacao","variacao_pct","unidade","fonte","erro"}, MissingField.UseNull),
    Tipos = Table.TransformColumnTypes(Tabela, {{"indicador", type text},{"valor", type number},{"data", type date},{"periodo", type text},{"valor_anterior", type number},{"data_anterior", type date},{"variacao", type number},{"variacao_pct", type number},{"unidade", type text},{"fonte", type text},{"erro", type text}}, "pt-BR")
in
    Tipos
```

## Saídas

- `data/indicadores.json`: último valor de cada indicador, com o anterior e a variação (é o que o Worker lê).
- `data/historico.csv`: uma linha por indicador e data já coletados.

Cada indicador tem: `valor`, `data`, `periodo`, `valor_anterior`, `data_anterior`, `variacao`, `variacao_pct` (em %), `unidade`, `fonte`, `erro`. No IGP-M, `variacao` é a diferença em pontos percentuais e `variacao_pct` fica vazio.

Se uma fonte falhar, o último valor bom é mantido e o campo `erro` começa com "desatualizado". A execução fica vermelha na aba Actions para você perceber.

## Rodar no computador

```
python atualizar.py
```

Só usa a biblioteca padrão do Python 3.9+.

## Atenção às fontes

Os dados pertencem às suas fontes (Banco Central do Brasil, FGV e CEPEA/ESALQ). Cite-as ao usar, e confira os termos de uso do CEPEA antes de republicar a série dele. Este projeto é independente e não tem vínculo com essas instituições. Não é recomendação de investimento.

## Licença

[MIT](LICENSE): use, copie e adapte à vontade.
