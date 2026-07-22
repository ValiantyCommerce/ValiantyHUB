"""
Sincronizacao em background com a API do Mercado Livre/Mercado Pago -
separa "buscar dado novo na API" de "mostrar dado na tela".

Contexto (decisao com o usuario em 21/07/2026, ver CONTEXT.md): as telas
/orders, /repasses e /dashboard ficavam lentas porque buscavam da API a
cada carregamento de pagina, pedido por pedido, em serie. Agora elas leem
SEMPRE do banco local (SQLite, tabela orders_dre) - instantaneo - e essa
rotina aqui e a unica responsavel por manter o banco atualizado, rodando:

1. Automaticamente a cada 5 minutos (SYNC_INTERVAL_SECONDS), disparada no
   startup do servidor (ver app/main.py::_background_sync_loop).
2. Sob demanda, via POST /api/sync (botao "Atualizar agora" nas telas).

Concorrencia: o rate limit oficial da API do Mercado Livre e 1500
requisicoes/minuto por vendedor (developer.me.com.br/en/guides/ratelimit).
Usamos no maximo SYNC_CONCURRENCY pedidos sendo processados ao mesmo
tempo (cada um gera 0 a 4 chamadas de API, ver dre.extract_order_
financials_async) - bem abaixo do limite mesmo com varias dezenas de
pedidos pendentes de uma vez.

Se uma sincronizacao ja estiver rodando quando outra for pedida (rotina
periodica batendo com um clique manual, por exemplo), a nova chamada NAO
empilha uma segunda sincronizacao concorrente - so devolve o status da
que ja esta em andamento. Decisao do usuario (21/07/2026): abrir uma tela
enquanto ha sync rodando deve mostrar o dado (levemente desatualizado) do
banco sem travar - nunca esperar a sincronizacao terminar.
"""
import asyncio
import time

import httpx

from . import erp, ml_client, storage
from .dre import extract_order_financials_async

SYNC_INTERVAL_SECONDS = 5 * 60  # decisao do usuario: sync automatica a cada 5 min
SYNC_CONCURRENCY = 8  # pedidos processados em paralelo por sincronizacao
SYNC_ORDER_LIMIT = 50  # mesmo limite maximo que /orders ja usava (le=50)

# Lock evita duas sincronizacoes rodando ao mesmo tempo (rotina periodica +
# clique manual, por exemplo). Nao trava as ROTAS de leitura - so serializa
# a propria sincronizacao.
_sync_lock = asyncio.Lock()


def _seconds_since_last_sync() -> int:
    state = storage.get_sync_state()
    if not state or not state.get("last_sync_at"):
        return None
    return int(time.time()) - int(state["last_sync_at"])


def get_status() -> dict:
    """Estado atual pra exibir 'atualizado ha X min' nas telas (HTML e
    JSON). `sincronizando` indica se ha uma sincronizacao em andamento
    agora - as telas podem mostrar um aviso discreto nesse caso, sem
    travar nada."""
    state = storage.get_sync_state() or {}
    return {
        "sincronizando": _sync_lock.locked(),
        "ultima_sincronizacao_em": state.get("last_sync_at"),
        "segundos_desde_ultima_sincronizacao": _seconds_since_last_sync(),
        "ultima_sincronizacao_ok": bool(state.get("last_sync_ok")) if state.get("last_sync_ok") is not None else None,
        "ultimo_erro": state.get("last_error"),
        "pedidos_na_ultima_sincronizacao": state.get("last_count"),
        "duracao_ultima_sincronizacao_ms": state.get("last_duration_ms"),
    }


async def sync_recent_orders(limit: int = SYNC_ORDER_LIMIT) -> dict:
    """Busca os pedidos recentes na API do ML e atualiza o banco local.
    Se ja houver uma sincronizacao em andamento, nao inicia outra - so
    devolve o status atual (ver docstring do modulo)."""
    if _sync_lock.locked():
        return get_status()

    async with _sync_lock:
        inicio = time.time()
        try:
            # get_me/search_orders continuam sincronas (httpx.get) - sao so
            # 2 chamadas por sincronizacao inteira (nao por pedido), entao
            # nao valem a pena reescrever em async. Rodam numa thread a
            # parte pra nao bloquear o event loop do FastAPI.
            me = await asyncio.to_thread(ml_client.get_me)
            seller_id = me["id"]
            search = await asyncio.to_thread(ml_client.search_orders, seller_id, limit)
            product_costs = await asyncio.to_thread(erp.load_product_costs)

            resultados_orders = search.get("results", [])
            semaforo = asyncio.Semaphore(SYNC_CONCURRENCY)

            # Aliquota efetiva de imposto por mes de competencia (item 6 do
            # modulo financeiro, 21/07/2026 - ver CONTEXT.md): cache local
            # a esta sincronizacao pra nao consultar o banco de novo pra
            # cada pedido do mesmo mes.
            aliquota_cache: dict = {}

            def _aliquota_do_pedido(order):
                mes = (order.get("date_created") or "")[:7]
                if mes not in aliquota_cache:
                    aliquota_cache[mes] = storage.resolver_aliquota_imposto(mes) if mes else None
                return aliquota_cache[mes]

            async with httpx.AsyncClient(trust_env=False) as client:

                async def _processa(order):
                    async with semaforo:
                        existing = storage.get_order_dre(order.get("id"))
                        tax_rate = _aliquota_do_pedido(order)
                        d = await extract_order_financials_async(
                            client, order, product_costs, existing_dre=existing, tax_rate=tax_rate
                        )
                        storage.save_order_dre(d)
                        return d

                resultados = await asyncio.gather(
                    *(_processa(o) for o in resultados_orders), return_exceptions=True
                )

            erros = [r for r in resultados if isinstance(r, Exception)]
            duracao_ms = int((time.time() - inicio) * 1000)
            storage.save_sync_state(
                ok=True,
                error=(f"{len(erros)} de {len(resultados)} pedido(s) falharam ao sincronizar" if erros else None),
                count=len(resultados) - len(erros),
                duration_ms=duracao_ms,
            )
        except Exception as exc:
            duracao_ms = int((time.time() - inicio) * 1000)
            storage.save_sync_state(ok=False, error=str(exc), count=0, duration_ms=duracao_ms)

    return get_status()


async def background_sync_loop():
    """Roda pra sempre em background (uma task asyncio criada no startup
    do FastAPI), sincronizando a cada SYNC_INTERVAL_SECONDS. Nunca derruba
    o servidor por causa de erro de sync (rede, token expirado etc.) -
    so registra o erro em sync_state e tenta de novo no proximo ciclo."""
    while True:
        try:
            await sync_recent_orders()
        except Exception:
            # sync_recent_orders ja captura e registra os proprios erros;
            # esse except aqui e so uma rede de seguranca extra pra nunca
            # matar o loop de background por completo.
            pass
        await asyncio.sleep(SYNC_INTERVAL_SECONDS)
