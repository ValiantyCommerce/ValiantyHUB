"""
Pagina /custo-fixo: calculadora de custo fixo mensal + ponto de equilibrio.

A pessoa preenche os campos (categorias predefinidas + linhas livres pra
gastos que nao se encaixam), clica "Salvar e calcular" e o sistema:
1. Salva os valores desse mes de competencia no banco (fica guardado ate
   ela entrar de novo e recalcular - nao precisa preencher toda vez).
2. Mostra o total de custo fixo (contabil e financeiro - ver diferenca em
   app/custo_fixo.py).
3. Mostra o Ponto de Equilibrio (em R$ e em numero de pedidos), usando a
   Margem de Contribuicao real das vendas do mes selecionado (ou do
   historico todo, se esse mes ainda nao tiver vendas registradas).
4. Rateia o custo fixo entre os produtos vendidos no periodo, proporcional
   a participacao de cada um na receita, e mostra a margem de cada produto
   ja descontando essa fatia do custo fixo.
"""
import json
import traceback
from datetime import datetime
from typing import Dict, List

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

from . import custo_fixo, dashboard, storage
from .dre import classify_margem
from .orders import MARGEM_CORES, MARGEM_LABELS, _fmt

router = APIRouter()


def _mes_atual() -> str:
    return datetime.now().strftime("%Y-%m")


def _somar_mes(ano_mes: str, delta: int) -> str:
    ano, mes = (int(x) for x in ano_mes.split("-"))
    idx = ano * 12 + (mes - 1) + delta
    return f"{idx // 12}-{(idx % 12) + 1:02d}"


