"""
Extracao e calculo do DRE de um pedido, a partir do JSON de order do ML.

Regra final:
Receita Bruta (-) Comissao ML (-) Frete (+) Compensacao Flex (-) Custo do
Produto (-) Imposto (X% sobre a receita bruta) (=) Lucro Liquido
"""
import asyncio
from datetime import datetime

import httpx

from . import ml_client
from .config import settings

# Confirmado na documentacao oficial do Mercado Envios 2 em 19/07/2026
# (developers.mercadolivre.com.br/pt_br/mercado-envios-2): 'delivered' e o
# status final que marca entrega concluida (substatus null, irreversivel).
# AINDA NAO visto um exemplo real 'delivered' nesta conta especifica - so
# 'ready_to_ship'/'invoice_pending' foi confirmado ate agora. Conferir se
# bate quando aparecer o primeiro pedido entregue.
STATUS_ENTREGUE = {"delivered"}


STATUS_VENDA_VALIDA = {"paid"}
STATUS_VENDA_NULA = {"cancelled", "invalid"}

# Faixas de saude da margem liquida.
MARGEM_SAUDAVEL_MIN = 12.01
MARGEM_ATENCAO_MIN = 8.0


# Mapeia o campo bruto 'logistic_type' do shipment pro nome que o
# vendedor reconhece no Mercado Livre. 'self_service' = Flex; os demais
# valores sao os observados na API (cross_docking = Coleta/Agencia,
# fulfillment = Full, drop_off/xd_drop_off = Correios/Agencia).
CANAL_LABELS = {
    "self_service": "Flex",
    "fulfillment": "Full",
    "cross_docking": "Coleta",
    "drop_off": "Correios/Agencia",
    "xd_drop_off": "Correios/Agencia",
    None: "Nao identificado",
}


def classify_canal(logistic_type):
    """Nome amigavel do canal de envio a partir do 'logistic_type' bruto."""
    return CANAL_LABELS.get(logistic_type, logistic_type or "Nao identificado")


def classify_margem(margem_pct):
    """Classifica a margem liquida em 'saudavel', 'atencao' ou 'critica'."""
    if margem_pct is None:
        return None
    if margem_pct >= MARGEM_SAUDAVEL_MIN:
        return "saudavel"
    if margem_pct >= MARGEM_ATENCAO_MIN:
        return "atencao"
    return "critica"


def _classificar_charges(charges_details: list) -> dict:
    """Separa as 'charges_details' de um pagamento (API do Mercado Pago) em
    3 baldes, com base no que foi CONFIRMADO com um pedido real em
    05/07/2026 (pedido 2000017265752288, pago com saldo Mercado Pago):

    - type == 'shipping' -> e o mesmo frete que ja calculamos via
      /shipments/{id}/costs. Nao soma de novo (dobraria o desconto), so
      fica disponivel pra conferencia futura.
    - type == 'fee' com name == 'ml_sale_fee' -> e a mesma comissao que ja
      vem em order_items[].sale_fee. Idem, so pra conferencia.
    - type == 'fee' com qualquer OUTRO name (ex.: mp_processing_fee,
      mp_financing_1x_fee) -> taxa do proprio Mercado Pago que NAO aparecia
      em lugar nenhum do calculo antigo. Essa e a que passa a ser descontada
      no lucro liquido.
    - qualquer 'type' diferente de 'shipping'/'fee' (ainda nao visto em
      nenhum pedido real) -> nao classifica automaticamente, guarda em
      'nao_classificados' pra aparecer na tela em vez de ser ignorado ou
      descontado errado.
    """
    frete_charge = 0.0
    ml_sale_fee_charge = 0.0
    taxas_extra = 0.0
    nao_classificados = []
    for c in charges_details or []:
        tipo = c.get("type")
        nome = c.get("name")
        valor = (c.get("amounts") or {}).get("original") or 0.0
        if tipo == "shipping":
            frete_charge += valor
        elif tipo == "fee" and nome == "ml_sale_fee":
            ml_sale_fee_charge += valor
        elif tipo == "fee":
            taxas_extra += valor
        else:
            nao_classificados.append(c)
    return {
        "frete_charge": round(frete_charge, 2),
        "ml_sale_fee_charge": round(ml_sale_fee_charge, 2),
        "taxas_mp_extra": round(taxas_extra, 2),
        "nao_classificados": nao_classificados,
    }


