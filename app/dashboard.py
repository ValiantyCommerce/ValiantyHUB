"""
Agregacoes sobre o historico de DRE salvo no banco (orders_dre), usadas
pela pagina /dashboard: KPIs por periodo, composicao financeira (faturamento
vs custos), evolucao da margem, curva ABC de lucro por produto, mix por
canal de envio e dispersao preco x margem.
"""
import json
from collections import defaultdict
from datetime import datetime, timedelta

from . import storage
from .dre import classify_canal, classify_margem

# Periodos fixos mostrados sempre nos cards do topo do dashboard.
PERIODOS_KPI = {
    "hoje": 0,
    "7d": 7,
    "30d": 30,
    "6m": 182,
    "1y": 365,
}

# Periodos selecionaveis para os graficos detalhados (composicao, evolucao
# de margem, curva ABC, canal, dispersao). Cada um usa uma granularidade
# diferente pra serie temporal nao ficar poluida com 365 pontos diarios.
PERIODOS_GRAFICO = {
    "7d": ("dia", 7),
    "30d": ("dia", 30),
    "6m": ("semana", 182),
    "1y": ("mes", 365),
}

# Intervalos do grafico de faturamento diario do lobby (sempre granularidade
# "dia", diferente do PERIODOS_GRAFICO acima que usa semana/mes pros
# intervalos maiores do modulo Dashboard).
RANGE_DIAS_LOBBY = {
    "7d": 7,
    "30d": 30,
    "90d": 90,
    "12m": 365,
}


def _parse_date(date_created):
    if not date_created:
        return None
    try:
        return datetime.fromisoformat(date_created.replace("Z", "+00:00")).date()
    except Exception:
        return None


def _rows_no_periodo(rows_com_data, dias):
    """rows_com_data e uma lista de (row, date) ja parseada. dias=0 => hoje;
    dias=None => todo o historico."""
    if dias is None:
        return [r for r, d in rows_com_data]
    hoje = datetime.now().date()
    if dias == 0:
        return [r for r, d in rows_com_data if d == hoje]
    inicio = hoje - timedelta(days=dias - 1)
    return [r for r, d in rows_com_data if d >= inicio]


def _kpi_from_rows(rows):
    receita = sum(r["receita_bruta"] or 0 for r in rows)
    lucro = sum(r["lucro_liquido"] or 0 for r in rows)
    return {
        "receita": round(receita, 2),
        "lucro": round(lucro, 2),
        "pedidos": len(rows),
        "margem": round((lucro / receita) * 100, 2) if receita else None,
    }


def _composicao_from_rows(rows):
    """Soma cada componente do DRE no periodo - a base do grafico de barras
    empilhadas 'para onde vai o meu dinheiro'. Os componentes somam de volta
    a receita bruta: comissao + frete_liquido + custo_produto +
    taxas_mp_extra + reembolsos + imposto + lucro.

    Ajustado em 21/07/2026 (junto com a mudanca de reembolso parcial no
    lucro_liquido, ver CONTEXT.md): 'taxas_mp_extra' e 'reembolsos' viraram
    baldes proprios no grafico. Antes de 21/07/2026 'taxas_mp_extra' ja
    estava embutido no lucro_liquido (Etapa 7) mas nao tinha balde proprio
    aqui - o grafico ja estava, sem querer, sem bater exatamente com a
    receita bruta quando havia taxas extra do MP. Corrigido agora."""
    receita = sum(r["receita_bruta"] or 0 for r in rows)
    comissao = sum(r["comissao_ml"] or 0 for r in rows)
    frete = sum(r["frete"] or 0 for r in rows)
    compensacao_flex = sum(r["compensacao_flex"] or 0 for r in rows)
    custo_produto = sum(r["custo_produto"] or 0 for r in rows)
    taxas_mp_extra = sum(r["taxas_mp_extra"] or 0 for r in rows)
    reembolsos = sum((r["valor_reembolsado"] if "valor_reembolsado" in r.keys() else None) or 0 for r in rows)
    imposto = sum(r["imposto"] or 0 for r in rows)
    lucro = sum(r["lucro_liquido"] or 0 for r in rows)
    return {
        "receita_bruta": round(receita, 2),
        "comissao_ml": round(comissao, 2),
        "frete_liquido": round(frete - compensacao_flex, 2),
        "custo_produto": round(custo_produto, 2),
        "taxas_mp_extra": round(taxas_mp_extra, 2),
        "reembolsos": round(reembolsos, 2),
        "imposto": round(imposto, 2),
        "lucro_liquido": round(lucro, 2),
        "pedidos": len(rows),
    }


