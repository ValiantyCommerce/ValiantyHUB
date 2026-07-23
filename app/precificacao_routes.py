"""
Rotas JSON do modulo "Precificacao": calculadora de preco de venda pro
Mercado Livre, simulando o resultado no anuncio Classico e no Premium lado
a lado ANTES de publicar/reajustar. So endpoint JSON, sem versao HTML -
mesmo padrao dos modulos mais recentes do HUB (dre-mensal, ver
ARCHITECTURE.md). Toda a logica de calculo mora em app/precificacao.py -
esta rota so valida entrada, chama a funcao de calculo e persiste.
"""
import traceback
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import precificacao, storage

router = APIRouter()


class PrecificacaoPayload(BaseModel):
    nome_produto: str = ""
    preco_venda: Optional[float] = None
    custo_produto: float = 0.0
    embalagem: float = 0.0
    kit_qtd: int = 1
    imposto_pct: float = 0.0
    custo_operacional_valor: float = 0.0
    custo_operacional_modo: str = "valor"  # "valor" | "percentual"
    lucro_desejado_valor: Optional[float] = None
    lucro_desejado_modo: str = "percentual"  # "valor" | "percentual"
    frete: float = 0.0
    antecipacao_pct: Optional[float] = None  # so informativo, nunca entra em nenhuma conta
    link_mlb: Optional[str] = None
    comissao_classico_pct: float = 0.0
    comissao_premium_pct: float = 0.0
    # Toggle "Supermercado (Full Super)": so informativo por enquanto - a
    # regra de calculo do programa Full Super ainda nao foi definida pelo
    # usuario (pendencia registrada em CONTEXT.md). NAO afeta nenhum
    # calculo desta rota.
    supermercado_full_super: bool = False


@router.get("/api/precificacao/mlb-info")
def api_precificacao_mlb_info(mlb: str, preco: float = None):
    """Busca categoria + comissao sugerida (Classico/Premium) a partir de
    um link ou MLB colado pelo usuario - so pre-preenche os campos, que
    continuam editaveis manualmente. Ver precificacao.buscar_comissao_mlb
    pra hipotese/pendencia do endpoint usado."""
    try:
        return precificacao.buscar_comissao_mlb(mlb, preco)
    except Exception:
        return JSONResponse(
            {"erro": "Erro inesperado ao buscar dados do anúncio.", "traceback": traceback.format_exc()},
            status_code=500,
        )


@router.get("/api/precificacao")
def api_precificacao_historico(limit: int = 50):
    """Historico de simulacoes ja calculadas - mostrado abaixo do
    formulario na tela /precificacao."""
    return {"historico": storage.list_precificacoes(limit)}


@router.delete("/api/precificacao/{precificacao_id}")
def api_precificacao_apagar(precificacao_id: int):
    """Apaga 1 simulacao do historico - botao de lixeira por linha na tela
    /precificacao (22/07/2026). Devolve o historico ja atualizado."""
    try:
        apagou = storage.delete_precificacao(precificacao_id)
        return {"apagou": apagou, "historico": storage.list_precificacoes(50)}
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao apagar simulação", "traceback": traceback.format_exc()},
            status_code=500,
        )


@router.post("/api/precificacao")
def api_precificacao_calcular(payload: PrecificacaoPayload):
    """Calcula os 2 cenarios (Classico e Premium), salva a simulacao no
    historico e devolve o resultado + o historico ja atualizado (mesmo
    padrao PRG-like de POST /api/custo-fixo)."""
    try:
        dados = payload.model_dump()
        resultado = precificacao.calcular_precificacao(dados)
        registro_id = storage.save_precificacao(dados, resultado)
        return {
            "id": registro_id,
            "resultado": resultado,
            "historico": storage.list_precificacoes(50),
        }
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao calcular precificação", "traceback": traceback.format_exc()},
            status_code=500,
        )