def extract_payment_conciliacao(order: dict) -> dict:
    """Busca o(s) pagamento(s) do pedido na API do Mercado Pago
    (api.mercadopago.com/v1/payments/{id}, endpoint separado da API do ML,
    confirmado funcionando com o mesmo access_token do OAuth do ML em
    05/07/2026) e devolve os dados de conciliacao: taxas extras nao
    descontadas antes, status/data de liberacao do dinheiro e valor liquido.

    Pedido pode ter mais de um payment_id (raro, ex: compra em carrinho com
    pagamento dividido). Nesse caso soma as taxas extra de todos, e so
    considera o dinheiro 'released' se TODOS os pagamentos tiverem sido
    liberados - senao fica 'pending' sem data unica de liberacao.
    """
    payments_ref = order.get("payments") or []
    payment_ids = [p.get("id") for p in payments_ref if p.get("id")]
    if not payment_ids:
        return {"conciliacao_erro": "Pedido sem payment_id em 'payments'"}

    taxas_extra_total = 0.0
    reembolsado_total = 0.0
    net_received_total = 0.0
    nao_classificados_total = []
    statuses = []
    release_dates = []
    ultimo_payment_id = None
    erros = []

    for pid in payment_ids:
        try:
            payment = ml_client.get_payment(pid)
        except Exception as exc:
            erros.append(f"payment {pid}: {exc}")
            continue

        ultimo_payment_id = pid
        classificado = _classificar_charges(payment.get("charges_details"))
        taxas_extra_total += classificado["taxas_mp_extra"]
        nao_classificados_total.extend(classificado["nao_classificados"])
        reembolsado_total += payment.get("transaction_amount_refunded") or 0.0
        net_received_total += (payment.get("transaction_details") or {}).get("net_received_amount") or 0.0

        status = payment.get("money_release_status")
        statuses.append(status)
        if payment.get("money_release_date"):
            release_dates.append(payment["money_release_date"])

    if not statuses:
        # nenhum payment_id resolveu (erro de rede/permissao em todos)
        return {"conciliacao_erro": "; ".join(erros) or "Falha ao buscar pagamento(s)"}

    # CORRIGIDO em 19/07/2026: confirmado com pedido real que a API manda
    # 'money_release_date' MESMO quando 'money_release_status' ainda e
    # 'pending' - nesse caso e a data PREVISTA de liberacao (ex.: pagamento
    # aprovado 19/07, money_release_date 16/08 - a API ja calcula a
    # previsao na hora da aprovacao). So fica None se a API realmente nao
    # mandou nenhuma data em nenhum dos pagamentos do pedido. Quando todos
    # os pagamentos estao 'released', a data reflete a liberacao real.
    if all(s == "released" for s in statuses):
        money_release_status = "released"
    else:
        money_release_status = "pending"
    money_release_date = max(release_dates) if release_dates else None

    return {
        "payment_id": ultimo_payment_id,
        "taxas_mp_extra": round(taxas_extra_total, 2),
        "money_release_status": money_release_status,
        "money_release_date": money_release_date,
        "net_received_amount": round(net_received_total, 2),
        "valor_reembolsado": round(reembolsado_total, 2),
        "outros_charges_nao_classificados": nao_classificados_total,
        "conciliacao_erro": "; ".join(erros) if erros else None,
    }