def _agrupar_serie(rows_com_data, granularidade):
    """Agrupa receita/lucro/margem por dia, semana (segunda-feira) ou mes."""
    buckets = defaultdict(lambda: {"receita": 0.0, "lucro": 0.0, "pedidos": 0})
    for row, d in rows_com_data:
        if granularidade == "dia":
            chave = d.isoformat()
        elif granularidade == "semana":
            chave = (d - timedelta(days=d.weekday())).isoformat()
        else:
            chave = d.strftime("%Y-%m")
        buckets[chave]["receita"] += row["receita_bruta"] or 0
        buckets[chave]["lucro"] += row["lucro_liquido"] or 0
        buckets[chave]["pedidos"] += 1

    serie = []
    for chave, v in sorted(buckets.items()):
        serie.append(
            {
                "label": chave,
                "receita": round(v["receita"], 2),
                "lucro": round(v["lucro"], 2),
                "margem": round((v["lucro"] / v["receita"]) * 100, 2) if v["receita"] else None,
                "pedidos": v["pedidos"],
            }
        )
    return serie


def _variacao_pct(atual, anterior):
    """% de variacao de `atual` sobre `anterior`. None se nao ha base de
    comparacao (periodo anterior sem nenhuma venda) - o frontend mostra
    "—" nesse caso em vez de uma comparacao contra zero, que seria
    enganosa (pareceria +infinito%)."""
    if not anterior:
        return None
    return round(((atual - anterior) / anterior) * 100, 1)


def _kpi_com_variacao(rows_com_data, dias, hoje=None):
    """KPI de uma janela (ultimos `dias` dias, ou so hoje se dias=0) com
    variacao % contra o periodo imediatamente anterior de mesmo tamanho
    (ex.: ultimos 7 dias vs os 7 dias antes desses). Usado pelos cards do
    topo do lobby."""
    hoje = hoje or datetime.now().date()
    atual_rows = _rows_no_periodo(rows_com_data, dias)
    atual = _kpi_from_rows(atual_rows)

    if dias == 0:
        anterior_rows = [r for r, d in rows_com_data if d == hoje - timedelta(days=1)]
    else:
        fim_anterior = hoje - timedelta(days=dias)
        inicio_anterior = fim_anterior - timedelta(days=dias - 1)
        anterior_rows = [r for r, d in rows_com_data if inicio_anterior <= d <= fim_anterior]
    anterior = _kpi_from_rows(anterior_rows)

    atual["variacao_pct"] = _variacao_pct(atual["receita"], anterior["receita"])
    atual["receita_periodo_anterior"] = anterior["receita"]
    return atual


def _kpi_ytd_com_variacao(rows_com_data, hoje=None):
    """Faturamento do ano corrente (1/jan ate hoje) vs o mesmo intervalo de
    dias do ano anterior (ex.: 1/jan a 20/jul deste ano vs 1/jan a 20/jul
    do ano passado) - comparacao YTD (year-to-date) de verdade, nao o ano
    inteiro anterior."""
    hoje = hoje or datetime.now().date()
    inicio_ytd = hoje.replace(month=1, day=1)
    dias_passados = (hoje - inicio_ytd).days + 1

    atual_rows = [r for r, d in rows_com_data if inicio_ytd <= d <= hoje]
    atual = _kpi_from_rows(atual_rows)

    try:
        inicio_anterior = inicio_ytd.replace(year=inicio_ytd.year - 1)
    except ValueError:
        # 29/fev sem ano bissexto anterior - cai pro dia 28.
        inicio_anterior = inicio_ytd.replace(year=inicio_ytd.year - 1, day=28)
    fim_anterior = inicio_anterior + timedelta(days=dias_passados - 1)
    anterior_rows = [r for r, d in rows_com_data if inicio_anterior <= d <= fim_anterior]
    anterior = _kpi_from_rows(anterior_rows)

    atual["variacao_pct"] = _variacao_pct(atual["receita"], anterior["receita"])
    atual["receita_periodo_anterior"] = anterior["receita"]
    return atual


