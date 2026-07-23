"""
Ponto de entrada da aplicacao FastAPI.

Rodar com:
    uvicorn app.main:app --reload
"""
import asyncio
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse

from . import alerts_service, storage, sync_service
from .auth import router as auth_router
from .orders import router as orders_router
from .erp_routes import router as erp_router
from .dashboard_routes import router as dashboard_router
from .conciliacao_routes import router as conciliacao_router
from .custo_fixo_routes import router as custo_fixo_router
from .dre_mensal_routes import router as dre_mensal_router
from .precificacao_routes import router as precificacao_router
from .config import settings, validate_settings

app = FastAPI(title="DRE Automatizado - Mercado Livre")

# Permite o HUB em Next.js (roda em outra porta, localhost:3000 por padrao
# no `next dev`) chamar esses endpoints JSON direto do navegador. Restrito
# a localhost porque o sistema roda 100% local, sem deploy - ver
# ARCHITECTURE.md ("Onde roda").
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(orders_router)
app.include_router(erp_router)
app.include_router(dashboard_router)
app.include_router(conciliacao_router)
app.include_router(custo_fixo_router)
app.include_router(dre_mensal_router)
app.include_router(precificacao_router)


@app.on_event("startup")
async def on_startup():
    storage.init_db()
    # Sincronizacao em background (decisao de 21/07/2026 - ver CONTEXT.md):
    # as telas passam a ler so do banco local; esta task e quem mantem o
    # banco atualizado sozinha, a cada 5 min, sem bloquear nenhuma rota.
    asyncio.create_task(sync_service.background_sync_loop())
    # Alerta diario de margem critica (item 5, 21/07/2026 - ver
    # CONTEXT.md): desligado por padrao (ALERTAS_EMAIL_ATIVO=0), so manda
    # e-mail depois que o usuario configurar o .env.
    asyncio.create_task(alerts_service.background_alertas_loop())


@app.post("/api/sync")
async def api_sync():
    """Botao 'Atualizar agora' das telas: dispara uma sincronizacao real
    com a API do ML e espera ela terminar (o usuario clicou de proposito,
    entao aqui faz sentido esperar - diferente da rotina automatica e do
    carregamento normal das paginas, que nunca esperam). Se ja houver uma
    sincronizacao em andamento (rotina periodica, por exemplo), NAO inicia
    uma segunda - so devolve o status de quem ja esta rodando."""
    return await sync_service.sync_recent_orders()


@app.get("/api/sync/status")
def api_sync_status():
    """Status pra exibir 'atualizado ha X min' e um eventual erro/aviso
    nas telas (HTML e no HUB em Next.js) - nunca faz nenhuma chamada de
    API, so le o que a ultima sincronizacao registrou."""
    return sync_service.get_status()


@app.get("/sync", response_class=HTMLResponse)
async def sync_and_redirect(next: str = "/"):
    """Versao 'link clicavel' do botao Atualizar agora, pras paginas HTML
    antigas (que nao tem JS pra chamar POST /api/sync) - sincroniza e
    volta pra pagina de origem."""
    await sync_service.sync_recent_orders()
    return RedirectResponse(url=next, status_code=303)


@app.get("/api/alertas/status")
def api_alertas_status():
    """Status do alerta diario de margem critica (item 5, 21/07/2026):
    se esta ligado, se ja foi enviado hoje, e o resultado do ultimo envio.
    Nunca chama a API do ML."""
    estado = storage.get_alerta_state() or {}
    return {
        "ativo": settings.ALERTAS_EMAIL_ATIVO,
        "configurado": bool(
            settings.ALERTAS_EMAIL_DESTINO and settings.ALERTAS_EMAIL_REMETENTE and settings.ALERTAS_EMAIL_APP_PASSWORD
        ),
        "horario_configurado": settings.ALERTAS_HORARIO,
        "email_destino": settings.ALERTAS_EMAIL_DESTINO or None,
        "ultimo_resumo_enviado_em": estado.get("ultimo_resumo_enviado_em"),
        "ultimo_resumo_ok": bool(estado.get("ultimo_resumo_ok")) if estado.get("ultimo_resumo_ok") is not None else None,
        "ultimo_resumo_erro": estado.get("ultimo_resumo_erro"),
        "ultimo_resumo_qtd_criticos": estado.get("ultimo_resumo_qtd_criticos"),
    }


@app.post("/api/alertas/testar")
def api_alertas_testar():
    """Botao 'Testar agora' - forca a checagem/envio ignorando o horario
    configurado (mas ainda respeita 'ja enviado hoje' e a config do
    .env), pra confirmar que o SMTP esta funcionando sem esperar o
    horario do dia."""
    agora = datetime.now()
    # So pra teste manual: ignora o horario configurado (finge que ja
    # passou), mas mantem as outras checagens (ligado, configurado, ja
    # enviado hoje, tem pedido critico).
    if not settings.ALERTAS_EMAIL_ATIVO:
        return {"enviado": False, "motivo": "alerta desligado (ALERTAS_EMAIL_ATIVO=0 no .env)"}
    if not (settings.ALERTAS_EMAIL_DESTINO and settings.ALERTAS_EMAIL_REMETENTE and settings.ALERTAS_EMAIL_APP_PASSWORD):
        return {"enviado": False, "motivo": "e-mail de destino/remetente/senha de app nao configurados no .env"}

    resumo = alerts_service.montar_resumo(agora)
    if resumo["quantidade"] == 0:
        return {"enviado": False, "motivo": "nenhum pedido critico nas ultimas 24h - nada pra testar"}
    try:
        alerts_service.enviar_email_resumo(resumo)
        return {"enviado": True, "quantidade": resumo["quantidade"]}
    except Exception as exc:
        return {"enviado": False, "motivo": f"falha ao enviar: {exc}"}


@app.get("/", response_class=HTMLResponse)
def home():
    problems = validate_settings()
    if problems:
        items = "".join(f"<li>{p}</li>" for p in problems)
        return (
            f"<h1>Configuracao incompleta</h1><ul>{items}</ul>"
            "<p>Copie .env.example para .env, preencha e reinicie o servidor.</p>"
        )

    tokens = storage.get_tokens()
    if tokens:
        status = (
            f"<p style='color:green'>Conectado ao Mercado Livre. User ID: {tokens['user_id']}</p>"
            "<p><a href='/dashboard'>Dashboard</a> | <a href='/orders'>Ver pedidos recentes</a> | "
            "<a href='/repasses'>Conciliacao de repasses</a> | <a href='/erp'>Custos do ERP</a> | "
            "<a href='/custo-fixo'>Custo Fixo e Ponto de Equilibrio</a></p>"
        )
    else:
        status = (
            "<p style='color:red'>Nao conectado.</p>"
            "<p><a href='/login'>Conectar com Mercado Livre</a></p>"
        )

    return f"<h1>DRE Automatizado - Mercado Livre</h1>{status}"