async def extract_payment_conciliacao_async(client, order: dict) -> dict:
    """Mesma logica de extract_payment_conciliacao, so que buscando os
    pagamentos do pedido em paralelo (asyncio.gather) em vez de um de cada
    vez - usada so pela sincronizacao em background. Nao muda nenhuma
    regra de calculo, so a forma como os dados chegam."""
    payments_ref = order.get("payments") or []
    payment_ids = [p.get("id") for p in payments_ref if p.get("id")]
    if not payment_ids:
        return {"conciliacao_erro": "Pedido sem payment_id em 'payments'"}

    async def _buscar(pid):
        try:
            return pid, await ml_client.async_get_payment(client, pid), None
        except Exception as exc:
            return pid, None, exc

    resultados = await asyncio.gather(*(_buscar(pid) for pid in payment_ids))

    taxas_extra_total = 0.0
    reembolsado_total = 0.0
    net_received_total = 0.0
    nao_classificados_total = []
    statuses = []
    release_dates = []
    ultimo_payment_id = None
    erros = []

    for pid, payment, exc in resultados:
        if exc is not None:
            erros.append(f"payment {pid}: {exc}")
            continue
        ultimo_payment_id = pid
        classificado = _classificar_charges(payment.get("charges_details"))
        taxas_extra_total += classificado["taxas_mp_extra"]
        nao_classificados_total.extend(classificado["nao_classificados"])
        reembolsado_total += payment.get("transaction_amount_refunded") or 0.0
        net_received_total += (payment.get("transaction_details") or {}).get("net_received_amount") or 0.0

        status = payment.get("money_release_status")
        statuses.append(status)
        if payment.get("money_release_date"):
            release_dates.append(payment["money_release_date"])

    if not statuses:
        return {"conciliacao_erro": "; ".join(erros) or "Falha ao buscar pagamento(s)"}

    if all(s == "released" for s in statuses):
        money_release_status = "released"
    else:
        money_release_status = "pending"
    money_release_date = max(release_dates) if release_dates else None

    return {
        "payment_id": ultimo_payment_id,
        "taxas_mp_extra": round(taxas_extra_total, 2),
        "money_release_status": money_release_status,
        "money_release_date": money_release_date,
        "net_received_amount": round(net_received_total, 2),
        "valor_reembolsado": round(reembolsado_total, 2),
        "outros_charges_nao_classificados": nao_classificados_total,
        "conciliacao_erro": "; ".join(erros) if erros else None,
    }


def extract_lead_time_alert(shipment_id) -> dict:
    """Busca o shipment no formato 'novo' (header x-format-new) pra pegar o
    prazo de entrega prometido ao comprador (lead_time.estimated_delivery_
    time.date) e o status atual do envio. Confirmado com pedido real em
    19/07/2026 (pedido 2000017488211768, ainda nao despachado): o campo
    vem populado ja na criacao do envio (estimated_delivery_time.date =
    "2026-07-21..." pro pedido criado em 19/07). Os campos
    'estimated_delivery_limit'/'estimated_delivery_final' vieram nulos
    nesse exemplo (pedido ainda nao despachado) - podem so preencher depois
    do despacho; ainda nao confirmado.
    """
    try:
        shipment = ml_client.get_shipment_lead_time(shipment_id)
    except Exception as exc:
        return {"lead_time_erro": str(exc)}

    status = shipment.get("status")
    substatus = shipment.get("substatus")
    lead_time = shipment.get("lead_time") or {}
    estimated = (lead_time.get("estimated_delivery_time") or {}).get("date")

    estourado = False
    if estimated and status not in STATUS_ENTREGUE:
        try:
            data_prevista = datetime.fromisoformat(estimated.replace("Z", "+00:00"))
            agora = datetime.now(data_prevista.tzinfo) if data_prevista.tzinfo else datetime.now()
            estourado = agora > data_prevista
        except Exception:
            estourado = False

    return {
        "shipment_status": status,
        "shipment_substatus": substatus,
        "estimated_delivery_date": estimated,
        "prazo_entrega_estourado": estourado,
    }


