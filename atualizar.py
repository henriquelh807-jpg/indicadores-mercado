#!/usr/bin/env python3
"""Atualiza os indicadores (PTAX, açúcar SP, etanol SP, IGP-M) e grava data/indicadores.json.

Só usa a biblioteca padrão do Python. Se uma fonte falhar, o último valor bom é mantido
e o campo "erro" avisa que está desatualizado.
"""
import csv
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

RAIZ = os.path.dirname(os.path.abspath(__file__))
ARQ_JSON = os.path.join(RAIZ, "data", "indicadores.json")
ARQ_HIST = os.path.join(RAIZ, "data", "historico.csv")
BRT = timezone(timedelta(hours=-3))

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
    "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
}
CAMPOS = ["indicador", "valor", "data", "periodo", "valor_anterior", "data_anterior",
          "variacao", "variacao_pct", "unidade", "fonte", "erro"]


def http_get(url, tentativas=3):
    ultimo = None
    for i in range(tentativas):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            ultimo = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{url.split('?')[0]} -> {ultimo}")


def r4(x):
    return round(x + 0.0, 4)


def comp(atual, ant):
    """valor_anterior, variacao e variacao_pct (em %, ex.: 1.39 = 1,39%)."""
    if ant is None:
        return {}
    return {"valor_anterior": r4(ant), "variacao": r4(atual - ant),
            "variacao_pct": r4((atual - ant) / ant * 100) if ant else None}


def num_br(t):
    return float(str(t).strip().replace(".", "").replace(",", "."))


def br(d):
    return d.strftime("%d/%m/%Y")


# ---------------- PTAX ----------------
def ptax():
    fim = datetime.now(BRT).date()
    ini = fim - timedelta(days=12)
    f = lambda d: d.strftime("%m-%d-%Y")  # noqa: E731
    url = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
           "CotacaoDolarPeriodo(dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)"
           f"?@dataInicial='{f(ini)}'&@dataFinalCotacao='{f(fim)}'&$orderby=dataHoraCotacao%20desc&$format=json")
    try:
        linhas = json.loads(http_get(url))["value"]
        linhas = sorted(linhas, key=lambda x: x["dataHoraCotacao"], reverse=True)
        fech = [x for x in linhas if str(x.get("tipoBoletim", "Fechamento")).lower().startswith("fechamento")]
        lista = fech or linhas
        u, a = lista[0], (lista[1] if len(lista) > 1 else None)
        d = lambda x: datetime.strptime(x["dataHoraCotacao"][:10], "%Y-%m-%d").date()  # noqa: E731
        return {"valor": u["cotacaoVenda"], "data": br(d(u)), "periodo": br(d(u)),
                **comp(u["cotacaoVenda"], a["cotacaoVenda"] if a else None),
                "data_anterior": br(d(a)) if a else None,
                "unidade": "R$/US$ (venda)", "fonte": "BCB PTAX (fechamento)"}
    except Exception as e1:  # noqa: BLE001
        # reserva: SGS série 1 (dólar comercial venda = PTAX de fechamento)
        try:
            l = json.loads(http_get("https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados/ultimos/5?formato=json"))
            l = [x for x in l if x.get("valor")]
            u, a = l[-1], (l[-2] if len(l) > 1 else None)
            v = float(u["valor"])
            return {"valor": v, "data": u["data"], "periodo": u["data"],
                    **comp(v, float(a["valor"]) if a else None),
                    "data_anterior": a["data"] if a else None,
                    "unidade": "R$/US$ (venda)", "fonte": "BCB SGS 1 (PTAX fechamento)"}
        except Exception as e2:  # noqa: BLE001
            raise RuntimeError(f"Olinda: {e1} | SGS: {e2}")


# ---------------- IGP-M (SGS 189 = variação mensal %) ----------------
def igpm_linhas():
    l = json.loads(http_get("https://api.bcb.gov.br/dados/serie/bcdata.sgs.189/dados/ultimos/14?formato=json"))
    l = [x for x in l if x.get("valor") not in (None, "")]
    if len(l) < 2:
        raise RuntimeError("SGS 189 sem dados suficientes")
    return [(x["data"], float(x["valor"])) for x in l]  # [(dd/mm/aaaa, % no mês)]


def _acum(vals):
    p = 1.0
    for v in vals:
        p *= 1 + v / 100
    return (p - 1) * 100


def igpm_mensal():
    l = igpm_linhas()
    (d1, v1), (d0, v0) = l[-1], l[-2]
    m = lambda d: d[3:]  # noqa: E731  (mm/aaaa)
    return {"valor": r4(v1), "data": d1, "periodo": m(d1),
            "valor_anterior": r4(v0), "data_anterior": d0,
            "variacao": r4(v1 - v0),  # diferença em pontos percentuais
            "variacao_pct": None, "unidade": "% no mês", "fonte": "FGV via BCB SGS 189 (IGP-M)"}