def _label_mes(ano_mes: str) -> str:
    meses = ["", "Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
    try:
        ano, mes = (int(x) for x in ano_mes.split("-"))
        return f"{meses[mes]}/{ano}"
    except Exception:
        return ano_mes


def _campo(cat, valor):
    valor_fmt = "" if not valor else f"{valor:g}"
    return (
        "<div style='margin-bottom:10px'>"
        f"<label style='display:block;font-weight:bold'>{cat['label']}</label>"
        f"<div style='font-size:0.8em;color:#666;margin-bottom:2px'>{cat['ajuda']}</div>"
        f"<span style='color:#666'>R$</span> "
        f"<input type='number' step='0.01' min='0' name='cat_{cat['id']}' value='{valor_fmt}' "
        "placeholder='0,00' style='width:160px' />"
        "</div>"
    )


def _linha_extra(i, nome, valor):
    nome_fmt = nome or ""
    valor_fmt = "" if not valor else f"{valor:g}"
    return (
        "<div style='display:flex;gap:8px;margin-bottom:6px'>"
        f"<input type='text' name='extra_nome_{i}' value='{nome_fmt}' "
        f"placeholder='Nome do gasto' style='flex:1' />"
        "<span style='color:#666'>R$</span>"
        f"<input type='number' step='0.01' min='0' name='extra_valor_{i}' value='{valor_fmt}' "
        "placeholder='0,00' style='width:140px' />"
        "</div>"
    )


N_EXTRAS = 5


def _campo_aliquota(valor, efetiva_pct, origem, mes_fallback_usado):
    valor_fmt = "" if valor is None else f"{valor:g}"
    origem_label = {
        "salvo": "cadastrada pra este mês",
        "fallback": f"herdada de {_label_mes(mes_fallback_usado)} (nenhuma cadastrada pra este mês)",
        "padrao_env": "padrão fixo do sistema (TAX_RATE no .env) - nenhuma alíquota cadastrada ainda",
    }.get(origem, origem)
    return (
        "<div style='margin:14px 0;padding:12px;border:1px solid #ddd;border-radius:8px;max-width:420px'>"
        "<label style='display:block;font-weight:bold'>Alíquota efetiva de imposto (%)</label>"
        "<div style='font-size:0.8em;color:#666;margin-bottom:4px'>"
        "Alíquota REAL que você paga (Simples Nacional/MEI) - não é mais fixa em 4%: "
        "depende da sua receita acumulada dos últimos 12 meses (RBT12). Confirme com seu "
        "contador ou no DAS mais recente. Deixe em branco pra continuar usando a que já "
        "está valendo (ver abaixo).</div>"
        f"<input type='number' step='0.01' min='0' max='100' name='aliquota_imposto_pct' "
        f"value='{valor_fmt}' placeholder='ex: 4.92' style='width:120px' /> %"
        f"<div style='font-size:0.8em;color:#666;margin-top:6px'>"
        f"Em uso agora pra este mês: <b>{efetiva_pct:.2f}%</b> ({origem_label})</div>"
        "</div>"
    )


def _form_html(mes: str, registro: dict, extras: list, aliquota_resolvida: dict):
    registro = registro or {}
    extras = extras or []
    campos = "".join(_campo(cat, registro.get(cat["id"])) for cat in custo_fixo.CATEGORIAS)

    linhas_extras = []
    for i in range(N_EXTRAS):
        if i < len(extras):
            linhas_extras.append(_linha_extra(i + 1, extras[i].get("nome"), extras[i].get("valor")))
        else:
            linhas_extras.append(_linha_extra(i + 1, "", None))
    extras_html = "".join(linhas_extras)

    aliquota_html = _campo_aliquota(
        registro.get("aliquota_imposto_pct"),
        aliquota_resolvida["aliquota_pct"],
        aliquota_resolvida["origem"],
        aliquota_resolvida["mes_fallback_usado"],
    )

    return (
        f"<form method='post' action='/custo-fixo/calcular'>"
        f"<input type='hidden' name='mes_referencia' value='{mes}' />"
        "<div style='display:grid;grid-template-columns:1fr 1fr;gap:0 32px;max-width:900px'>"
        f"{campos}"
        "</div>"
        f"{aliquota_html}"
        "<h3 style='margin-top:20px'>Outros gastos fixos (opcional)</h3>"
        "<div style='max-width:500px'>"
        f"{extras_html}"
        "</div>"
        "<button type='submit' style='margin-top:14px;padding:8px 20px;font-weight:bold'>"
        "Salvar e calcular</button>"
        "</form>"
    )


def _seletor_mes(mes: str):
    anterior = _somar_mes(mes, -1)
    proximo = _somar_mes(mes, 1)
    hoje = _mes_atual()
    voltar_hoje = "" if mes == hoje else f" | <a href='/custo-fixo?mes={hoje}'>Voltar pro mês atual</a>"
    return (
        "<div style='margin:10px 0'>"
        f"<a href='/custo-fixo?mes={anterior}'>&larr; {_label_mes(anterior)}</a>"
        f" &nbsp;<b>{_label_mes(mes)}</b>&nbsp; "
        f"<a href='/custo-fixo?mes={proximo}'>{_label_mes(proximo)} &rarr;</a>"
        f"{voltar_hoje}"
        "</div>"
    )


def _resultado_html(mes: str, totais: dict, dados_mes: dict):
    composicao = dados_mes["composicao"]
    ranking = dados_mes["ranking"]

    pe_contabil = custo_fixo.calcular_ponto_equilibrio(totais["total_contabil"], composicao)
    pe_financeiro = custo_fixo.calcular_ponto_equilibrio(totais["total_financeiro"], composicao)

    aviso_periodo = ""
    if dados_mes["usou_fallback_historico"]:
        aviso_periodo = (
            "<p style='color:#a60'>Sem vendas registradas em "
            f"{_label_mes(mes)} ainda - usando o histórico completo "
            f"({dados_mes['total_pedidos_historico']} pedido(s)) como referência pra "
            "margem de contribuição e o rateio por produto.</p>"
        )

    def _bloco_pe(titulo, pe, ajuda):
        if pe["aviso"]:
            corpo = f"<p style='color:#a60'>{pe['aviso']}</p>"
        else:
            corpo = (
                f"<p style='font-size:1.3em;font-weight:bold'>{_fmt(pe['pe_reais'])}"
                f" <span style='font-size:0.6em;font-weight:normal;color:#666'>"
                f"({pe['pe_pedidos']:g} pedido(s)/mês, no ritmo atual)</span></p>"
                f"<p style='color:#666;font-size:0.85em'>Margem de contribuição: "
                f"{pe['margem_contribuicao_pct']:.1f}% | Ticket médio: {_fmt(pe['ticket_medio'])}</p>"
            )
        return (
            "<div style='border:1px solid #ddd;border-radius:8px;padding:14px;flex:1'>"
            f"<div style='font-weight:bold'>{titulo}</div>"
            f"<div style='font-size:0.8em;color:#666;margin-bottom:6px'>{ajuda}</div>"
            f"{corpo}"
            "</div>"
        )

    pe_html = (
        "<div style='display:flex;gap:16px;margin:14px 0;flex-wrap:wrap'>"
        + _bloco_pe(
            "Ponto de Equilíbrio Contábil",
            pe_contabil,
            "Considera todos os custos fixos, inclusive depreciação.",
        )
        + _bloco_pe(
            "Ponto de Equilíbrio Financeiro",
            pe_financeiro,
            "Exclui depreciação (não gera saída real de caixa).",
        )
        + "</div>"
    )

    totais_html = (
        "<div style='display:flex;gap:24px;margin:14px 0;font-size:1.05em'>"
        f"<div>Custo fixo total (contábil): <b>{_fmt(totais['total_contabil'])}</b></div>"
        f"<div>Custo fixo total (financeiro): <b>{_fmt(totais['total_financeiro'])}</b></div>"
        f"<div style='color:#666'>Depreciação: {_fmt(totais['depreciacao'])}</div>"
        "</div>"
    )

    rateado = custo_fixo.ratear_por_produto(totais["total_contabil"], ranking)
    linhas = []
    for r in rateado[:30]:
        cor = MARGEM_CORES.get(classify_margem(r["margem_com_custo_fixo_pct"]), "#000")
        margem_txt = "-" if r["margem_com_custo_fixo_pct"] is None else f"{r['margem_com_custo_fixo_pct']:.1f}%"
        linhas.append(
            "<tr>"
            f"<td>{r['sku']}</td><td>{r['title'] or '-'}</td>"
            f"<td>{_fmt(r['receita'])}</td><td>{r['participacao_pct']:.1f}%</td>"
            f"<td>{_fmt(r['lucro'])}</td>"
            f"<td>{_fmt(r['custo_fixo_rateado'])}</td>"
            f"<td>{_fmt(r['lucro_com_custo_fixo'])}</td>"
            f"<td style='color:{cor};font-weight:bold'>{margem_txt}</td>"
            "</tr>"
        )
    tabela_rateio = (
        "<table border='1' cellpadding='6' style='border-collapse:collapse;margin-top:8px'>"
        "<tr><th>SKU</th><th>Produto</th><th>Receita</th><th>% da receita</th>"
        "<th>Lucro (sem custo fixo)</th><th>Custo fixo rateado</th>"
        "<th>Lucro com custo fixo</th><th>Margem final</th></tr>"
        + "".join(linhas)
        + "</table>"
        if linhas
        else "<p style='color:#888'>Sem produtos vendidos no período de referência pra ratear.</p>"
    )

    return (
        f"{totais_html}"
        f"{aviso_periodo}"
        "<h3>Ponto de equilíbrio</h3>"
        f"{pe_html}"
        "<h3 style='margin-top:20px'>Custo fixo rateado por produto "
        "<span style='font-size:0.7em;font-weight:normal;color:#666'>"
        "(proporcional à participação de cada produto na receita - rateio contábil, "
        "inclui depreciação)</span></h3>"
        f"{tabela_rateio}"
    )


@router.get("/custo-fixo", response_class=HTMLResponse)
def custo_fixo_page(mes: str = None):
    mes = mes or _mes_atual()

    registro = storage.get_custo_fixo(mes)
    origem_aviso = ""
    if registro is None:
        anterior = storage.get_custo_fixo_mais_recente()
        if anterior:
            registro = anterior
            origem_aviso = (
                f"<p style='color:#666'>Ainda não há cálculo salvo pra {_label_mes(mes)} - "
                "campos pré-preenchidos com os valores do último mês salvo "
                f"({_label_mes(anterior['mes_referencia'])}). Ajuste o que mudou e clique em "
                "calcular.</p>"
            )
        else:
            origem_aviso = "<p style='color:#666'>Primeira vez usando a calculadora - preencha os campos abaixo.</p>"

    extras = json.loads(registro["extras_json"]) if registro and registro.get("extras_json") else []

    aliquota_resolvida = storage.resolver_aliquota_imposto_detalhado(mes)
    form_html = _form_html(mes, registro, extras, aliquota_resolvida)
    seletor = _seletor_mes(mes)

    ja_calculado_neste_mes = storage.get_custo_fixo(mes) is not None
    resultado_html = ""
    if ja_calculado_neste_mes:
        totais = {
            "total_contabil": registro["total_contabil"],
            "total_financeiro": registro["total_financeiro"],
            "depreciacao": registro.get("depreciacao") or 0,
        }
        dados_mes = dashboard.get_dados_do_mes(mes)
        resultado_html = _resultado_html(mes, totais, dados_mes)
    else:
        resultado_html = (
            "<p style='color:#888'>Preencha os campos e clique em 'Salvar e calcular' "
            "pra ver o custo fixo total, o ponto de equilíbrio e o rateio por produto.</p>"
        )

    return HTMLResponse(
        "<h1>Calculadora de Custo Fixo</h1>"
        "<p style='color:#666;max-width:700px'>Custo fixo é tudo que você paga todo mês "
        "independente do volume de vendas (aluguel, pró-labore, softwares, etc.). Preencha "
        "os campos abaixo uma vez por mês e ajuste só quando algo mudar.</p>"
        f"{seletor}"
        f"{origem_aviso}"
        f"{form_html}"
        "<hr style='margin:24px 0' />"
        f"{resultado_html}"
        "<p style='margin-top:20px'><a href='/dashboard'>Ver dashboard</a> | "
        "<a href='/'>Voltar</a></p>"
    )


@router.post("/custo-fixo/calcular")
async def custo_fixo_calcular(request: Request):
    """Le o form bruto (em vez de parametros fixos) porque os campos das
    categorias sao gerados dinamicamente a partir de custo_fixo.CATEGORIAS -
    assim, se uma categoria nova for adicionada la, nao precisa mexer aqui."""
    form = await request.form()
    mes_referencia = (form.get("mes_referencia") or _mes_atual()).strip()

    def _num(raw):
        try:
            return float(raw) if raw not in (None, "") else 0.0
        except (TypeError, ValueError):
            return 0.0

    categorias = {cat["id"]: _num(form.get(f"cat_{cat['id']}")) for cat in custo_fixo.CATEGORIAS}

    extras = []
    for i in range(1, N_EXTRAS + 1):
        nome = (form.get(f"extra_nome_{i}") or "").strip()
        valor = _num(form.get(f"extra_valor_{i}"))
        if nome or valor:
            extras.append({"nome": nome or "Outro gasto", "valor": valor})

    aliquota_raw = (form.get("aliquota_imposto_pct") or "").strip()
    aliquota_imposto_pct = float(aliquota_raw) if aliquota_raw else None

    totais = custo_fixo.calcular_totais(categorias, extras)
    storage.save_custo_fixo(mes_referencia, categorias, extras, totais, aliquota_imposto_pct)

    return RedirectResponse(url=f"/custo-fixo?mes={mes_referencia}", status_code=303)


# ---------------------------------------------------------------------------
# Endpoints JSON pro modulo "Custo Fixo" do HUB (Next.js). Reaproveitam as
# MESMAS funcoes de calculo da versao HTML acima (custo_fixo.calcular_totais,
# calcular_ponto_equilibrio, ratear_por_produto, dashboard.get_dados_do_mes) -
# nao duplicam nenhuma logica de negocio, so trocam o formato de saida.
# ---------------------------------------------------------------------------


class ExtraLine(BaseModel):
    nome: str
    valor: float = 0.0


class CustoFixoPayload(BaseModel):
    mes_referencia: str
    categorias: Dict[str, float]
    extras: List[ExtraLine] = []
    # Aliquota efetiva de imposto do mes, em % (item 6 do modulo
    # financeiro, 21/07/2026 - ver CONTEXT.md). None = nao mexe (mantem o
    # que ja estava salvo ou cai no fallback, ver storage.resolver_
    # aliquota_imposto).
    aliquota_imposto_pct: float | None = None


def _montar_resposta_json(mes: str) -> dict:
    registro_mes = storage.get_custo_fixo(mes)
    origem = "vazio"
    mes_fallback_usado = None
    registro = registro_mes

    if registro is None:
        anterior = storage.get_custo_fixo_mais_recente()
        if anterior:
            registro = anterior
            origem = "fallback"
            mes_fallback_usado = anterior["mes_referencia"]
    else:
        origem = "salvo"

    categorias_valores = {
        cid: (registro.get(cid) if registro else 0) or 0 for cid in custo_fixo.CATEGORIAS_IDS
    }

    extras = []
    if registro and registro.get("extras_json"):
        try:
            extras = json.loads(registro["extras_json"])
        except Exception:
            extras = []

    ja_calculado_neste_mes = registro_mes is not None
    resultado = None
    if ja_calculado_neste_mes:
        totais = {
            "total_contabil": registro_mes["total_contabil"],
            "total_financeiro": registro_mes["total_financeiro"],
            "depreciacao": registro_mes.get("depreciacao") or 0,
        }
        dados_mes = dashboard.get_dados_do_mes(mes)
        resultado = {
            "totais": totais,
            "ponto_equilibrio_contabil": custo_fixo.calcular_ponto_equilibrio(
                totais["total_contabil"], dados_mes["composicao"]
            ),
            "ponto_equilibrio_financeiro": custo_fixo.calcular_ponto_equilibrio(
                totais["total_financeiro"], dados_mes["composicao"]
            ),
            "rateio_por_produto": custo_fixo.ratear_por_produto(
                totais["total_contabil"], dados_mes["ranking"]
            ),
            "usou_fallback_historico": dados_mes["usou_fallback_historico"],
            "total_pedidos_historico": dados_mes["total_pedidos_historico"],
        }

    # Aliquota efetiva de imposto (item 6, 21/07/2026): mostra o valor
    # REALMENTE usado pro DRE desse mes (cadastrado nesse mes, ou herdado
    # do ultimo mes com aliquota preenchida, ou o TAX_RATE fixo do .env),
    # junto com de onde ele veio - pra deixar claro na tela qual numero
    # esta valendo, sem duplicar a logica de resolver_aliquota_imposto.
    aliquota_cadastrada_mes = registro_mes.get("aliquota_imposto_pct") if registro_mes else None
    aliquota_resolvida = storage.resolver_aliquota_imposto_detalhado(mes)

    return {
        "mes": mes,
        "mes_label": _label_mes(mes),
        "categorias": categorias_valores,
        "extras": extras,
        "categorias_definicoes": custo_fixo.CATEGORIAS,
        "origem": origem,
        "mes_fallback_usado": mes_fallback_usado,
        "ja_calculado_neste_mes": ja_calculado_neste_mes,
        "resultado": resultado,
        "aliquota_imposto_pct": aliquota_cadastrada_mes,
        "aliquota_imposto_efetiva_pct": aliquota_resolvida["aliquota_pct"],
        "aliquota_imposto_origem": aliquota_resolvida["origem"],
        "aliquota_imposto_mes_fallback_usado": aliquota_resolvida["mes_fallback_usado"],
    }


@router.get("/api/custo-fixo")
def api_custo_fixo_get(mes: str = None):
    mes = (mes or _mes_atual()).strip()
    try:
        return _montar_resposta_json(mes)
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao montar custo fixo", "traceback": traceback.format_exc()},
            status_code=500,
        )


@router.post("/api/custo-fixo")
def api_custo_fixo_post(payload: CustoFixoPayload):
    try:
        categorias = {
            cid: float(payload.categorias.get(cid) or 0) for cid in custo_fixo.CATEGORIAS_IDS
        }
        extras = [
            {"nome": (e.nome or "").strip() or "Outro gasto", "valor": float(e.valor or 0)}
            for e in payload.extras
            if (e.nome and e.nome.strip()) or e.valor
        ]
        totais = custo_fixo.calcular_totais(categorias, extras)
        storage.save_custo_fixo(
            payload.mes_referencia, categorias, extras, totais, payload.aliquota_imposto_pct
        )
        return _montar_resposta_json(payload.mes_referencia)
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao salvar custo fixo", "traceback": traceback.format_exc()},
            status_code=500,
        )