async def extract_lead_time_alert_async(client, shipment_id) -> dict:
    """Mesma logica de extract_lead_time_alert, versao async."""
    try:
        shipment = await ml_client.async_get_shipment_lead_time(client, shipment_id)
    except Exception as exc:
        return {"lead_time_erro": str(exc)}

    status = shipment.get("status")
    substatus = shipment.get("substatus")
    lead_time = shipment.get("lead_time") or {}
    estimated = (lead_time.get("estimated_delivery_time") or {}).get("date")

    estourado = False
    if estimated and status not in STATUS_ENTREGUE:
        try:
            data_prevista = datetime.fromisoformat(estimated.replace("Z", "+00:00"))
            agora = datetime.now(data_prevista.tzinfo) if data_prevista.tzinfo else datetime.now()
            estourado = agora > data_prevista
        except Exception:
            estourado = False

    return {
        "shipment_status": status,
        "shipment_substatus": substatus,
        "estimated_delivery_date": estimated,
        "prazo_entrega_estourado": estourado,
    }


async def extract_order_financials_async(
    client, order: dict, product_costs: dict = None, existing_dre: dict = None, tax_rate: float = None
) -> dict:
    """Mesma formula/regras de calculo de extract_order_financials (nao
    duplica logica de negocio nenhuma - so decide COMO buscar os dados que
    faltam, em paralelo e reaproveitando cache mais agressivamente).

    Usada exclusivamente pela sincronizacao em background
    (app/sync_service.py). Decisao de cache (documentada em CONTEXT.md):
    - Pedido ja com `lucro_liquido` calculado antes E frete/flex sem erro
      no registro salvo -> REAPROVEITA frete/compensacao_flex/is_flex/
      logistic_type do banco, sem chamar a API de novo (esses dados nao
      mudam depois que o pedido foi pago e o frete calculado).
    - Conciliacao de pagamento (Mercado Pago): mesma regra que ja existia
      (so refaz a chamada se `money_release_status` != 'released').
    - Alerta de prazo de entrega: mesma regra que ja existia (so busca
      enquanto `money_release_status == 'pending'`).
    Ou seja: um pedido que ja esta 100% resolvido (dinheiro liberado, frete
    conhecido) NAO gasta nenhuma chamada de API numa sincronizacao futura.
    """
    product_costs = product_costs or {}
    order_items = order.get("order_items") or []
    status = order.get("status")
    venda_nula = status in STATUS_VENDA_NULA

    receita_bruta = 0.0
    comissao_ml = 0.0
    custo_produto = 0.0
    skus_sem_custo = []
    items_resumo = []

    for oi in order_items:
        item = oi.get("item") or {}
        quantity = oi.get("quantity") or 0
        unit_price = oi.get("unit_price") or 0
        sale_fee = oi.get("sale_fee") or 0

        sku_raw = item.get("seller_sku") or item.get("id")
        sku = str(sku_raw).strip() if sku_raw is not None else None
        custo_unit = product_costs.get(sku)

        receita_bruta += unit_price * quantity
        comissao_ml += sale_fee * quantity

        if custo_unit is None:
            skus_sem_custo.append(sku)
        else:
            custo_produto += custo_unit * quantity

        items_resumo.append(
            {
                "title": item.get("title"),
                "sku": sku,
                "quantity": quantity,
                "unit_price": unit_price,
                "sale_fee_unit": sale_fee,
                "custo_unit": custo_unit,
            }
        )

    shipment_id = (order.get("shipping") or {}).get("id")
    seller_id = (order.get("seller") or {}).get("id")

    frete = None
    frete_erro = None
    compensacao_flex = 0.0
    is_flex = False
    logistic_type = None
    shipment_costs_raw = None

    # Reaproveita frete/flex ja resolvidos antes, sem gastar API de novo -
    # ver docstring acima. So refaz a busca se ainda nao tem um DRE
    # completo salvo (pedido novo, ou que deu erro de frete da ultima vez).
    frete_ja_resolvido = (
        existing_dre is not None
        and existing_dre.get("lucro_liquido") is not None
        and existing_dre.get("frete") is not None
    )
    if frete_ja_resolvido:
        frete = existing_dre.get("frete")
        compensacao_flex = existing_dre.get("compensacao_flex") or 0.0
        is_flex = bool(existing_dre.get("is_flex"))
        logistic_type = existing_dre.get("logistic_type")
    elif shipment_id and not venda_nula:
        try:
            costs, shipment = await asyncio.gather(
                ml_client.async_get_shipment_costs(client, shipment_id),
                ml_client.async_get_shipment(client, shipment_id),
                return_exceptions=True,
            )
            if isinstance(costs, Exception):
                raise costs
            shipment_costs_raw = costs
            senders = costs.get("senders") or []
            match = next((s for s in senders if s.get("user_id") == seller_id), None)
            if match is None and senders:
                match = senders[0]
            frete = match.get("cost", 0) if match is not None else 0

            if not isinstance(shipment, Exception):
                logistic_type = shipment.get("logistic_type")
                is_flex = logistic_type == "self_service"
            compensacao_flex = settings.FLEX_COMPENSATION if is_flex else 0.0
        except Exception as exc:
            frete_erro = str(exc)

    custo_completo = len(skus_sem_custo) == 0

    payment_id = None
    taxas_mp_extra = None
    money_release_status = None
    money_release_date = None
    net_received_amount = None
    valor_reembolsado = None
    outros_charges_nao_classificados = []
    conciliacao_erro = None

    if not venda_nula:
        if existing_dre and existing_dre.get("money_release_status") == "released":
            payment_id = existing_dre.get("payment_id")
            taxas_mp_extra = existing_dre.get("taxas_mp_extra")
            money_release_status = existing_dre.get("money_release_status")
            money_release_date = existing_dre.get("money_release_date")
            net_received_amount = existing_dre.get("net_received_amount")
            valor_reembolsado = existing_dre.get("valor_reembolsado")
            conciliacao_erro = existing_dre.get("conciliacao_erro")
        else:
            conc = await extract_payment_conciliacao_async(client, order)
            payment_id = conc.get("payment_id")
            taxas_mp_extra = conc.get("taxas_mp_extra")
            money_release_status = conc.get("money_release_status")
            money_release_date = conc.get("money_release_date")
            net_received_amount = conc.get("net_received_amount")
            valor_reembolsado = conc.get("valor_reembolsado")
            outros_charges_nao_classificados = conc.get("outros_charges_nao_classificados") or []
            conciliacao_erro = conc.get("conciliacao_erro")

    shipment_status = None
    shipment_substatus = None
    estimated_delivery_date = None
    prazo_entrega_estourado = False
    lead_time_erro = None

    if not venda_nula and money_release_status == "pending" and shipment_id:
        lt = await extract_lead_time_alert_async(client, shipment_id)
        shipment_status = lt.get("shipment_status")
        shipment_substatus = lt.get("shipment_substatus")
        estimated_delivery_date = lt.get("estimated_delivery_date")
        prazo_entrega_estourado = bool(lt.get("prazo_entrega_estourado"))
        lead_time_erro = lt.get("lead_time_erro")

    conciliacao_completa = not venda_nula and taxas_mp_extra is not None

    # Aliquota efetiva a usar neste pedido (item 6 do modulo financeiro,
    # 21/07/2026 - ver CONTEXT.md): quem chama (app/sync_service.py)
    # resolve a aliquota do mes desse pedido via
    # storage.resolver_aliquota_imposto() e passa aqui - se nao passar
    # nada (tax_rate=None), cai no TAX_RATE fixo do .env, mesmo
    # comportamento de antes de 21/07/2026.
    aliquota_efetiva = tax_rate if tax_rate is not None else settings.TAX_RATE

    subtotal_sem_imposto = None
    imposto = None
    lucro_liquido = None
    margem_liquida_pct = None
    if not venda_nula and custo_completo and frete is not None and conciliacao_completa:
        subtotal_sem_imposto = round(
            receita_bruta - comissao_ml - frete - custo_produto
            + compensacao_flex - taxas_mp_extra,
            2,
        )
        imposto = round(receita_bruta * aliquota_efetiva, 2)
        # Reembolso parcial ao comprador (decisao de 21/07/2026, ver
        # CONTEXT.md "Reembolso parcial no lucro_liquido"): descontado
        # DIRETO do lucro, real a real - e dinheiro que saiu da mao do
        # vendedor, sem tentar recalcular proporcionalmente comissao/frete/
        # imposto sobre a parte reembolsada (nao ha dado real confirmando
        # se o ML devolve comissao proporcional num reembolso parcial -
        # fica registrado como simplificacao conhecida, ver CONTEXT.md).
        lucro_liquido = round(subtotal_sem_imposto - imposto - (valor_reembolsado or 0.0), 2)
        margem_liquida_pct = round((lucro_liquido / receita_bruta) * 100, 2) if receita_bruta else None

    margem_status = classify_margem(margem_liquida_pct)

    return {
        "order_id": order.get("id"),
        "date_created": order.get("date_created"),
        "status": status,
        "venda_nula": venda_nula,
        "items": items_resumo,
        "receita_bruta": round(receita_bruta, 2),
        "comissao_ml": round(comissao_ml, 2),
        "frete": round(frete, 2) if frete is not None else None,
        "frete_erro": frete_erro,
        "is_flex": is_flex,
        "logistic_type": logistic_type,
        "compensacao_flex": round(compensacao_flex, 2),
        "shipment_id": shipment_id,
        "shipment_costs_raw": shipment_costs_raw,
        "custo_produto": round(custo_produto, 2),
        "skus_sem_custo": [s for s in skus_sem_custo if s],
        "subtotal_sem_imposto": subtotal_sem_imposto,
        "tax_rate": aliquota_efetiva,
        "imposto": imposto,
        "lucro_liquido": lucro_liquido,
        "margem_liquida_pct": margem_liquida_pct,
        "margem_status": margem_status,
        "payment_id": payment_id,
        "taxas_mp_extra": taxas_mp_extra,
        "conciliacao_completa": conciliacao_completa,
        "money_release_status": money_release_status,
        "money_release_date": money_release_date,
        "net_received_amount": net_received_amount,
        "valor_reembolsado": valor_reembolsado,
        "outros_charges_nao_classificados": outros_charges_nao_classificados,
        "conciliacao_erro": conciliacao_erro,
        "shipment_status": shipment_status,
        "shipment_substatus": shipment_substatus,
        "estimated_delivery_date": estimated_delivery_date,
        "prazo_entrega_estourado": prazo_entrega_estourado,
        "lead_time_erro": lead_time_erro,
    }


