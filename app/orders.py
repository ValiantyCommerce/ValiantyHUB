"""
Rotas para consultar pedidos recentes do Mercado Livre e ver o
detalhamento financeiro (receita, comissao, frete, custo do produto).

Desde 21/07/2026 (ver CONTEXT.md, secao "Sincronizacao em background"):
estas rotas NUNCA chamam a API do Mercado Livre - leem so do banco local
(orders_dre), que fica atualizado por app/sync_service.py (rotina
automatica a cada 5 min + botao "Atualizar agora"). Isso faz a pagina abrir
instantanea mesmo com muitos pedidos, ao custo de o dado poder estar
levemente desatualizado (alguns minutos) entre uma sincronizacao e outra -
decisao aceita explicitamente pelo usuario.
"""
import json
import traceback
from datetime import datetime
from typing import List, Optional

import httpx
from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse, JSONResponse, Response

from . import dashboard, erp, export_service, ml_client, storage, sync_service
from .config import settings
from .dre import classify_margem, extract_order_financials
from .labels import label_order_status

_EXPORT_CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "pdf": "application/pdf",
}

MARGEM_CORES = {
    "saudavel": "#1a7f37",
    "atencao": "#b8860b",
    "critica": "#c0392b",
}
MARGEM_LABELS = {
    "saudavel": "Saudável",
    "atencao": "Atenção",
    "critica": "Crítica",
}

# Seletor "o que compor a margem" (Etapa 8, movido do /dashboard pro /orders
# a pedido do usuario - faz mais sentido junto do detalhe por pedido). Sem
# nenhum parametro na URL, a selecao padrao reproduz exatamente a formula
# do DRE ja validada (todos os componentes ligados, exceto custo fixo, que
# e novo). So passa a valer a selecao do usuario depois que ele envia o
# formulario (?custom=1), mesmo que ele desmarque tudo.
COMPONENTES_MARGEM = [
    ("comissao_ml", "Comissão ML"),
    ("frete_liquido", "Frete líquido (frete - compensação Flex)"),
    ("custo_produto", "Custo do Produto"),
    ("imposto", "Imposto"),
    ("taxas_mp_extra", "Taxas extra do Mercado Pago"),
    ("reembolso", "Reembolso ao comprador"),
    ("custo_fixo_rateado", "Custo Fixo (rateado por pedido)"),
]
# 'reembolso' entrou no default em 21/07/2026 (ver CONTEXT.md) - o
# lucro_liquido oficial calculado em dre.py ja desconta reembolso parcial
# desde essa data, entao a selecao padrao do seletor precisa incluir esse
# componente pra continuar reproduzindo exatamente a mesma formula.
COMPONENTES_DEFAULT = {"comissao_ml", "frete_liquido", "custo_produto", "imposto", "taxas_mp_extra", "reembolso"}

router = APIRouter()


def _fmt(v):
    return "-" if v is None else f"R$ {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _fmt_sync_status():
    """Texto curto 'Atualizado ha X min' (ou 'agora mesmo'/'nunca ainda')
    a partir do status da sincronizacao em background, pra exibir no topo
    das paginas HTML. Nao faz nenhuma chamada de API."""
    st = sync_service.get_status()
    segs = st.get("segundos_desde_ultima_sincronizacao")
    if segs is None:
        texto = "ainda sem nenhuma sincronização concluída"
    elif segs < 60:
        texto = "agora mesmo"
    elif segs < 3600:
        texto = f"há {segs // 60} min"
    else:
        texto = f"há {segs // 3600}h{(segs % 3600) // 60:02d}"
    aviso_erro = ""
    if st.get("ultimo_erro"):
        aviso_erro = f" <span style='color:#a60'>(aviso na última sincronização: {st['ultimo_erro']})</span>"
    sincronizando = " <b style='color:#2563eb'>- sincronizando agora em segundo plano...</b>" if st.get("sincronizando") else ""
    return f"Dados atualizados {texto}{sincronizando}{aviso_erro}"


