"""
Rotas da aba de conciliacao de repasses (Etapa 7).

Objetivo: responder "o dinheiro de cada venda ja caiu ou ainda esta
retido, e por quanto exatamente" - usando dados reais de
api.mercadopago.com/v1/payments/{id} (money_release_status,
money_release_date, charges_details), confirmados com um pedido real em
05/07/2026 (ver CONTEXT.md).

/repasses          -> lista: o que ja foi recebido x o que ainda esta
                       pendente, com totais.
/repasses/{order_id} -> detalhe de 1 pedido: valor a ser repassado, data
                       (estimada, se pendente, ou real, se ja liberado),
                       taxas descontadas.

Igual /orders e /dashboard, sincroniza com os pedidos recentes da API do
ML antes de ler do banco - mas SEM auto-refresh automatico via meta tag,
porque a conciliacao gasta uma chamada extra na API do Mercado Pago por
pedido pendente a cada sincronizacao (ainda nao sabemos o limite de uso
dessa API, entao preferimos atualizar so quando o usuario pedir).
"""
import json
import traceback
from datetime import datetime

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse, JSONResponse

from . import erp, ml_client, storage, sync_service
from .dre import extract_order_financials
from .labels import label_order_status, label_shipment_status, label_shipment_substatus

router = APIRouter()


def _fmt(v):
    if v is None:
        return "-"
    return f"R$ {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _parse_dt(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


def _dias_desde(date_str):
    dt = _parse_dt(date_str)
    if not dt:
        return None
    agora = datetime.now(dt.tzinfo) if dt.tzinfo else datetime.now()
    return (agora - dt).days


def _fmt_data_br(date_str):
    dt = _parse_dt(date_str)
    if not dt:
        return "-"
    return dt.strftime("%d/%m/%Y")


def _fmt_sync_status():
    """Mesmo texto 'Atualizado ha X min' usado em /orders e /dashboard -
    reimplementado aqui (em vez de importar de orders.py) so pra nao criar
    import circular (orders.py nao depende de conciliacao_routes.py)."""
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


def _linha_pendente(r):
    dias = _dias_desde(r.get("date_created"))
    alerta = ""
    if dias is not None and dias > 30:
        alerta = (
            " <span style='color:#c0392b;font-weight:bold'>"
            "&#9888; pendente há mais tempo que o comum - vale checar mediação/devolução</span>"
        )
    prazo_html = "-"
    if r.get("prazo_entrega_estourado"):
        prazo_html = "<b style='color:#c0392b'>&#9888; ESTOURADO</b>"
    elif r.get("estimated_delivery_date"):
        prazo_html = f"dentro do prazo (promessa: {_fmt_data_br(r.get('estimated_delivery_date'))})"
    return (
        "<tr>"
        f"<td><a href='/repasses/{r['order_id']}'>{r['order_id']}</a></td>"
        f"<td>{_fmt_data_br(r.get('date_created'))}</td>"
        f"<td>{dias if dias is not None else '-'} dia(s){alerta}</td>"
        f"<td>{_fmt(r.get('net_received_amount'))}</td>"
        f"<td>{_fmt_data_br(r.get('money_release_date'))} <span style='color:#888;font-size:0.85em'>(previsão)</span></td>"
        f"<td>{prazo_html}</td>"
        f"<td>{_fmt(r.get('taxas_mp_extra'))}</td>"
        "</tr>"
    )


def _linha_recebido(r):
    return (
        "<tr>"
        f"<td><a href='/repasses/{r['order_id']}'>{r['order_id']}</a></td>"
        f"<td>{_fmt_data_br(r.get('date_created'))}</td>"
        f"<td>{_fmt_data_br(r.get('money_release_date'))}</td>"
        f"<td>{_fmt(r.get('net_received_amount'))}</td>"
        f"<td>{_fmt(r.get('taxas_mp_extra'))}</td>"
        "</tr>"
    )


def _linha_erro(r):
    return (
        "<tr>"
        f"<td><a href='/repasses/{r['order_id']}'>{r['order_id']}</a></td>"
        f"<td>{_fmt_data_br(r.get('date_created'))}</td>"
        f"<td style='color:#c0392b'>{r.get('conciliacao_erro')}</td>"
        "</tr>"
    )


