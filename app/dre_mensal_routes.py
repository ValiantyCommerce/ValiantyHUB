"""
Rotas do DRE consolidado mensal (item 2 do modulo financeiro, ver
CONTEXT.md, decisoes de 21/07/2026) + metas e comparacao MoM/YoY (item 3,
decisoes de 21/07/2026):

- `GET /api/dre-mensal?mes=YYYY-MM`: DRE do mes em formato contabil
  (Receita Bruta -> Deducoes -> Lucro Operacional -> Custo Fixo -> Lucro
  Liquido Final), mais a comparacao com o mes anterior (MoM) e com o mesmo
  mes do ano passado (YoY), mais o "realizado vs meta" do mes (se houver
  meta cadastrada).
- `POST /api/dre-mensal/meta`: salva a meta de Receita Bruta e/ou Lucro
  Liquido Final de um mes de competencia.

So endpoints JSON, sem versao HTML - os modulos moram direto no HUB
(Next.js): `/dre-mensal` (visao completa) e um card resumido dentro de
`/dashboard` (decisao do usuario: a comparacao MoM/YoY + meta aparece nos
dois lugares, mas o CALCULO mora so aqui - o Dashboard so consome este
mesmo endpoint pro mes atual, sem duplicar logica).
"""
import traceback

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from . import dashboard, export_service, storage
from .custo_fixo_routes import _label_mes, _mes_atual, _somar_mes

router = APIRouter()

_EXPORT_CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "pdf": "application/pdf",
}


def _montar_meta(mes: str, dre_mes: dict) -> tuple[dict, dict]:
    """Meta de Receita Bruta (R$) e de Margem Liquida Final (%). A meta de
    lucro e em % de margem (nao R$) - decisao do usuario em 21/07/2026,
    depois de testar local: comparar R$ de lucro entre meses de
    faturamento bem diferentes nao fazia sentido pra ele; % de margem e
    a meta que ele realmente acompanha mes a mes."""
    registro = storage.get_meta_mensal(mes)
    origem = "vazio"
    mes_fallback_usado = None
    if registro is None:
        anterior = storage.get_meta_mensal_mais_recente()
        if anterior:
            registro = anterior
            origem = "fallback"
            mes_fallback_usado = anterior["mes_referencia"]
    else:
        origem = "salvo"

    meta_receita = registro.get("meta_receita_bruta") if registro else None
    meta_margem_pct = registro.get("meta_margem_liquida_pct") if registro else None

    meta = {
        "receita_bruta": meta_receita,
        "margem_liquida_pct": meta_margem_pct,
        "origem": origem,
        "mes_fallback_usado": mes_fallback_usado,
    }

    receita_pct = None
    if meta_receita:
        receita_pct = round((dre_mes["receita_bruta"] / meta_receita) * 100, 1)

    margem_realizada = dre_mes["margem_final_pct"]
    margem_diferenca_pp = None
    if meta_margem_pct is not None and margem_realizada is not None:
        margem_diferenca_pp = round(margem_realizada - meta_margem_pct, 2)

    realizado_vs_meta = {
        "receita_pct": receita_pct,
        "receita_atingida": (dre_mes["receita_bruta"] >= meta_receita) if meta_receita else None,
        "margem_diferenca_pp": margem_diferenca_pp,
        "margem_atingida": (
            (margem_realizada >= meta_margem_pct)
            if (meta_margem_pct is not None and margem_realizada is not None)
            else None
        ),
    }
    return meta, realizado_vs_meta