def _row_to_dre(row: dict) -> dict:
    """Converte uma linha salva em orders_dre (banco) de volta pro mesmo
    formato de dict que extract_order_financials() sempre devolveu - assim
    o resto do codigo de renderizacao (HTML e JSON) nao precisa saber se o
    dado veio da API ou do banco.

    Limitacao conhecida (documentada em CONTEXT.md): a mensagem exata de
    `frete_erro` nao e persistida no banco (so o valor de `frete`, que fica
    None se deu erro) - se o frete ainda nao foi calculado, mostra um aviso
    generico em vez do erro originalmemte retornado pela API."""
    try:
        items = json.loads(row.get("items_json") or "[]")
    except Exception:
        items = []
    try:
        skus_sem_custo = json.loads(row.get("skus_sem_custo") or "[]")
    except Exception:
        skus_sem_custo = []
    try:
        outros = json.loads(row.get("outros_charges_json") or "[]")
    except Exception:
        outros = []

    venda_nula = bool(row.get("venda_nula"))
    frete = row.get("frete")
    return {
        "order_id": row.get("order_id"),
        "date_created": row.get("date_created"),
        "status": row.get("status"),
        "venda_nula": venda_nula,
        "items": items,
        "receita_bruta": row.get("receita_bruta"),
        "comissao_ml": row.get("comissao_ml"),
        "frete": frete,
        "frete_erro": None if (frete is not None or venda_nula) else "ainda não calculado - aguardando próxima sincronização",
        "is_flex": bool(row.get("is_flex")),
        "logistic_type": row.get("logistic_type"),
        "compensacao_flex": row.get("compensacao_flex"),
        "custo_produto": row.get("custo_produto"),
        "skus_sem_custo": skus_sem_custo,
        "imposto": row.get("imposto"),
        "lucro_liquido": row.get("lucro_liquido"),
        "margem_liquida_pct": row.get("margem_liquida_pct"),
        "margem_status": row.get("margem_status"),
        "payment_id": row.get("payment_id"),
        "taxas_mp_extra": row.get("taxas_mp_extra"),
        "conciliacao_completa": venda_nula or row.get("taxas_mp_extra") is not None,
        "money_release_status": row.get("money_release_status"),
        "money_release_date": row.get("money_release_date"),
        "net_received_amount": row.get("net_received_amount"),
        "valor_reembolsado": row.get("valor_reembolsado"),
        "outros_charges_nao_classificados": outros,
        "conciliacao_erro": row.get("conciliacao_erro"),
        "shipment_status": row.get("shipment_status"),
        "shipment_substatus": row.get("shipment_substatus"),
        "estimated_delivery_date": row.get("estimated_delivery_date"),
        "prazo_entrega_estourado": bool(row.get("prazo_entrega_estourado")),
        "lead_time_erro": row.get("lead_time_erro"),
    }


def _mes_de_pedido(date_created):
    """'2026-07-19T10:30:00.000-04:00' -> '2026-07'. Datas do ML sao sempre
    ISO 8601 comecando com AAAA-MM-DD, entao fatiar e suficiente."""
    if not date_created or len(date_created) < 7:
        return None
    return date_created[:7]


def _custo_fixo_info_do_mes(ano_mes, cache):
    """Custo fixo total (contabil) e receita total do mes de um pedido,
    com cache pra nao recalcular o mesmo mes pra cada pedido da tabela.
    Usado pra ratear o custo fixo por pedido, proporcional a participacao
    de cada um na receita do mes (mesmo criterio usado em /custo-fixo pra
    ratear entre produtos)."""
    if ano_mes is None:
        return {"disponivel": False, "custo_fixo_total": 0.0, "receita_total_mes": 0.0, "mes_usado": None}
    if ano_mes in cache:
        return cache[ano_mes]

    registro = dashboard.custo_fixo_do_mes_com_fallback(ano_mes)
    if registro is None:
        info = {"disponivel": False, "custo_fixo_total": 0.0, "receita_total_mes": 0.0, "mes_usado": None}
    else:
        dados_mes = dashboard.get_dados_do_mes(ano_mes)
        info = {
            "disponivel": True,
            "custo_fixo_total": registro["total_contabil"] or 0.0,
            "receita_total_mes": dados_mes["composicao"]["receita_bruta"] or 0.0,
            "mes_usado": registro["mes_referencia"],
        }
    cache[ano_mes] = info
    return info