def get_lobby_data(range_grafico: str = "30d"):
    """Dados leves pro topo do lobby: 4 KPIs fixos (hoje/7d/30d/YTD), cada
    um com variacao % vs o periodo anterior equivalente, mais a serie
    diaria de faturamento e pedidos/ticket medio do intervalo escolhido no
    seletor do grafico (7d/30d/90d/12m). Deliberadamente mais enxuto que
    get_dashboard_data() (sem composicao/ranking/canal) - o lobby precisa
    ser instantaneo."""
    rows = storage.get_paid_orders_dre()
    rows_com_data = [(r, _parse_date(r["date_created"])) for r in rows]
    rows_com_data = [(r, d) for r, d in rows_com_data if d is not None]
    hoje = datetime.now().date()

    kpi_hoje = _kpi_com_variacao(rows_com_data, 0, hoje)
    kpi_7d = _kpi_com_variacao(rows_com_data, 7, hoje)
    kpi_30d = _kpi_com_variacao(rows_com_data, 30, hoje)
    kpi_ytd = _kpi_ytd_com_variacao(rows_com_data, hoje)

    if range_grafico not in RANGE_DIAS_LOBBY:
        range_grafico = "30d"
    dias = RANGE_DIAS_LOBBY[range_grafico]
    rows_periodo_com_data = [(r, d) for r, d in rows_com_data if d >= hoje - timedelta(days=dias - 1)]
    rows_periodo = [r for r, _ in rows_periodo_com_data]

    daily_series = _agrupar_serie(rows_periodo_com_data, "dia")
    pedidos_periodo = len(rows_periodo)
    receita_periodo = sum(r["receita_bruta"] or 0 for r in rows_periodo)
    ticket_medio_periodo = round(receita_periodo / pedidos_periodo, 2) if pedidos_periodo else None

    return {
        "kpi_hoje": kpi_hoje,
        "kpi_7d": kpi_7d,
        "kpi_30d": kpi_30d,
        "kpi_ytd": kpi_ytd,
        "range_grafico": range_grafico,
        "daily_series": daily_series,
        "pedidos_periodo": pedidos_periodo,
        "receita_periodo": round(receita_periodo, 2),
        "ticket_medio_periodo": ticket_medio_periodo,
        "total_pedidos_historico": len(rows),
    }


def _canal_breakdown(rows):
    agg = defaultdict(lambda: {"pedidos": 0, "receita": 0.0, "lucro": 0.0})
    for row in rows:
        canal = classify_canal(row["logistic_type"] if "logistic_type" in row.keys() else None)
        agg[canal]["pedidos"] += 1
        agg[canal]["receita"] += row["receita_bruta"] or 0
        agg[canal]["lucro"] += row["lucro_liquido"] or 0

    total_receita = sum(v["receita"] for v in agg.values())
    out = []
    for canal, v in agg.items():
        out.append(
            {
                "canal": canal,
                "pedidos": v["pedidos"],
                "receita": round(v["receita"], 2),
                "lucro": round(v["lucro"], 2),
                "margem": round((v["lucro"] / v["receita"]) * 100, 2) if v["receita"] else None,
                "participacao_pct": round((v["receita"] / total_receita) * 100, 1) if total_receita else 0.0,
            }
        )
    out.sort(key=lambda x: x["receita"], reverse=True)
    return out


def _ranking_sku(rows):
    """Ranking por SKU com curva ABC de lucro. Se um pedido tiver mais de um
    item, rateia receita/lucro proporcionalmente ao valor de cada item."""
    sku_agg = defaultdict(lambda: {"title": None, "receita": 0.0, "lucro": 0.0, "pedidos": 0, "quantidade": 0})

    for row in rows:
        receita = row["receita_bruta"] or 0
        lucro = row["lucro_liquido"] or 0
        try:
            items = json.loads(row["items_json"] or "[]")
        except Exception:
            items = []
        if not items or not receita:
            continue
        for item in items:
            valor_item = (item.get("unit_price") or 0) * (item.get("quantity") or 0)
            proporcao = valor_item / receita
            sku = item.get("sku") or "SEM SKU"
            agg = sku_agg[sku]
            agg["title"] = agg["title"] or item.get("title")
            agg["receita"] += valor_item
            agg["lucro"] += lucro * proporcao
            agg["pedidos"] += 1
            agg["quantidade"] += item.get("quantity") or 0

    ranking = []
    for sku, v in sku_agg.items():
        margem = round((v["lucro"] / v["receita"]) * 100, 2) if v["receita"] else None
        preco_medio = round(v["receita"] / v["quantidade"], 2) if v["quantidade"] else None
        ranking.append(
            {
                "sku": sku,
                "title": v["title"],
                "pedidos": v["pedidos"],
                "quantidade": v["quantidade"],
                "receita": round(v["receita"], 2),
                "lucro": round(v["lucro"], 2),
                "margem": margem,
                "preco_medio": preco_medio,
                "margem_status": classify_margem(margem),
            }
        )
    ranking.sort(key=lambda x: x["lucro"], reverse=True)

    # Curva ABC: % acumulado de lucro sobre o total de lucro do periodo.
    total_lucro = sum(r["lucro"] for r in ranking)
    acumulado = 0.0
    for r in ranking:
        acumulado += r["lucro"]
        pct = round((acumulado / total_lucro) * 100, 1) if total_lucro else None
        r["lucro_acumulado_pct"] = pct
        if pct is None:
            r["classe_abc"] = None
        elif pct <= 80:
            r["classe_abc"] = "A"
        elif pct <= 95:
            r["classe_abc"] = "B"
        else:
            r["classe_abc"] = "C"

    return ranking