def igpm_12m():
    l = igpm_linhas()
    if len(l) < 13:
        raise RuntimeError("SGS 189 com menos de 13 meses")
    v = [x[1] for x in l]
    atual, ant = _acum(v[-12:]), _acum(v[-13:-1])
    return {"valor": r4(atual), "data": l[-1][0], "periodo": l[-1][0][3:],
            "valor_anterior": r4(ant), "data_anterior": l[-2][0],
            "variacao": r4(atual - ant), "variacao_pct": None,
            "unidade": "% em 12 meses", "fonte": "FGV via BCB SGS 189 (IGP-M acumulado)"}


# ---------------- CEPEA ----------------
def limpa(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", "", h).replace("&nbsp;", " ")).strip()


def cepea(url, fonte, unidade):
    html = http_get(url)
    ini = html.find('id="imagenet-indicador1"')
    if ini < 0:
        raise RuntimeError("Tabela do CEPEA não encontrada (layout mudou?)")
    tabela = html[ini:html.find("</table>", ini)]
    linhas = []
    for m in re.finditer(r"<tr[^>]*>([\s\S]*?)</tr>", tabela):
        cel = [limpa(c) for c in re.findall(r"<td[^>]*>([\s\S]*?)</td>", m.group(1))]
        if len(cel) >= 2:
            linhas.append(cel)
        if len(linhas) == 2:
            break
    if not linhas:
        raise RuntimeError("Linha de dados não encontrada")

    def fim_data(t):
        x = re.search(r"(\d{2}/\d{2}/\d{4})\s*$", t)
        return x.group(1) if x else t

    at = linhas[0]
    an = linhas[1] if len(linhas) > 1 else None
    v = num_br(at[1])
    return {"valor": v, "data": fim_data(at[0]), "periodo": at[0],
            **comp(v, num_br(an[1]) if an else None),
            "data_anterior": fim_data(an[0]) if an else None,
            "unidade": unidade, "fonte": fonte}


def acucar():
    return cepea("https://www.cepea.org.br/br/indicador/acucar.aspx",
                 "CEPEA/ESALQ - Açúcar Cristal Branco SP", "R$/saca 50kg")


def etanol():
    return cepea("https://www.cepea.org.br/br/indicador/etanol.aspx",
                 "CEPEA/ESALQ - Etanol Hidratado Combustível SP (semanal)", "R$/litro")


FONTES = {"ptax": ptax, "acucar": acucar, "etanol": etanol, "igpm": igpm_mensal, "igpm_12m": igpm_12m}


def carregar_anterior():
    try:
        with open(ARQ_JSON, encoding="utf-8") as f:
            return {x["indicador"]: x for x in json.load(f).get("indicadores", [])}
    except Exception:  # noqa: BLE001
        return {}


def montar_linha(nome, dados, erro):
    linha = {c: None for c in CAMPOS}
    linha["indicador"] = nome
    linha.update({k: v for k, v in dados.items() if k in CAMPOS})
    linha["erro"] = erro
    return linha


def main():
    anterior = carregar_anterior()
    linhas, falhas = [], []
    for nome, fn in FONTES.items():
        try:
            linhas.append(montar_linha(nome, fn(), None))
            print(f"OK   {nome}")
        except Exception as e:  # noqa: BLE001
            msg = str(e)[:300]
            falhas.append(nome)
            print(f"ERRO {nome}: {msg}", file=sys.stderr)
            ult = anterior.get(nome)
            if ult and ult.get("valor") is not None:
                linhas.append(montar_linha(nome, ult, f"desatualizado (falha ao atualizar: {msg})"))
            else:
                linhas.append(montar_linha(nome, {}, msg))

    agora = datetime.now(BRT).strftime("%d/%m/%Y %H:%M:%S")
    os.makedirs(os.path.dirname(ARQ_JSON), exist_ok=True)
    with open(ARQ_JSON, "w", encoding="utf-8") as f:
        json.dump({"atualizado_em": agora, "indicadores": linhas}, f, ensure_ascii=False, indent=2)
        f.write("\n")

    # histórico: uma linha por (indicador, data) já coletado com sucesso
    vistos = set()
    if os.path.exists(ARQ_HIST):
        with open(ARQ_HIST, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                vistos.add((r["indicador"], r["data"]))
    novo = not os.path.exists(ARQ_HIST)
    with open(ARQ_HIST, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if novo:
            w.writerow(["indicador", "data", "valor", "unidade", "fonte", "coletado_em"])
        for l in linhas:
            if l["erro"] is None and l["valor"] is not None and (l["indicador"], l["data"]) not in vistos:
                w.writerow([l["indicador"], l["data"], l["valor"], l["unidade"], l["fonte"], agora])

    if len(falhas) == len(FONTES):
        sys.exit(1)  # nenhuma fonte respondeu
    if falhas:
        print("Atenção: falharam -> " + ", ".join(falhas), file=sys.stderr)
        sys.exit(1)  # deixa a execução vermelha para você ver no GitHub


if __name__ == "__main__":
    main()
