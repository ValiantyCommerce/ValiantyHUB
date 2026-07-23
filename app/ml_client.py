"""
Cliente HTTP para os recursos de Orders e Shipments da API do Mercado Livre.

Documentacao usada como referencia:
- Orders: https://developers.mercadolivre.com.br/pt_br/gerenciamento-de-vendas
- Shipments/costs: https://developers.mercadolivre.com.br/pt_br/gerenciamento-de-envios
"""
import httpx

from .auth import get_valid_access_token
from .config import settings


class MLApiError(RuntimeError):
    """Erro vindo da API do Mercado Livre, com o corpo da resposta pra debug."""

    def __init__(self, status_code: int, body: str, url: str):
        self.status_code = status_code
        self.body = body
        self.url = url
        super().__init__(f"ML API {status_code} em {url}: {body}")


def _headers(extra: dict = None) -> dict:
    h = {"Authorization": f"Bearer {get_valid_access_token()}"}
    if extra:
        h.update(extra)
    return h


def _get(path: str, params: dict = None, extra_headers: dict = None, base: str = None) -> dict:
    url = f"{base or settings.ML_API_BASE}{path}"
    resp = httpx.get(url, headers=_headers(extra_headers), params=params, timeout=20)
    if resp.status_code != 200:
        raise MLApiError(resp.status_code, resp.text, url)
    return resp.json()


def get_me() -> dict:
    """Retorna os dados do usuario dono do access_token (inclui o user_id/seller_id)."""
    return _get("/users/me")


def search_orders(seller_id, limit: int = 20, offset: int = 0, status: str = None) -> dict:
    """Busca pedidos do vendedor, mais recentes primeiro."""
    params = {
        "seller": seller_id,
        "sort": "date_desc",
        "limit": limit,
        "offset": offset,
    }
    if status:
        params["order.status"] = status
    return _get("/orders/search", params=params)


def get_order(order_id) -> dict:
    return _get(f"/orders/{order_id}")


def get_shipment_costs(shipment_id) -> dict:
    return _get(f"/shipments/{shipment_id}/costs", extra_headers={"x-format-new": "true"})


def get_shipment(shipment_id) -> dict:
    """Recurso base do shipment (formato classico), tem o campo
    'logistic_type' que indica se e Flex (self_service)."""
    return _get(f"/shipments/{shipment_id}")


def get_shipment_lead_time(shipment_id) -> dict:
    """Recurso do shipment no formato NOVO (header x-format-new), que e onde
    a documentacao do ML diz que ficam os prazos de entrega
    (lead_time.estimated_delivery_time/limit/final). Ainda nao confirmado
    com dado real - usar /debug/payment/{order_id} pra validar antes de usar
    isso em qualquer alerta de atraso."""
    return _get(f"/shipments/{shipment_id}", extra_headers={"x-format-new": "true"})


def get_item(item_id) -> dict:
    """Recurso base do item/anuncio - usado pela Calculadora de
    Precificacao (app/precificacao.py) pra descobrir a categoria
    (category_id) e o preco atual (price) a partir de um link/MLB colado
    pelo usuario."""
    return _get(f"/items/{item_id}")


def get_listing_prices(price, category_id):
    """HIPOTESE NAO CONFIRMADA COM DADO REAL (ver CONTEXT.md, Calculadora
    de Precificacao, 22/07/2026 - o sandbox de testes nao tem acesso a
    internet publica): deveria devolver as taxas de venda por modalidade de
    anuncio (Classico 'gold_special' / Premium 'gold_pro') pra uma
    categoria + faixa de preco. Usada so pra PRE-PREENCHER os campos de
    comissao na Calculadora de Precificacao - o usuario sempre pode editar
    manualmente. Precisa ser confirmada com um MLB real antes de considerar
    essa integracao pronta."""
    return _get("/sites/MLB/listing_prices", params={"price": price, "category_id": category_id})


def get_payment(payment_id) -> dict:
    """Recurso de pagamento na API do Mercado Pago (dominio separado do ML,
    api.mercadopago.com). Ainda EXPLORATORIO: nao confirmado se o
    access_token do OAuth do ML tem permissao pra esse endpoint - usar
    /debug/payment/{order_id} pra validar com um pedido real antes de
    depender disso em qualquer calculo."""
    return _get(f"/v1/payments/{payment_id}", base=settings.MP_API_BASE)


# --- Versoes assincronas (usadas so pela sincronizacao em background, pra
# paralelizar as chamadas de varios pedidos ao mesmo tempo em vez de uma
# de cada vez. As funcoes sincronas acima continuam existindo e sendo
# usadas pelas rotas de debug e por sincronizacoes manuais de 1 pedido so -
# ver ARCHITECTURE.md / CONTEXT.md, secao de sincronizacao em background) ---

async def _get_async(client: "httpx.AsyncClient", path: str, params: dict = None, extra_headers: dict = None, base: str = None) -> dict:
    url = f"{base or settings.ML_API_BASE}{path}"
    resp = await client.get(url, headers=_headers(extra_headers), params=params, timeout=20)
    if resp.status_code != 200:
        raise MLApiError(resp.status_code, resp.text, url)
    return resp.json()


async def async_get_shipment_costs(client, shipment_id) -> dict:
    return await _get_async(client, f"/shipments/{shipment_id}/costs", extra_headers={"x-format-new": "true"})


async def async_get_shipment(client, shipment_id) -> dict:
    return await _get_async(client, f"/shipments/{shipment_id}")


async def async_get_shipment_lead_time(client, shipment_id) -> dict:
    return await _get_async(client, f"/shipments/{shipment_id}", extra_headers={"x-format-new": "true"})


async def async_get_payment(client, payment_id) -> dict:
    return await _get_async(client, f"/v1/payments/{payment_id}", base=settings.MP_API_BASE)