def _form_margem(selecionados, limit):
    checkboxes = []
    for cid, label in COMPONENTES_MARGEM:
        marcado = "checked" if cid in selecionados else ""
        checkboxes.append(
            "<label style='margin-right:18px;font-size:0.9em;white-space:nowrap'>"
            f"<input type='checkbox' name='comp' value='{cid}' {marcado} /> {label}</label>"
        )
    return (
        "<div style='border:1px solid #ddd;border-radius:8px;padding:12px;margin:12px 0;max-width:760px'>"
        "<div style='font-weight:bold;margin-bottom:6px'>O que compõe a margem exibida na tabela?</div>"
        "<form method='get' action='/orders'>"
        f"<input type='hidden' name='limit' value='{limit}' />"
        "<input type='hidden' name='custom' value='1' />"
        f"<div style='display:flex;flex-wrap:wrap;gap:6px 0'>{''.join(checkboxes)}</div>"
        "<button type='submit' style='margin-top:8px;padding:6px 16px'>Aplicar</button>"
        "</form>"
        "</div>"
    )


@router.get("/debug/order/{order_id}")
def debug_order(order_id: str):
    """Mostra o JSON bruto do pedido + do custo de frete, pra investigar
    campos como a compensacao do Flex. Uso pontual de depuracao."""
    try:
        order = ml_client.get_order(order_id)
        shipment_id = (order.get("shipping") or {}).get("id")
        shipment_costs = ml_client.get_shipment_costs(shipment_id) if shipment_id else None
        shipment = ml_client.get_shipment(shipment_id) if shipment_id else None
        return {
            "order_status": order.get("status"),
            "shipment_id": shipment_id,
            "shipment_costs": shipment_costs,
            "shipment": shipment,
        }
    except ml_client.MLApiError as exc:
        return JSONResponse(
            {"error": True, "status_code": exc.status_code, "body": exc.body, "url": exc.url},
            status_code=502,
        )
    except RuntimeError as exc:
        return JSONResponse({"error": True, "message": str(exc)}, status_code=401)
    except httpx.HTTPError as exc:
        return JSONResponse({"error": True, "message": f"Falha de rede/conexão: {exc}"}, status_code=502)


@router.get("/debug/payment/{order_id}")
def debug_payment(order_id: str):
    """EXPLORATORIO - primeiro passo da conciliacao de repasses.

    Busca o pedido no ML, pega o(s) payment_id(s) que vem dentro dele, e
    tenta buscar o recurso completo de pagamento na API do Mercado Pago
    (api.mercadopago.com/v1/payments/{id}) usando o MESMO access_token do
    OAuth do ML. Isso ainda nao foi confirmado como funcional - o objetivo
    desta rota e so isso: descobrir se da certo e, se der, ver os campos
    reais (money_release_date, money_release_status, fee_details, etc.)
    antes de construir qualquer logica de conciliacao em cima disso.

    Nao salva nada no banco, nao calcula nada - so retorna o que a API
    responder (ou o erro exato, se der 401/403/404).
    """
    try:
        order = ml_client.get_order(order_id)
    except ml_client.MLApiError as exc:
        return JSONResponse(
            {"error": True, "etapa": "get_order", "status_code": exc.status_code, "body": exc.body, "url": exc.url},
            status_code=502,
        )
    except RuntimeError as exc:
        return JSONResponse({"error": True, "message": str(exc)}, status_code=401)

    payments_no_pedido = order.get("payments") or []
    payment_ids = [p.get("id") for p in payments_no_pedido if p.get("id")]

    resultado_pagamentos = []
    for pid in payment_ids:
        try:
            payment = ml_client.get_payment(pid)
            resultado_pagamentos.append({"payment_id": pid, "ok": True, "payment": payment})
        except ml_client.MLApiError as exc:
            resultado_pagamentos.append(
                {
                    "payment_id": pid,
                    "ok": False,
                    "status_code": exc.status_code,
                    "body": exc.body,
                    "url": exc.url,
                }
            )
        except httpx.HTTPError as exc:
            resultado_pagamentos.append({"payment_id": pid, "ok": False, "erro_rede": str(exc)})

    shipment_id = (order.get("shipping") or {}).get("id")
    lead_time_resultado = None
    if shipment_id:
        try:
            lead_time_resultado = {"ok": True, "shipment": ml_client.get_shipment_lead_time(shipment_id)}
        except ml_client.MLApiError as exc:
            lead_time_resultado = {
                "ok": False,
                "status_code": exc.status_code,
                "body": exc.body,
                "url": exc.url,
            }
        except httpx.HTTPError as exc:
            lead_time_resultado = {"ok": False, "erro_rede": str(exc)}

    return {
        "order_id": order.get("id"),
        "order_status": order.get("status"),
        "shipment_id": shipment_id,
        "lead_time_shipment_x_format_new": lead_time_resultado,
        "payments_resumo_no_pedido": payments_no_pedido,
        "payment_ids_encontrados": payment_ids,
        "resultado_get_payment_mercadopago": resultado_pagamentos,
    }


