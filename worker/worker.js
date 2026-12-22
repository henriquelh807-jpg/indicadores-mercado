// Indicadores (PTAX, açúcar SP, etanol SP, IGP-M) - Cloudflare Worker
// Lê o arquivo data/indicadores.json do repositório público no GitHub (atualizado por GitHub Actions).
// Rotas:  /tabela  -> lista (uma linha por indicador) - use esta no Power BI / Dataflow
//         /        -> objeto agrupado por indicador
//         /debug   -> mostra de onde veio cada indicador
//
// >>> TROQUE o endereço abaixo pelo seu usuário e repositório <<<
const REPO_JSON = "https://raw.githubusercontent.com/SEU_USUARIO/SEU_REPOSITORIO/main/data/indicadores.json";

const UA = {
  "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
  "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
  "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
};
const ORDEM = ["ptax", "acucar", "etanol", "igpm", "igpm_12m"];
const CAMPOS = ["indicador", "valor", "data", "periodo", "valor_anterior", "data_anterior", "variacao", "variacao_pct", "unidade", "fonte", "erro"];

// ---------- reserva: açúcar/etanol direto do CEPEA, se o arquivo do GitHub falhar ----------
const numBR = (t) => parseFloat(String(t).trim().replace(/\./g, "").replace(",", "."));
const r4 = (n) => Math.round(n * 10000) / 10000;
const comp = (atual, ant) => ant == null || isNaN(ant) ? {} : {
  valor_anterior: r4(ant), variacao: r4(atual - ant), variacao_pct: r4(((atual - ant) / ant) * 100),
};
const limpa = (h) => h.replace(/<[^>]*>/g, "").replace(/&nbsp;/g, " ").trim();

async function cepea(url, fonte, unidade) {
  const r = await fetch(url, { headers: UA, cf: { cacheTtl: 3600 } });
  if (!r.ok) throw new Error("CEPEA HTTP " + r.status);
  const html = await r.text();
  const ini = html.indexOf('id="imagenet-indicador1"');
  if (ini < 0) throw new Error("Tabela do CEPEA não encontrada (layout mudou?)");
  const tabela = html.slice(ini, html.indexOf("</table>", ini));
  const linhas = [];
  for (const m of tabela.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)) {
    const cel = [...m[1].matchAll(/<td[^>]*>([\s\S]*?)<\/td>/g)].map((c) => limpa(c[1]));
    if (cel.length >= 2) linhas.push(cel);
    if (linhas.length === 2) break;
  }
  if (!linhas.length) throw new Error("Linha de dados não encontrada");
  const fim = (t) => { const x = t.match(/(\d{2}\/\d{2}\/\d{4})\s*$/); return x ? x[1] : t; };
  const [at, an] = linhas;
  const v = numBR(at[1]);
  return { valor: v, data: fim(at[0]), periodo: at[0], ...comp(v, an ? numBR(an[1]) : null), data_anterior: an ? fim(an[0]) : null, unidade, fonte, erro: null };
}
const RESERVA = {
  acucar: () => cepea("https://www.cepea.org.br/br/indicador/acucar.aspx", "CEPEA/ESALQ - Açúcar Cristal Branco SP", "R$/saca 50kg"),
  etanol: () => cepea("https://www.cepea.org.br/br/indicador/etanol.aspx", "CEPEA/ESALQ - Etanol Hidratado Combustível SP (semanal)", "R$/litro"),
};

async function todos() {
  const out = {}, origem = {};
  let arquivo = null, erroArquivo = null;
  try {
    const r = await fetch(REPO_JSON, { headers: UA, cf: { cacheTtl: 300 } });
    if (!r.ok) throw new Error("GitHub HTTP " + r.status);
    arquivo = await r.json();
    for (const l of arquivo.indicadores || []) { out[l.indicador] = l; origem[l.indicador] = "github"; }
  } catch (e) { erroArquivo = String(e.message || e).slice(0, 200); }

  // o que faltou ou veio sem valor: tenta direto no CEPEA (só açúcar e etanol)
  await Promise.all(Object.entries(RESERVA).map(async ([nome, fn]) => {
    if (out[nome] && out[nome].valor != null) return;
    try { out[nome] = { indicador: nome, ...(await fn()) }; origem[nome] = "cepea direto"; }
    catch (e) { if (!out[nome]) out[nome] = { indicador: nome, erro: String(e.message || e).slice(0, 200) }; }
  }));
  for (const n of ORDEM) if (!out[n]) out[n] = { indicador: n, erro: erroArquivo || "indicador ausente no arquivo do GitHub" };
  return { out, origem, atualizado_em: arquivo ? arquivo.atualizado_em : null, erroArquivo };
}

const linha = (nome, d) => Object.fromEntries(CAMPOS.map((c) => [c, c === "indicador" ? nome : (c === "periodo" ? (d.periodo ?? d.data ?? null) : (d[c] ?? null))]));

export default {
  async fetch(req) {
    const path = new URL(req.url).pathname.replace(/\/+$/, "");
    const { out, origem, atualizado_em, erroArquivo } = await todos();
    let corpo;
    if (path === "/tabela") corpo = ORDEM.map((n) => linha(n, out[n]));
    else if (path === "/debug") corpo = { arquivo_atualizado_em: atualizado_em, erro_arquivo: erroArquivo, origem, repo: REPO_JSON };
    else corpo = Object.fromEntries(ORDEM.map((n) => [n, out[n]]));
    return new Response(JSON.stringify(corpo), {
      headers: { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=300" },
    });
  },
};