def _linha_atrasado(r):
    dias = _dias_desde(r.get("date_created"))
    return (
        "<tr>"
        f"<td><a href='/repasses/{r['order_id']}'>{r['order_id']}</a></td>"
        f"<td>{_fmt_data_br(r.get('date_created'))}</td>"
        f"<td>{_fmt_data_br(r.get('estimated_delivery_date'))}</td>"
        f"<td>{label_shipment_status(r.get('shipment_status'))} / {label_shipment_substatus(r.get('shipment_substatus'))}</td>"
        f"<td>{dias if dias is not None else '-'} dia(s)</td>"
        f"<td>{_fmt(r.get('net_received_amount'))}</td>"
        "</tr>"
    )


@router.get("/repasses", response_class=HTMLResponse)
def repasses_page(limit: int = Query(30, le=50), sync: int = Query(0)):
    # Desde 21/07/2026 (ver CONTEXT.md): SO le do banco local, nunca chama
    # a API aqui - quem mantem o banco atualizado e a sincronizacao em
    # background (automatica a cada 5 min + botao "Sincronizar agora"
    # abaixo, que usa /sync). O parametro `sync` continua aceito por
    # compatibilidade com links antigos, mas nao dispara mais nada aqui
    # dentro (nao bloqueia a pagina esperando a API do Mercado Pago).
    try:
        pendentes = storage.list_repasses(status_filtro="pending", limit=200)
        recebidos = storage.list_repasses(status_filtro="released", limit=100)
        erros = storage.list_repasses_erro(limit=100)
        atrasados = storage.list_repasses_atrasados(limit=100)
        totais = storage.get_repasses_totais()
    except Exception:
        return HTMLResponse(
            f"<h1>Erro ao montar a página</h1><pre>{traceback.format_exc()}</pre>",
            status_code=500,
        )

    pendentes.sort(key=lambda r: _dias_desde(r.get("date_created")) or 0, reverse=True)

    cards = (
        "<div style='display:flex;gap:16px;margin:16px 0;flex-wrap:wrap'>"
        "<div style='border:1px solid #ddd;border-radius:8px;padding:14px;min-width:200px'>"
        "<div style='font-size:0.85em;color:#666'>Já recebido (liberado)</div>"
        f"<div style='font-size:1.4em;font-weight:bold;color:#1a7f37'>{_fmt(totais['total_recebido'])}</div>"
        f"<div style='font-size:0.8em;color:#888'>{totais['qtd_recebidos']} pedido(s)</div>"
        "</div>"
        "<div style='border:1px solid #ddd;border-radius:8px;padding:14px;min-width:200px'>"
        "<div style='font-size:0.85em;color:#666'>A receber (ainda retido no MP)</div>"
        f"<div style='font-size:1.4em;font-weight:bold;color:#b8860b'>{_fmt(totais['total_a_receber'])}</div>"
        f"<div style='font-size:0.8em;color:#888'>{totais['qtd_a_receber']} pedido(s)</div>"
        "</div>"
        + (
            "<div style='border:1px solid #c0392b;border-radius:8px;padding:14px;min-width:200px;background:#fdecea'>"
            "<div style='font-size:0.85em;color:#666'>&#9888; Prazo de entrega estourado, dinheiro retido</div>"
            f"<div style='font-size:1.4em;font-weight:bold;color:#c0392b'>{totais['qtd_atrasados']}</div>"
            "<div style='font-size:0.8em;color:#888'>pedido(s) - ver seção abaixo</div>"
            "</div>"
            if totais.get("qtd_atrasados")
            else ""
        )
        + (
            "<div style='border:1px solid #c0392b;border-radius:8px;padding:14px;min-width:200px;background:#fdecea'>"
            "<div style='font-size:0.85em;color:#666'>Sem conciliação confirmada</div>"
            f"<div style='font-size:1.4em;font-weight:bold;color:#c0392b'>{totais['qtd_erro']}</div>"
            "<div style='font-size:0.8em;color:#888'>pedido(s) - ver seção de erros abaixo</div>"
            "</div>"
            if totais["qtd_erro"]
            else ""
        )
        + "</div>"
    )

    tabela_pendentes = (
        "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
        "<tr><th>Pedido</th><th>Data da venda</th><th>Dias desde a venda</th>"
        "<th>Valor líquido previsto</th><th>Previsão de liberação</th>"
        "<th>Prazo de entrega</th><th>Taxas MP extra</th></tr>"
        + "".join(_linha_pendente(r) for r in pendentes)
        + "</table>"
        if pendentes
        else "<p style='color:#888'>Nenhum pedido com repasse pendente no momento.</p>"
    )

    bloco_atrasados = ""
    if atrasados:
        bloco_atrasados = (
            "<div style='border:1px solid #c0392b;border-radius:8px;padding:14px;margin:16px 0;background:#fdecea'>"
            "<h2 style='margin-top:0;color:#c0392b'>&#9888; Prazo de entrega estourado com dinheiro retido</h2>"
            "<p style='color:#666'>A data prometida de entrega ao comprador já passou e o Mercado Pago "
            "ainda não liberou o dinheiro dessas vendas. Vale checar se houve atraso no envio, "
            "extravio ou mediação aberta.</p>"
            "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
            "<tr><th>Pedido</th><th>Data da venda</th><th>Prazo prometido</th>"
            "<th>Status do envio</th><th>Dias desde a venda</th><th>Valor retido</th></tr>"
            + "".join(_linha_atrasado(r) for r in atrasados)
            + "</table>"
            "</div>"
        )

    tabela_recebidos = (
        "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
        "<tr><th>Pedido</th><th>Data da venda</th><th>Data em que caiu</th>"
        "<th>Valor líquido recebido</th><th>Taxas MP extra</th></tr>"
        + "".join(_linha_recebido(r) for r in recebidos)
        + "</table>"
        if recebidos
        else "<p style='color:#888'>Nenhum pedido liberado ainda no histórico salvo.</p>"
    )

    bloco_erros = ""
    if erros:
        bloco_erros = (
            "<h2 style='margin-top:32px;color:#c0392b'>Sem conciliação confirmada</h2>"
            "<p style='color:#666'>Não consegui buscar o pagamento desses pedidos na API do "
            "Mercado Pago (erro de rede, permissão, ou pedido sem payment_id). O lucro líquido "
            "desses pedidos NÃO está sendo mostrado em lugar nenhum até isso ser resolvido.</p>"
            "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
            "<tr><th>Pedido</th><th>Data da venda</th><th>Erro</th></tr>"
            + "".join(_linha_erro(r) for r in erros)
            + "</table>"
        )

    return HTMLResponse(
        f"<h1>Conciliação de repasses</h1>"
        f"<p style='color:#666'>{_fmt_sync_status()} - lido direto do banco local "
        f"(instantâneo), verificando os {limit} pedidos mais recentes salvos.</p>"
        f"{cards}"
        f"{bloco_atrasados}"
        "<h2>A receber</h2>"
        "<p style='color:#666'>Dinheiro que já foi calculado mas o Mercado Pago ainda não "
        "liberou pra sua conta.</p>"
        f"{tabela_pendentes}"
        "<h2 style='margin-top:32px'>Já recebido</h2>"
        f"{tabela_recebidos}"
        f"{bloco_erros}"
        f"<p style='margin-top:16px'><a href='/sync?next=/repasses%3Flimit%3D{limit}'>Sincronizar agora com o Mercado Livre</a> | "
        "<a href='/orders'>Ver tabela de pedidos (DRE)</a> | <a href='/dashboard'>Dashboard</a> | "
        "<a href='/'>Voltar</a></p>"
    )