@router.get("/api/orders")
def api_orders(
    limit: int = Query(20, le=50),
    comp: Optional[List[str]] = Query(None),
    custom: int = Query(0),
):
    """Mesmos dados de /orders em JSON, pro modulo DRE do HUB (Next.js)
    consumir - inclusive o rateio de custo fixo por pedido e o seletor "o
    que compoe a margem exibida", que na pagina HTML (orders_page) so
    existiam embutidos no render. Reaproveita a MESMA logica (mesmas
    funcoes, mesmas constantes COMPONENTES_MARGEM/COMPONENTES_DEFAULT) em
    vez de duplicar o calculo em TypeScript - ver ARCHITECTURE.md.

    Desde 21/07/2026: SO le do banco local (storage.list_orders_dre) -
    nunca chama a API do ML. Quem mantem o banco atualizado e
    app/sync_service.py (rotina automatica a cada 5 min + POST /api/sync
    do botao "Atualizar agora"). Ver GET /api/sync/status pra saber ha
    quanto tempo o dado foi sincronizado pela ultima vez.
    """
    selecionados = set(comp or []) if custom else set(COMPONENTES_DEFAULT)
    custo_fixo_cache: dict = {}

    try:
        tokens = storage.get_tokens()
        seller_id = tokens.get("user_id") if tokens else None
        erp_info = erp.erp_file_info()
        linhas = storage.list_orders_dre(limit=limit)

        resultados = []
        total_receita = 0.0
        total_lucro = 0.0
        contados = 0
        incompletos = 0
        custo_fixo_indisponivel_no_periodo = False

        for row in linhas:
            d = _row_to_dre(row)

            custo_fixo_rateado = None
            custo_fixo_pct = None
            if not d["venda_nula"] and d["lucro_liquido"] is not None:
                info_mes = _custo_fixo_info_do_mes(_mes_de_pedido(d.get("date_created")), custo_fixo_cache)
                if info_mes["disponivel"] and info_mes["receita_total_mes"]:
                    custo_fixo_rateado = round(
                        info_mes["custo_fixo_total"] * (d["receita_bruta"] / info_mes["receita_total_mes"]), 2
                    )
                    custo_fixo_pct = (
                        round((custo_fixo_rateado / d["receita_bruta"]) * 100, 1) if d["receita_bruta"] else None
                    )
                else:
                    custo_fixo_indisponivel_no_periodo = True

            lucro_selecionado = None
            margem_selecionada = None
            margem_status_selecionada = None
            if not d["venda_nula"] and d["lucro_liquido"] is not None:
                valores_componentes = {
                    "comissao_ml": d.get("comissao_ml") or 0.0,
                    "frete_liquido": (d.get("frete") or 0.0) - (d.get("compensacao_flex") or 0.0),
                    "custo_produto": d.get("custo_produto") or 0.0,
                    "imposto": d.get("imposto") or 0.0,
                    "taxas_mp_extra": d.get("taxas_mp_extra") or 0.0,
                    "reembolso": d.get("valor_reembolsado") or 0.0,
                    "custo_fixo_rateado": custo_fixo_rateado or 0.0,
                }
                total_deduzido = sum(v for cid, v in valores_componentes.items() if cid in selecionados)
                lucro_selecionado = round(d["receita_bruta"] - total_deduzido, 2)
                margem_selecionada = (
                    round((lucro_selecionado / d["receita_bruta"]) * 100, 2) if d["receita_bruta"] else None
                )
                margem_status_selecionada = classify_margem(margem_selecionada)

                if d["status"] == "paid":
                    total_receita += d["receita_bruta"]
                    total_lucro += lucro_selecionado
                    contados += 1
            elif d["status"] == "paid" and not d["venda_nula"]:
                incompletos += 1

            resultados.append(
                {
                    **d,
                    "status_label": label_order_status(d["status"]),
                    "custo_fixo_rateado": custo_fixo_rateado,
                    "custo_fixo_pct": custo_fixo_pct,
                    "lucro_selecionado": lucro_selecionado,
                    "margem_selecionada": margem_selecionada,
                    "margem_status_selecionada": margem_status_selecionada,
                }
            )

        margem_geral = round((total_lucro / total_receita) * 100, 2) if total_receita else None

        return {
            "seller_id": seller_id,
            "total": len(linhas),
            "sync": sync_service.get_status(),
            "orders": resultados,
            "erp": erp_info,
            "resumo": {
                "pedidos_pagos_considerados": contados,
                "pedidos_incompletos": incompletos,
                "receita_bruta_total": round(total_receita, 2),
                "lucro_liquido_total": round(total_lucro, 2),
                "margem_liquida_geral": margem_geral,
                "margem_status_geral": classify_margem(margem_geral),
                "custo_fixo_indisponivel_no_periodo": custo_fixo_indisponivel_no_periodo,
            },
            "componentes": {
                "disponiveis": [{"id": cid, "label": label} for cid, label in COMPONENTES_MARGEM],
                "default": sorted(COMPONENTES_DEFAULT),
                "selecionados": sorted(selecionados),
                "custom": bool(custom),
            },
        }
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro interno", "traceback": traceback.format_exc()},
            status_code=500,
        )


