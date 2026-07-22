"""
Ponto de entrada da aplicacao FastAPI.

Rodar com:
    uvicorn app.main:app --reload
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from . import storage
from .auth import router as auth_router
from .orders import router as orders_router
from .erp_routes import router as erp_router
from .dashboard_routes import router as dashboard_router
from .conciliacao_routes import router as conciliacao_router
from .custo_fixo_routes import router as custo_fixo_router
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
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(orders_router)
app.include_router(erp_router)
app.include_router(dashboard_router)
app.include_router(conciliacao_router)
app.include_router(custo_fixo_router)


@app.on_event("startup")
def on_startup():
    storage.init_db()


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