def _rows_do_mes(rows_com_data, ano_mes: str):
    """Filtra pelo mes de competencia (data_created), formato 'YYYY-MM' -
    usado pela calculadora de custo fixo, que trabalha por mes calendario
    (nao por janela rolante como os graficos do dashboard)."""
    return [r for r, d in rows_com_data if d.strftime("%Y-%m") == ano_mes]


def custo_fixo_do_mes_com_fallback(ano_mes: str):
    """Retorna o registro de custos_fixos salvo pro mes pedido, ou o mais
    recente cadastrado se esse mes especifico ainda nao tiver nada -
    usado pra ratear custo fixo por pedido em /orders (mesma logica de
    fallback ja usada em /custo-fixo). Retorna None se nao houver NENHUM
    custo fixo cadastrado ainda em lugar nenhum."""
    registro = storage.get_custo_fixo(ano_mes)
    if registro is None:
        registro = storage.get_custo_fixo_mais_recente()
    return registro


def variacao_pct(atual, anterior):
    """Wrapper publico de _variacao_pct - % de variacao de `atual` sobre
    `anterior`, None se nao ha base de comparacao. Usado pelo DRE mensal
    (comparacao MoM/YoY) alem dos KPIs do lobby."""
    return _variacao_pct(atual, anterior)


def get_dre_mensal(ano_mes: str) -> dict:
    """Nucleo do DRE consolidado de 1 mes de competencia (formato contabil:
    Receita Bruta -> Deducoes -> Lucro Operacional -> Custo Fixo -> Lucro
    Liquido Final). Reaproveitado pelo mes selecionado E pelos meses de
    comparacao (MoM/YoY, ver dre_mensal_routes.py) - centraliza a formula
    num unico lugar em vez de duplicar em cada chamada."""
    composicao = get_composicao_do_mes_estrito(ano_mes)
    registro_custo_fixo = custo_fixo_do_mes_com_fallback(ano_mes)
    custo_fixo_total = 0.0
    custo_fixo_mes_usado = None
    custo_fixo_indisponivel = registro_custo_fixo is None
    if registro_custo_fixo is not None:
        custo_fixo_total = registro_custo_fixo.get("total_contabil") or 0.0
        custo_fixo_mes_usado = registro_custo_fixo.get("mes_referencia")

    receita = composicao["receita_bruta"]
    lucro_operacional = composicao["lucro_liquido"]
    lucro_liquido_final = round(lucro_operacional - custo_fixo_total, 2)
    margem_operacional_pct = round((lucro_operacional / receita) * 100, 2) if receita else None
    margem_final_pct = round((lucro_liquido_final / receita) * 100, 2) if receita else None

    return {
        "mes": ano_mes,
        "tem_vendas_no_mes": composicao["pedidos"] > 0,
        "pedidos_no_mes": composicao["pedidos"],
        "receita_bruta": receita,
        "comissao_ml": composicao["comissao_ml"],
        "frete_liquido": composicao["frete_liquido"],
        "taxas_mp_extra": composicao["taxas_mp_extra"],
        "reembolsos": composicao["reembolsos"],
        "custo_produto": composicao["custo_produto"],
        "imposto": composicao["imposto"],
        "lucro_operacional": lucro_operacional,
        "margem_operacional_pct": margem_operacional_pct,
        "custo_fixo_total": round(custo_fixo_total, 2),
        "lucro_liquido_final": lucro_liquido_final,
        "margem_final_pct": margem_final_pct,
        "custo_fixo_indisponivel": custo_fixo_indisponivel,
        "custo_fixo_mes_usado": custo_fixo_mes_usado,
        "custo_fixo_e_fallback": bool(custo_fixo_mes_usado and custo_fixo_mes_usado != ano_mes),
    }