def extract_order_financials(
    order: dict, product_costs: dict = None, existing_dre: dict = None, tax_rate: float = None
) -> dict:
    product_costs = product_costs or {}
    order_items = order.get("order_items") or []
    status = order.get("status")
    venda_nula = status in STATUS_VENDA_NULA

    receita_bruta = 0.0
    comissao_ml = 0.0
    custo_produto = 0.0
    skus_sem_custo = []
    items_resumo = []

    for oi in order_items:
        item = oi.get("item") or {}
        quantity = oi.get("quantity") or 0
        unit_price = oi.get("unit_price") or 0
        # sale_fee vem por unidade, igual unit_price (confirmado com pedidos reais)
        sale_fee = oi.get("sale_fee") or 0

        sku_raw = item.get("seller_sku") or item.get("id")
        sku = str(sku_raw).strip() if sku_raw is not None else None
        custo_unit = product_costs.get(sku)

        receita_bruta += unit_price * quantity
        comissao_ml += sale_fee * quantity

        if custo_unit is None:
            skus_sem_custo.append(sku)
        else:
            custo_produto += custo_unit * quantity

        items_resumo.append(
            {
                "title": item.get("title"),
                "sku": sku,
                "quantity": quantity,
                "unit_price": unit_price,
                "sale_fee_unit": sale_fee,
                "custo_unit": custo_unit,
            }
        )

    shipment_id = (order.get("shipping") or {}).get("id")
    seller_id = (order.get("seller") or {}).get("id")

    frete = None
    frete_erro = None
    compensacao_flex = 0.0
    is_flex = False
    logistic_type = None
    shipment_costs_raw = None
    # Pedido cancelado/invalido = venda nula: nao vale a pena gastar uma
    # chamada de API pra buscar o custo de frete de algo que nao aconteceu.
    if shipment_id and not venda_nula:
        try:
            costs = ml_client.get_shipment_costs(shipment_id)
            shipment_costs_raw = costs
            senders = costs.get("senders") or []
            match = next((s for s in senders if s.get("user_id") == seller_id), None)
            if match is None and senders:
                match = senders[0]

            if match is not None:
                frete = match.get("cost", 0)
            else:
                frete = 0

            # Deteccao de Flex: confirmado com pedidos reais que o campo
            # confiavel e 'logistic_type' == 'self_service' no recurso
            # base do shipment (nao tem relacao com 'charge_flex', que
            # aparece em qualquer tipo de envio). A API nao expoe o valor
            # que o ML credita por entrega Flex, entao usamos um valor
            # fixo estimado (FLEX_COMPENSATION no .env) quando detectado.
            try:
                shipment = ml_client.get_shipment(shipment_id)
                logistic_type = shipment.get("logistic_type")
                is_flex = logistic_type == "self_service"
            except Exception:
                is_flex = False
            compensacao_flex = settings.FLEX_COMPENSATION if is_flex else 0.0
        except Exception as exc:
            frete_erro = str(exc)

    custo_completo = len(skus_sem_custo) == 0

    # Conciliacao de repasses (Etapa 7): busca o(s) pagamento(s) na API do
    # Mercado Pago pra descontar taxas que a API do ML nao mostra em lugar
    # nenhum (ex.: mp_processing_fee) e saber se o dinheiro ja caiu na
    # conta. Se ja sabemos por um registro anterior que esse pagamento foi
    # 'released', reaproveita do banco em vez de gastar uma chamada de API
    # de novo a cada refresh - taxas de um pagamento aprovado nao mudam, e
    # 'released' e um estado que nao volta atras.
    payment_id = None
    taxas_mp_extra = None
    money_release_status = None
    money_release_date = None
    net_received_amount = None
    valor_reembolsado = None
    outros_charges_nao_classificados = []
    conciliacao_erro = None

    if not venda_nula:
        if existing_dre and existing_dre.get("money_release_status") == "released":
            payment_id = existing_dre.get("payment_id")
            taxas_mp_extra = existing_dre.get("taxas_mp_extra")
            money_release_status = existing_dre.get("money_release_status")
            money_release_date = existing_dre.get("money_release_date")
            net_received_amount = existing_dre.get("net_received_amount")
            valor_reembolsado = existing_dre.get("valor_reembolsado")
            conciliacao_erro = existing_dre.get("conciliacao_erro")
        else:
            conc = extract_payment_conciliacao(order)
            payment_id = conc.get("payment_id")
            taxas_mp_extra = conc.get("taxas_mp_extra")
            money_release_status = conc.get("money_release_status")
            money_release_date = conc.get("money_release_date")
            net_received_amount = conc.get("net_received_amount")
            valor_reembolsado = conc.get("valor_reembolsado")
            outros_charges_nao_classificados = conc.get("outros_charges_nao_classificados") or []
            conciliacao_erro = conc.get("conciliacao_erro")

    # Alerta de prazo de entrega (Etapa 7): so faz sentido - e so vale gastar
    # a chamada de API extra - enquanto o dinheiro ainda esta retido. Uma
    # vez liberado ('released'), o alerta nao tem mais utilidade pratica.
    shipment_status = None
    shipment_substatus = None
    estimated_delivery_date = None
    prazo_entrega_estourado = False
    lead_time_erro = None

    if not venda_nula and money_release_status == "pending" and shipment_id:
        lt = extract_lead_time_alert(shipment_id)
        shipment_status = lt.get("shipment_status")
        shipment_substatus = lt.get("shipment_substatus")
        estimated_delivery_date = lt.get("estimated_delivery_date")
        prazo_entrega_estourado = bool(lt.get("prazo_entrega_estourado"))
        lead_time_erro = lt.get("lead_time_erro")

    conciliacao_completa = not venda_nula and taxas_mp_extra is not None

    # Aliquota efetiva a usar neste pedido (item 6 do modulo financeiro,
    # 21/07/2026 - ver CONTEXT.md): quem chama (app/sync_service.py)
    # resolve a aliquota do mes desse pedido via
    # storage.resolver_aliquota_imposto() e passa aqui - se nao passar
    # nada (tax_rate=None), cai no TAX_RATE fixo do .env, mesmo
    # comportamento de antes de 21/07/2026.
    aliquota_efetiva = tax_rate if tax_rate is not None else settings.TAX_RATE

    subtotal_sem_imposto = None
    imposto = None
    lucro_liquido = None
    margem_liquida_pct = None
    if not venda_nula and custo_completo and frete is not None and conciliacao_completa:
        subtotal_sem_imposto = round(
            receita_bruta - comissao_ml - frete - custo_produto
            + compensacao_flex - taxas_mp_extra,
            2,
        )
        imposto = round(receita_bruta * aliquota_efetiva, 2)
        # Reembolso parcial ao comprador (decisao de 21/07/2026, ver
        # CONTEXT.md "Reembolso parcial no lucro_liquido"): descontado
        # DIRETO do lucro, real a real - e dinheiro que saiu da mao do
        # vendedor, sem tentar recalcular proporcionalmente comissao/frete/
        # imposto sobre a parte reembolsada (nao ha dado real confirmando
        # se o ML devolve comissao proporcional num reembolso parcial -
        # fica registrado como simplificacao conhecida, ver CONTEXT.md).
        lucro_liquido = round(subtotal_sem_imposto - imposto - (valor_reembolsado or 0.0), 2)
        margem_liquida_pct = round((lucro_liquido / receita_bruta) * 100, 2) if receita_bruta else None

    margem_status = classify_margem(margem_liquida_pct)

    return {
        "order_id": order.get("id"),
        "date_created": order.get("date_created"),
        "status": status,
        "venda_nula": venda_nula,
        "items": items_resumo,
        "receita_bruta": round(receita_bruta, 2),
        "comissao_ml": round(comissao_ml, 2),
        "frete": round(frete, 2) if frete is not None else None,
        "frete_erro": frete_erro,
        "is_flex": is_flex,
        "logistic_type": logistic_type,
        "compensacao_flex": round(compensacao_flex, 2),
        "shipment_id": shipment_id,
        "shipment_costs_raw": shipment_costs_raw,
        "custo_produto": round(custo_produto, 2),
        "skus_sem_custo": [s for s in skus_sem_custo if s],
        "subtotal_sem_imposto": subtotal_sem_imposto,
        "tax_rate": aliquota_efetiva,
        "imposto": imposto,
        "lucro_liquido": lucro_liquido,
        "margem_liquida_pct": margem_liquida_pct,
        "margem_status": margem_status,
        "payment_id": payment_id,
        "taxas_mp_extra": taxas_mp_extra,
        "conciliacao_completa": conciliacao_completa,
        "money_release_status": money_release_status,
        "money_release_date": money_release_date,
        "net_received_amount": net_received_amount,
        "valor_reembolsado": valor_reembolsado,
        "outros_charges_nao_classificados": outros_charges_nao_classificados,
        "conciliacao_erro": conciliacao_erro,
        "shipment_status": shipment_status,
        "shipment_substatus": shipment_substatus,
        "estimated_delivery_date": estimated_delivery_date,
        "prazo_entrega_estourado": prazo_entrega_estourado,
        "lead_time_erro": lead_time_erro,
    }
