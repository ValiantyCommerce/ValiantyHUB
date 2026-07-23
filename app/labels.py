"""
Traduções dos códigos brutos que a API do Mercado Livre/Mercado Pago manda
(status de pedido, status/substatus de envio) pra termos simples de
entender na tela. Não muda nenhum cálculo nem lógica do DRE - só o texto
mostrado ao usuário.

Qualquer código que a API mandar e que ainda NÃO está nos dicionários
abaixo aparece do jeito que veio da API (nunca fica em branco ou some) -
assim dá pra perceber na hora que apareceu um termo novo e adicionar aqui.
"""

# Status do pedido (order.status). Valores confirmados na documentação
# oficial (developers.mercadolivre.com.br/pt_br/gerenciamento-de-vendas).
ORDER_STATUS_LABELS = {
    "confirmed": "Confirmado",
    "payment_required": "Aguardando pagamento",
    "payment_in_process": "Pagamento em processamento",
    "partially_paid": "Parcialmente pago",
    "paid": "Pago",
    "cancelled": "Cancelado",
    "invalid": "Inválido",
}

# Status do envio (Mercado Envios 2). Confirmado na documentação oficial
# (developers.mercadolivre.com.br/pt_br/gerenciamento-de-envios) e em
# pedidos reais desta conta em 19/07/2026 ('ready_to_ship', 'shipped').
SHIPMENT_STATUS_LABELS = {
    "pending": "Aguardando processamento",
    "handling": "Em preparação",
    "ready_to_ship": "Pronto para envio",
    "shipped": "Enviado",
    "delivered": "Entregue",
    "not_delivered": "Não entregue",
    "cancelled": "Cancelado",
}

# Substatus do envio - lista NÃO exaustiva (a API do ML tem várias dezenas
# de combinações possíveis, sem uma tabela única e completa documentada).
# Preenchida com o que está confirmado na documentação oficial + exemplos
# reais desta conta ('invoice_pending', 'in_packing_list' - 19/07/2026).
# Substatus fora desta lista aparecem com o código original em vez de
# sumir - ver label_shipment_substatus().
SHIPMENT_SUBSTATUS_LABELS = {
    "invoice_pending": "Nota fiscal pendente",
    "in_packing_list": "Na lista de separação",
    "out_for_delivery": "Saiu para entrega",
    "printed": "Etiqueta impressa",
    "ready_to_print": "Pronto para imprimir etiqueta",
    "waiting_for_label_generation": "Aguardando gerar etiqueta",
    "receiver_absent": "Destinatário ausente",
    "returning_to_sender": "Retornando para o remetente",
}


def label_order_status(status: str) -> str:
    if not status:
        return "-"
    return ORDER_STATUS_LABELS.get(status, status)


def label_shipment_status(status: str) -> str:
    if not status:
        return "-"
    return SHIPMENT_STATUS_LABELS.get(status, status)


def label_shipment_substatus(substatus: str) -> str:
    if not substatus:
        return "-"
    return SHIPMENT_SUBSTATUS_LABELS.get(substatus, substatus)