def get_composicao_do_mes_estrito(ano_mes: str) -> dict:
    """Composicao financeira SO do mes pedido, sem cair pro fallback de
    historico completo (diferente de get_dados_do_mes, usado pelo rateio de
    custo fixo/ponto de equilibrio, onde o fallback faz sentido pra nao
    travar o calculo). Usado pelo DRE consolidado mensal
    (app/dre_mensal_routes.py) - um relatorio formal do mes de competencia
    X nao pode silenciosamente mostrar dado de outro periodo; se o mes nao
    tem vendas, o chamador decide como avisar disso."""
    rows = storage.get_paid_orders_dre()
    rows_com_data = [(r, _parse_date(r["date_created"])) for r in rows]
    rows_com_data = [(r, d) for r, d in rows_com_data if d is not None]
    rows_mes = _rows_do_mes(rows_com_data, ano_mes)
    return _composicao_from_rows(rows_mes)


def get_dados_do_mes(ano_mes: str) -> dict:
    """Composicao + ranking de produtos de um mes calendario especifico
    (usado pela calculadora de custo fixo pra ratear entre produtos e achar
    a margem de contribuicao do periodo). Se o mes nao tiver nenhuma venda
    paga registrada, cai pro historico completo como aproximacao - melhor
    que travar o calculo por falta de dado de um mes especifico."""
    rows = storage.get_paid_orders_dre()
    rows_com_data = [(r, _parse_date(r["date_created"])) for r in rows]
    rows_com_data = [(r, d) for r, d in rows_com_data if d is not None]

    rows_mes = _rows_do_mes(rows_com_data, ano_mes)
    usou_fallback = False
    if not rows_mes:
        rows_mes = [r for r, _ in rows_com_data]
        usou_fallback = True

    return {
        "composicao": _composicao_from_rows(rows_mes),
        "ranking": _ranking_sku(rows_mes),
        "usou_fallback_historico": usou_fallback,
        "total_pedidos_historico": len(rows),
    }


def get_dashboard_data(periodo_grafico: str = "30d"):
    rows = storage.get_paid_orders_dre()
    rows_com_data = [(r, _parse_date(r["date_created"])) for r in rows]
    rows_com_data = [(r, d) for r, d in rows_com_data if d is not None]

    # --- KPIs fixos (sempre visiveis, independente do seletor de periodo) ---
    kpis = {}
    for nome, dias in PERIODOS_KPI.items():
        kpis[nome] = _kpi_from_rows(_rows_no_periodo(rows_com_data, dias))

    contagem_status = {"saudavel": 0, "atencao": 0, "critica": 0}
    for row, _ in rows_com_data:
        if row["margem_status"] in contagem_status:
            contagem_status[row["margem_status"]] += 1

    # --- Dados dos graficos detalhados, filtrados pelo periodo selecionado ---
    if periodo_grafico not in PERIODOS_GRAFICO:
        periodo_grafico = "30d"
    granularidade, dias = PERIODOS_GRAFICO[periodo_grafico]
    rows_periodo_com_data = [(r, d) for r, d in rows_com_data if d >= datetime.now().date() - timedelta(days=dias - 1)]
    rows_periodo = [r for r, _ in rows_periodo_com_data]

    margem_series = _agrupar_serie(rows_periodo_com_data, granularidade)
    composicao = _composicao_from_rows(rows_periodo)
    canal_breakdown = _canal_breakdown(rows_periodo)
    ranking = _ranking_sku(rows_periodo)

    # Mantido por compatibilidade (serie diaria simples, ja usada antes).
    daily_series = _agrupar_serie(rows_periodo_com_data, "dia")

    return {
        "kpi_hoje": kpis["hoje"],
        "kpi_semana": kpis["7d"],
        "kpi_mes": kpis["30d"],
        "kpi_6m": kpis["6m"],
        "kpi_1y": kpis["1y"],
        "contagem_status": contagem_status,
        "total_pedidos_historico": len(rows),
        "periodo_grafico": periodo_grafico,
        "granularidade": granularidade,
        "daily_series": daily_series,
        "margem_series": margem_series,
        "composicao": composicao,
        "canal_breakdown": canal_breakdown,
        "ranking": ranking,
    }