@router.get("/api/orders/export")
def api_orders_export(
    limit: int = Query(20, le=50),
    comp: Optional[List[str]] = Query(None),
    custom: int = Query(0),
    formato: str = "xlsx",
):
    """Exporta a tabela de Pedidos (item 4 do modulo financeiro,
    21/07/2026) no formato escolhido na tela - xlsx, csv ou pdf. Reusa
    api_orders() pra montar os dados (mesma formula, inclusive o seletor
    "o que compoe a margem") - so formata o download em
    app/export_service.py."""
    formato = (formato or "xlsx").lower()
    if formato not in _EXPORT_CONTENT_TYPES:
        return JSONResponse({"error": True, "message": "Formato inválido. Use xlsx, csv ou pdf."}, status_code=400)

    payload = api_orders(limit=limit, comp=comp, custom=custom)
    if isinstance(payload, JSONResponse):
        return payload
    try:
        if formato == "xlsx":
            conteudo = export_service.build_orders_xlsx(payload)
        elif formato == "csv":
            conteudo = export_service.build_orders_csv(payload)
        else:
            conteudo = export_service.build_orders_pdf(payload)
        nome_arquivo = f"pedidos-{datetime.now().date().isoformat()}.{formato}"
        return Response(
            content=conteudo,
            media_type=_EXPORT_CONTENT_TYPES[formato],
            headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
        )
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao exportar pedidos", "traceback": traceback.format_exc()},
            status_code=500,
        )