@router.get("/repasses/{order_id}", response_class=HTMLResponse)
def repasse_detalhe(order_id: str, sync: int = Query(0)):
    if sync:
        try:
            order = ml_client.get_order(order_id)
            product_costs = erp.load_product_costs()
            existing = storage.get_order_dre(order.get("id"))
            d = extract_order_financials(order, product_costs, existing_dre=existing)
            storage.save_order_dre(d)
        except Exception as exc:
            return HTMLResponse(
                f"<h1>Erro ao sincronizar o pedido {order_id}</h1><pre>{exc}</pre>"
                f"<p><a href='/repasses/{order_id}'>Tentar ver sem sincronizar</a></p>",
                status_code=502,
            )

    r = storage.get_order_dre(order_id)
    if not r:
        return HTMLResponse(
            f"<h1>Pedido {order_id} ainda não está no banco local</h1>"
            f"<p><a href='/repasses/{order_id}?sync=1'>Buscar agora na API</a> ou "
            "<a href='/repasses'>voltar pra lista</a>.</p>",
            status_code=404,
        )

    try:
        itens = json.loads(r.get("items_json") or "[]")
    except Exception:
        itens = []
    try:
        outros_charges = json.loads(r.get("outros_charges_json") or "[]")
    except Exception:
        outros_charges = []

    itens_html = "".join(
        f"<tr><td>{i.get('quantity')}x {i.get('title')}</td><td>SKU {i.get('sku')}</td>"
        f"<td>{_fmt(i.get('unit_price'))}</td><td>{_fmt(i.get('custo_unit'))}</td></tr>"
        for i in itens
    )

    if r.get("venda_nula"):
        status_repasse = "<b style='color:#999'>Venda nula (cancelada/inválida) - não gera repasse</b>"
    elif r.get("conciliacao_erro"):
        status_repasse = f"<b style='color:#c0392b'>Conciliação não confirmada: {r['conciliacao_erro']}</b>"
    elif r.get("money_release_status") == "released":
        status_repasse = (
            f"<b style='color:#1a7f37'>Recebido</b> em {_fmt_data_br(r.get('money_release_date'))}"
        )
    elif r.get("money_release_status") == "pending":
        dias = _dias_desde(r.get("date_created"))
        previsao = _fmt_data_br(r.get("money_release_date"))
        status_repasse = (
            f"<b style='color:#b8860b'>Ainda pendente</b> - vendido há {dias if dias is not None else '?'} dia(s). "
            f"Previsão de liberação informada pelo Mercado Pago: <b>{previsao}</b> "
            "<span style='font-size:0.85em;color:#888'>(é uma previsão calculada pela API, pode mudar)</span>."
        )
    else:
        status_repasse = "<b style='color:#888'>Sem informação de conciliação ainda</b>"

    bloco_nao_classificados = ""
    if outros_charges:
        linhas = "".join(
            f"<li>{json.dumps(c, ensure_ascii=False)}</li>" for c in outros_charges
        )
        bloco_nao_classificados = (
            "<div style='border:1px solid #c0392b;border-radius:8px;padding:12px;margin-top:16px;background:#fdecea'>"
            "<b style='color:#c0392b'>Cobrança(s) no pagamento que o sistema não sabe classificar:</b>"
            f"<ul>{linhas}</ul>"
            "<p style='font-size:0.85em'>Essas cobranças NÃO foram descontadas do lucro líquido "
            "(pra não descontar errado sem confirmar o que são). Confira manualmente.</p>"
            "</div>"
        )

    bloco_prazo = ""
    if r.get("money_release_status") == "pending":
        if r.get("prazo_entrega_estourado"):
            bloco_prazo = (
                "<div style='border:1px solid #c0392b;border-radius:8px;padding:12px;margin:12px 0;"
                "max-width:520px;background:#fdecea'>"
                "<b style='color:#c0392b'>&#9888; Prazo de entrega estourado</b>"
                f"<p>Prometido ao comprador para {_fmt_data_br(r.get('estimated_delivery_date'))}, "
                f"status atual do envio: {label_shipment_status(r.get('shipment_status'))} / "
                f"{label_shipment_substatus(r.get('shipment_substatus'))}. "
                "E o dinheiro ainda não foi liberado.</p>"
                "</div>"
            )
        elif r.get("estimated_delivery_date"):
            bloco_prazo = (
                "<p style='color:#666'>Prazo de entrega prometido ao comprador: "
                f"{_fmt_data_br(r.get('estimated_delivery_date'))} "
                f"(status do envio: {label_shipment_status(r.get('shipment_status'))} / "
                f"{label_shipment_substatus(r.get('shipment_substatus'))}) "
                "- dentro do prazo.</p>"
            )
        elif r.get("lead_time_erro"):
            bloco_prazo = (
                f"<p style='color:#a60'>Não consegui verificar o prazo de entrega: {r['lead_time_erro']}</p>"
            )

    return HTMLResponse(
        f"<h1>Pedido {order_id}</h1>"
        f"<p>Status do pedido: {label_order_status(r.get('status'))} | Data da venda: {_fmt_data_br(r.get('date_created'))}</p>"
        f"<div style='border:1px solid #ccc;border-radius:8px;padding:14px;max-width:520px;margin:12px 0'>"
        f"<p style='font-size:1.1em'>{status_repasse}</p>"
        f"<p>Valor líquido {'recebido' if r.get('money_release_status') == 'released' else 'previsto'}: "
        f"<b>{_fmt(r.get('net_received_amount'))}</b></p>"
        f"<p>Payment ID: {r.get('payment_id') or '-'}</p>"
        f"<p>Valor reembolsado ao comprador: {_fmt(r.get('valor_reembolsado'))}</p>"
        "</div>"
        f"{bloco_prazo}"
        "<h2>Composição do DRE</h2>"
        "<table border='1' cellpadding='6' style='border-collapse:collapse;max-width:420px'>"
        f"<tr><td>Receita bruta</td><td>{_fmt(r.get('receita_bruta'))}</td></tr>"
        f"<tr><td>Comissão ML</td><td>-{_fmt(r.get('comissao_ml'))}</td></tr>"
        f"<tr><td>Frete</td><td>-{_fmt(r.get('frete'))}</td></tr>"
        f"<tr><td>Compensação Flex</td><td>+{_fmt(r.get('compensacao_flex'))}</td></tr>"
        f"<tr><td>Taxas MP extra (mp_processing_fee, financiamento, etc.)</td><td>-{_fmt(r.get('taxas_mp_extra'))}</td></tr>"
        f"<tr><td>Custo do produto</td><td>-{_fmt(r.get('custo_produto'))}</td></tr>"
        f"<tr><td>Imposto</td><td>-{_fmt(r.get('imposto'))}</td></tr>"
        f"<tr><td>Reembolso ao comprador</td><td>-{_fmt(r.get('valor_reembolsado'))}</td></tr>"
        f"<tr><td><b>Lucro líquido</b></td><td><b>{_fmt(r.get('lucro_liquido'))}</b></td></tr>"
        "</table>"
        f"{bloco_nao_classificados}"
        "<h2 style='margin-top:24px'>Itens</h2>"
        "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
        "<tr><th>Item</th><th>SKU</th><th>Preço unit.</th><th>Custo unit.</th></tr>"
        f"{itens_html}"
        "</table>"
        f"<p style='margin-top:16px'><a href='/repasses/{order_id}?sync=1'>Forçar re-sincronizar este pedido</a> | "
        f"<a href='/debug/payment/{order_id}'>Ver JSON bruto do pagamento</a> | "
        "<a href='/repasses'>Voltar pra lista</a></p>"
    )