@router.get("/api/dre-mensal")
def api_dre_mensal(mes: str = None):
    mes = (mes or _mes_atual()).strip()
    try:
        dre_mes = dashboard.get_dre_mensal(mes)

        # --- Comparacao MoM (mes anterior) e YoY (mesmo mes, ano passado) ---
        def _bloco_comparacao(delta_meses):
            mes_comp = _somar_mes(mes, delta_meses)
            dre_comp = dashboard.get_dre_mensal(mes_comp)
            tem_dados = dre_comp["tem_vendas_no_mes"]
            return {
                "mes": mes_comp,
                "mes_label": _label_mes(mes_comp),
                "tem_dados": tem_dados,
                "receita_bruta": dre_comp["receita_bruta"] if tem_dados else None,
                "lucro_liquido_final": dre_comp["lucro_liquido_final"] if tem_dados else None,
                "variacao_receita_pct": (
                    dashboard.variacao_pct(dre_mes["receita_bruta"], dre_comp["receita_bruta"])
                    if tem_dados
                    else None
                ),
                "variacao_lucro_pct": (
                    dashboard.variacao_pct(dre_mes["lucro_liquido_final"], dre_comp["lucro_liquido_final"])
                    if tem_dados
                    else None
                ),
            }

        comparacao_mom = _bloco_comparacao(-1)
        comparacao_yoy = _bloco_comparacao(-12)

        meta, realizado_vs_meta = _montar_meta(mes, dre_mes)

        return {
            "mes": mes,
            "mes_label": _label_mes(mes),
            "mes_anterior": _somar_mes(mes, -1),
            "mes_proximo": _somar_mes(mes, 1),
            "mes_atual_calendario": _mes_atual(),
            "tem_vendas_no_mes": dre_mes["tem_vendas_no_mes"],
            "pedidos_no_mes": dre_mes["pedidos_no_mes"],
            "dre": {
                "receita_bruta": dre_mes["receita_bruta"],
                "comissao_ml": dre_mes["comissao_ml"],
                "frete_liquido": dre_mes["frete_liquido"],
                "taxas_mp_extra": dre_mes["taxas_mp_extra"],
                "reembolsos": dre_mes["reembolsos"],
                "custo_produto": dre_mes["custo_produto"],
                "imposto": dre_mes["imposto"],
                "lucro_operacional": dre_mes["lucro_operacional"],
                "margem_operacional_pct": dre_mes["margem_operacional_pct"],
                "custo_fixo_total": dre_mes["custo_fixo_total"],
                "lucro_liquido_final": dre_mes["lucro_liquido_final"],
                "margem_final_pct": dre_mes["margem_final_pct"],
            },
            "custo_fixo_indisponivel": dre_mes["custo_fixo_indisponivel"],
            "custo_fixo_mes_usado": dre_mes["custo_fixo_mes_usado"],
            "custo_fixo_e_fallback": dre_mes["custo_fixo_e_fallback"],
            "meta": meta,
            "realizado_vs_meta": realizado_vs_meta,
            "comparacao_mom": comparacao_mom,
            "comparacao_yoy": comparacao_yoy,
        }
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao montar o DRE mensal", "traceback": traceback.format_exc()},
            status_code=500,
        )


@router.get("/api/dre-mensal/export")
def api_dre_mensal_export(mes: str = None, formato: str = "xlsx"):
    """Exporta o DRE Mensal (item 4 do modulo financeiro, 21/07/2026) no
    formato escolhido pelo usuario na tela - xlsx, csv ou pdf. Reusa
    api_dre_mensal() pra montar os dados (mesma formula, zero duplicacao) e
    so formata o download em app/export_service.py."""
    formato = (formato or "xlsx").lower()
    if formato not in _EXPORT_CONTENT_TYPES:
        return JSONResponse({"error": True, "message": "Formato inválido. Use xlsx, csv ou pdf."}, status_code=400)

    payload = api_dre_mensal(mes)
    if isinstance(payload, JSONResponse):
        return payload
    try:
        if formato == "xlsx":
            conteudo = export_service.build_dre_mensal_xlsx(payload)
        elif formato == "csv":
            conteudo = export_service.build_dre_mensal_csv(payload)
        else:
            conteudo = export_service.build_dre_mensal_pdf(payload)
        nome_arquivo = f"dre-mensal-{payload['mes']}.{formato}"
        return Response(
            content=conteudo,
            media_type=_EXPORT_CONTENT_TYPES[formato],
            headers={"Content-Disposition": f'attachment; filename="{nome_arquivo}"'},
        )
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao exportar o DRE mensal", "traceback": traceback.format_exc()},
            status_code=500,
        )


class MetaPayload(BaseModel):
    mes_referencia: str
    meta_receita_bruta: float | None = None
    meta_margem_liquida_pct: float | None = None


@router.post("/api/dre-mensal/meta")
def api_dre_mensal_salvar_meta(payload: MetaPayload):
    try:
        storage.save_meta_mensal(
            payload.mes_referencia, payload.meta_receita_bruta, payload.meta_margem_liquida_pct
        )
        return api_dre_mensal(payload.mes_referencia)
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro ao salvar a meta", "traceback": traceback.format_exc()},
            status_code=500,
        )