@router.get("/orders", response_class=HTMLResponse)
def orders_page(
    limit: int = Query(20, le=50),
    comp: Optional[List[str]] = Query(None),
    custom: int = Query(0),
):
    # Sem envio explicito do formulario (custom=1), usa a selecao padrao -
    # que reproduz a formula do DRE ja validada. So passa a valer o que o
    # usuario marcou/desmarcou depois que ele envia o formulario (mesmo que
    # tenha desmarcado tudo, o que resulta em lista vazia).
    selecionados = set(comp or []) if custom else set(COMPONENTES_DEFAULT)
    custo_fixo_cache = {}

    # Nao autenticado ainda: /orders continua acessivel (le do banco vazio),
    # mas so faz sentido orientar pro login - nenhuma chamada de API
    # acontece aqui de qualquer forma.
    tokens = storage.get_tokens()
    if not tokens:
        return HTMLResponse(
            "<h1>Não autenticado</h1><p><a href='/login'>Fazer login</a></p>",
            status_code=401,
        )
    seller_id = tokens.get("user_id")

    try:
        erp_info = erp.erp_file_info()
        aviso_erp = ""
        if not erp_info["exists"]:
            aviso_erp = (
                "<p style='color:#a60'>Nenhuma planilha de custos enviada ainda - "
                "<a href='/erp'>enviar agora</a>.</p>"
            )

        linhas = storage.list_orders_dre(limit=limit)
        rows = []
        total_receita = 0.0
        total_lucro = 0.0
        contados = 0
        incompletos = 0
        custo_fixo_indisponivel_no_periodo = False
        for row_db in linhas:
            d = _row_to_dre(row_db)

            # Custo fixo rateado deste pedido: participacao dele na receita
            # do mes (mesmo criterio usado pra ratear entre produtos em
            # /custo-fixo) x o custo fixo total cadastrado pra esse mes (ou
            # o ultimo mes cadastrado, se esse especifico ainda nao tiver).
            info_mes = _custo_fixo_info_do_mes(_mes_de_pedido(d.get("date_created")), custo_fixo_cache)
            custo_fixo_rateado = None
            if not d["venda_nula"] and d["lucro_liquido"] is not None:
                if info_mes["disponivel"] and info_mes["receita_total_mes"]:
                    custo_fixo_rateado = round(
                        info_mes["custo_fixo_total"] * (d["receita_bruta"] / info_mes["receita_total_mes"]), 2
                    )
                else:
                    custo_fixo_indisponivel_no_periodo = True

            valores_componentes = {
                "comissao_ml": d.get("comissao_ml") or 0.0,
                "frete_liquido": (d.get("frete") or 0.0) - (d.get("compensacao_flex") or 0.0),
                "custo_produto": d.get("custo_produto") or 0.0,
                "imposto": d.get("imposto") or 0.0,
                "taxas_mp_extra": d.get("taxas_mp_extra") or 0.0,
                "reembolso": d.get("valor_reembolsado") or 0.0,
                "custo_fixo_rateado": custo_fixo_rateado or 0.0,
            }
            lucro_sel = None
            margem_sel = None
            margem_status_sel = None
            if not d["venda_nula"] and d["lucro_liquido"] is not None:
                total_deduzido = sum(v for cid, v in valores_componentes.items() if cid in selecionados)
                lucro_sel = round(d["receita_bruta"] - total_deduzido, 2)
                margem_sel = round((lucro_sel / d["receita_bruta"]) * 100, 2) if d["receita_bruta"] else None
                margem_status_sel = classify_margem(margem_sel)

            if d["status"] == "paid":
                if lucro_sel is not None:
                    total_receita += d["receita_bruta"]
                    total_lucro += lucro_sel
                    contados += 1
                else:
                    incompletos += 1

            itens_html = "<br/>".join(
                f"{i['quantity']}x {i['title']} (SKU {i['sku']}) - {_fmt(i['unit_price'])}"
                + (f" | custo: {_fmt(i['custo_unit'])}" if i["custo_unit"] is not None else " | <b>custo não encontrado</b>")
                for i in d["items"]
            )

            if d["venda_nula"]:
                # Cancelado/invalido = venda nula, nao entra na conta.
                # Mostra so a referencia, sem calcular nada financeiro.
                status_html = f"<b style='color:#999'>{label_order_status(d['status'])} (não contabilizado)</b>"
                row_style = "color:#999;background:#f5f5f5;text-decoration:line-through"
                rows.append(
                    f"<tr style='{row_style}'>"
                    f"<td>{d['order_id']}</td>"
                    f"<td>{d['date_created']}</td>"
                    f"<td>{status_html}</td>"
                    f"<td>{itens_html}</td>"
                    "<td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td><td>-</td>"
                    "</tr>"
                )
                continue

            frete_html = _fmt(d["frete"]) if not d["frete_erro"] else f"erro: {d['frete_erro']}"
            custo_html = _fmt(d["custo_produto"])
            if d["skus_sem_custo"]:
                custo_html += f" <span style='color:#a60'>(faltando: {', '.join(d['skus_sem_custo'])})</span>"
            compensacao_html = _fmt(d["compensacao_flex"]) if d["compensacao_flex"] else "-"
            if d["is_flex"]:
                compensacao_html += " <span style='color:#888;font-size:0.85em'>(estimado)</span>"

            if d["conciliacao_erro"]:
                taxas_mp_html = f"<span style='color:#a60'>pendente: {d['conciliacao_erro']}</span>"
            elif d["taxas_mp_extra"] is None:
                taxas_mp_html = "-"
            else:
                taxas_mp_html = _fmt(d["taxas_mp_extra"])
                if d["outros_charges_nao_classificados"]:
                    taxas_mp_html += (
                        f" <span style='color:#a60'>(+{len(d['outros_charges_nao_classificados'])} "
                        "cobrança(s) não identificada(s) - ver /debug/payment)</span>"
                    )

            imposto_html = _fmt(d["imposto"])
            reembolso_html = _fmt(d.get("valor_reembolsado")) if d.get("valor_reembolsado") else "-"
            lucro_html = _fmt(lucro_sel)
            if lucro_sel is not None:
                cor = "green" if lucro_sel >= 0 else "red"
                lucro_html = f"<b style='color:{cor}'>{lucro_html}</b>"

            if margem_sel is None:
                margem_html = "-"
            else:
                cor_margem = MARGEM_CORES.get(margem_status_sel, "#000")
                label_margem = MARGEM_LABELS.get(margem_status_sel, "")
                margem_html = f"<b style='color:{cor_margem}'>{margem_sel:.1f}% ({label_margem})</b>"

            if custo_fixo_rateado is None:
                custo_fixo_html = (
                    "<span style='color:#999'>-</span>"
                    if d["venda_nula"] or d["lucro_liquido"] is None
                    else "<span style='color:#a60;font-size:0.85em'>sem cadastro (<a href='/custo-fixo'>cadastrar</a>)</span>"
                )
            else:
                pct_custo_fixo = round((custo_fixo_rateado / d["receita_bruta"]) * 100, 1) if d["receita_bruta"] else None
                pct_txt = "-" if pct_custo_fixo is None else f"{pct_custo_fixo:.1f}%"
                custo_fixo_html = f"{_fmt(custo_fixo_rateado)} <span style='color:#666'>({pct_txt})</span>"

            rows.append(
                "<tr>"
                f"<td>{d['order_id']}</td>"
                f"<td>{d['date_created']}</td>"
                f"<td>{label_order_status(d['status'])}</td>"
                f"<td>{itens_html}</td>"
                f"<td>{_fmt(d['receita_bruta'])}</td>"
                f"<td>{_fmt(d['comissao_ml'])}</td>"
                f"<td>{frete_html}</td>"
                f"<td>{compensacao_html}</td>"
                f"<td>{taxas_mp_html}</td>"
                f"<td>{custo_html}</td>"
                f"<td>{imposto_html}</td>"
                f"<td>{reembolso_html}</td>"
                f"<td>{custo_fixo_html}</td>"
                f"<td>{lucro_html}</td>"
                f"<td>{margem_html}</td>"
                "</tr>"
            )

        table = (
            "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
            "<tr><th>Pedido</th><th>Data</th><th>Status</th><th>Itens</th>"
            "<th>Receita Bruta</th><th>Comissão ML</th><th>Frete (seu custo)</th>"
            "<th>Compensação Flex</th><th>Taxas MP extra</th><th>Custo Produto</th>"
            f"<th>Imposto ({settings.TAX_RATE * 100:.0f}%)</th>"
            "<th>Reembolso</th>"
            "<th>Custo Fixo (rateado)</th>"
            "<th>Lucro Líquido</th><th>Margem Líquida</th></tr>"
            + "".join(rows)
            + "</table>"
        )

        margem_geral = round((total_lucro / total_receita) * 100, 2) if total_receita else None
        cor_geral = "green" if total_lucro >= 0 else "red"
        status_geral = classify_margem(margem_geral)
        cor_margem_geral = MARGEM_CORES.get(status_geral, "#000")
        label_margem_geral = MARGEM_LABELS.get(status_geral, "-")
        resumo_incompletos = (
            f"<p style='color:#a60'>{incompletos} pedido(s) pagos ficaram fora do resumo - "
            "falta custo de algum SKU, deu erro no frete, ou a conciliação com o pagamento "
            "ainda não foi confirmada (veja a coluna 'Taxas MP extra' de cada linha).</p>"
            if incompletos
            else ""
        )
        componentes_selecionados_txt = ", ".join(
            label for cid, label in COMPONENTES_MARGEM if cid in selecionados
        ) or "nenhum (lucro = receita bruta)"
        resumo = (
            "<div style='border:1px solid #ccc;padding:12px;margin:12px 0;max-width:480px'>"
            f"<p>Pedidos pagos considerados: <b>{contados}</b></p>"
            f"<p>Receita bruta total: <b>{_fmt(round(total_receita, 2))}</b></p>"
            f"<p>Lucro líquido total: <b style='color:{cor_geral}'>{_fmt(round(total_lucro, 2))}</b></p>"
            f"<p>Margem líquida geral: <b style='color:{cor_margem_geral}'>"
            f"{'-' if margem_geral is None else f'{margem_geral:.1f}% ({label_margem_geral})'}</b></p>"
            f"<p style='font-size:0.8em;color:#666'>Descontado do lucro: {componentes_selecionados_txt}.</p>"
            "</div>"
            f"{resumo_incompletos}"
        )
        aviso_custo_fixo = (
            "<p style='color:#a60'>Nenhum custo fixo cadastrado ainda pros meses desses pedidos - "
            "a coluna 'Custo Fixo (rateado)' vai ficar em branco até você cadastrar em "
            "<a href='/custo-fixo'>/custo-fixo</a>.</p>"
            if custo_fixo_indisponivel_no_periodo
            else ""
        )
        form_margem = _form_margem(selecionados, limit)
        legenda = (
            "<p style='font-size:0.85em;color:#555'>"
            f"<span style='color:{MARGEM_CORES['saudavel']}'>&#9632; Saudável (a partir de 12,01%)</span> &nbsp; "
            f"<span style='color:{MARGEM_CORES['atencao']}'>&#9632; Atenção (8% a 12%)</span> &nbsp; "
            f"<span style='color:{MARGEM_CORES['critica']}'>&#9632; Crítica (abaixo de 8%, 0% ou negativa)</span>"
            "</p>"
        )

        return HTMLResponse(
            "<head><meta http-equiv='refresh' content='60'></head>"
            f"<h1>Pedidos recentes (seller_id: {seller_id})</h1>"
            f"<p style='color:#666'>{_fmt_sync_status()} - lido direto do banco local "
            "(instantâneo); essa página recarrega sozinha a cada 60s só relendo o banco, "
            "sem gastar chamada de API.</p>"
            f"<p>Total de pedidos salvos no banco: {len(linhas)}</p>"
            f"{aviso_erp}"
            f"{legenda}"
            f"{form_margem}"
            f"{aviso_custo_fixo}"
            f"{resumo}"
            f"{table}"
            "<p style='margin-top:12px'><a href='/api/orders'>Ver como JSON</a> | "
            "<a href='/erp'>Atualizar custos do ERP</a> | "
            "<a href='/custo-fixo'>Custo Fixo e Ponto de Equilíbrio</a> | "
            f"<a href='/sync?next=/orders%3Flimit%3D{limit}'>Sincronizar agora com o Mercado Livre</a> | "
            f"<a href='/api/orders/export?limit={limit}&formato=xlsx'>Exportar Excel</a> | "
            f"<a href='/api/orders/export?limit={limit}&formato=csv'>CSV</a> | "
            f"<a href='/api/orders/export?limit={limit}&formato=pdf'>PDF</a></p>"
        )
    except Exception:
        return HTMLResponse(
            "<h1>Erro interno ao montar a página</h1>"
            "<p>Copie o texto abaixo e manda de volta pra eu corrigir:</p>"
            f"<pre>{traceback.format_exc()}</pre>",
            status_code=500,
        )