def _enrich_row(r: dict) -> dict:
    """Acrescenta campos calculados/traduzidos (nunca sobrescreve os
    originais) - usado so pelo endpoint JSON, a versao HTML continua
    calculando isso inline como sempre fez."""
    enriched = dict(r)
    enriched["dias_desde_venda"] = _dias_desde(r.get("date_created"))
    enriched["order_status_label"] = label_order_status(r.get("status"))
    enriched["shipment_status_label"] = label_shipment_status(r.get("shipment_status"))
    enriched["shipment_substatus_label"] = label_shipment_substatus(r.get("shipment_substatus"))
    return enriched


@router.get("/api/repasses")
def api_repasses(limit: int = Query(30, le=50), sync: int = Query(0)):
    """Mesmos dados de /repasses em JSON, pro modulo Repasse ML do HUB
    (Next.js) consumir. Reaproveita as mesmas queries de storage.py - nao
    duplica nenhuma logica de conciliacao.

    Desde 21/07/2026: SO le do banco local, nunca chama a API aqui dentro
    (`sync` aceito por compatibilidade, mas ignorado - ver CONTEXT.md).
    Quem mantem o banco atualizado e app/sync_service.py.
    """
    try:
        pendentes = storage.list_repasses(status_filtro="pending", limit=200)
        recebidos = storage.list_repasses(status_filtro="released", limit=100)
        erros = storage.list_repasses_erro(limit=100)
        atrasados = storage.list_repasses_atrasados(limit=100)
        totais = storage.get_repasses_totais()
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao montar a página", "traceback": traceback.format_exc()},
            status_code=500,
        )

    pendentes.sort(key=lambda r: _dias_desde(r.get("date_created")) or 0, reverse=True)

    return {
        "aviso_sync": None,
        "sync_status": sync_service.get_status(),
        "atualizado_em": datetime.now().isoformat(),
        "totais": totais,
        "pendentes": [_enrich_row(r) for r in pendentes],
        "recebidos": [_enrich_row(r) for r in recebidos],
        "erros": [_enrich_row(r) for r in erros],
        "atrasados": [_enrich_row(r) for r in atrasados],
    }
