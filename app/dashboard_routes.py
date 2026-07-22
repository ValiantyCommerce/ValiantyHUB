"""
Pagina /dashboard: atualiza o historico com os pedidos mais recentes
(igual /orders faz) e mostra KPIs por periodo, composicao financeira,
evolucao da margem, curva ABC de lucro por produto, mix por canal de envio,
dispersao preco x margem e ranking de produtos - tudo a partir dos dados
ja persistidos no banco.
"""
import json
import traceback
from datetime import datetime

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse, JSONResponse

from . import sync_service
from .dashboard import PERIODOS_GRAFICO, RANGE_DIAS_LOBBY, get_dashboard_data, get_lobby_data
from .dre import classify_margem
from .orders import MARGEM_CORES, MARGEM_LABELS, _fmt, _fmt_sync_status

router = APIRouter()

PERIODO_LABELS_GRAFICO = {"7d": "7 dias", "30d": "30 dias", "6m": "6 meses", "1y": "1 ano"}
CANAL_CORES = ["#1a7f37", "#2563eb", "#b8860b", "#c0392b", "#7f8c8d", "#8e44ad"]


def _kpi_card(titulo, kpi):
    status = classify_margem(kpi["margem"])
    cor = MARGEM_CORES.get(status, "#333")
    margem_txt = "-" if kpi["margem"] is None else f"{kpi['margem']:.1f}%"
    return (
        "<div style='border:1px solid #ddd;border-radius:8px;padding:14px;min-width:170px;flex:1'>"
        f"<div style='font-size:0.85em;color:#666'>{titulo}</div>"
        f"<div style='font-size:1.4em;font-weight:bold'>{_fmt(kpi['lucro'])}</div>"
        f"<div style='color:{cor};font-weight:bold'>{margem_txt} de margem</div>"
        f"<div style='font-size:0.8em;color:#888'>{kpi['pedidos']} pedido(s) - fat. {_fmt(kpi['receita'])}</div>"
        "</div>"
    )


def _seletor_periodo(periodo_atual, limit):
    links = []
    for cod, label in PERIODO_LABELS_GRAFICO.items():
        if cod == periodo_atual:
            links.append(f"<b style='padding:4px 10px;background:#eee;border-radius:4px'>{label}</b>")
        else:
            links.append(f"<a style='padding:4px 10px' href='/dashboard?limit={limit}&periodo={cod}'>{label}</a>")
    return (
        "<div style='margin:12px 0'>"
        "<span style='color:#666;font-size:0.9em'>Periodo dos graficos: </span>"
        + " ".join(links)
        + "</div>"
    )


def _grafico_composicao(composicao):
    """Barra empilhada: Receita Bruta vs para onde foi cada centavo."""
    partes = [
        ("Comissao ML", composicao["comissao_ml"], "#c0392b"),
        ("Frete liquido", composicao["frete_liquido"], "#e67e22"),
        ("Custo Produto", composicao["custo_produto"], "#8e44ad"),
        ("Taxas MP extra", composicao.get("taxas_mp_extra", 0), "#d35400"),
        ("Reembolsos", composicao.get("reembolsos", 0), "#e74c3c"),
        ("Imposto", composicao["imposto"], "#7f8c8d"),
        ("Lucro Liquido", composicao["lucro_liquido"], "#1a7f37"),
    ]
    datasets = ",".join(
        "{label: %s, data: [%s], backgroundColor: %s, stack: 's'}"
        % (json.dumps(nome), valor, json.dumps(cor))
        for nome, valor, cor in partes
    )
    legenda_valores = "".join(
        f"<div><span style='color:{cor}'>&#9632;</span> {nome}: <b>{_fmt(valor)}</b></div>"
        for nome, valor, cor in partes
    )
    label_barra = json.dumps(f"Receita Bruta ({_fmt(composicao['receita_bruta'])})")
    return (
        "<canvas id='chartComposicao' height='140'></canvas>"
        "<div style='display:flex;gap:14px;flex-wrap:wrap;font-size:0.85em;margin-top:8px'>"
        f"{legenda_valores}</div>"
        "<script>"
        "new Chart(document.getElementById('chartComposicao'), {"
        "type: 'bar',"
        f"data: {{labels: [{label_barra}], datasets: [{datasets}]}},"
        "options: {indexAxis: 'y', responsive: true,"
        "scales: {x: {stacked: true, title: {display: true, text: 'R$'}}, y: {stacked: true}},"
        "plugins: {title: {display: true, text: 'Para onde vai o meu dinheiro'}}}"
        "});"
        "</script>"
    )


def _grafico_margem(margem_series):
    labels = [s["label"] for s in margem_series]
    margem_vals = [s["margem"] for s in margem_series]
    lucro_vals = [s["lucro"] for s in margem_series]
    return (
        "<canvas id='chartMargem' height='110'></canvas>"
        "<script>"
        "new Chart(document.getElementById('chartMargem'), {"
        "data: {"
        f"labels: {json.dumps(labels)},"
        "datasets: ["
        "{type: 'line', label: 'Margem Liquida (%)', data: "
        f"{json.dumps(margem_vals)}, borderColor: '#b8860b', backgroundColor: '#b8860b', "
        "yAxisID: 'y1', tension: 0.25},"
        "{type: 'bar', label: 'Lucro Liquido (R$)', data: "
        f"{json.dumps(lucro_vals)}, backgroundColor: '#1a7f3766', yAxisID: 'y'}}"
        "]"
        "},"
        "options: {plugins: {title: {display: true, text: 'Evolucao da margem liquida (%)'}},"
        "scales: {"
        "y: {beginAtZero: true, position: 'left', title: {display: true, text: 'R$'}},"
        "y1: {position: 'right', grid: {drawOnChartArea: false}, title: {display: true, text: '%'}}"
        "}}"
        "});"
        "</script>"
    )


def _grafico_pareto(ranking):
    top = [r for r in ranking if r["lucro_acumulado_pct"] is not None][:15]
    labels = [r["sku"] for r in top]
    lucro_vals = [r["lucro"] for r in top]
    acumulado_vals = [r["lucro_acumulado_pct"] for r in top]
    return (
        "<canvas id='chartPareto' height='110'></canvas>"
        "<script>"
        "new Chart(document.getElementById('chartPareto'), {"
        "data: {"
        f"labels: {json.dumps(labels)},"
        "datasets: ["
        "{type: 'bar', label: 'Lucro por produto (R$)', data: "
        f"{json.dumps(lucro_vals)}, backgroundColor: '#1a7f37', yAxisID: 'y'}},"
        "{type: 'line', label: 'Lucro acumulado (%)', data: "
        f"{json.dumps(acumulado_vals)}, borderColor: '#c0392b', backgroundColor: '#c0392b', "
        "yAxisID: 'y1', tension: 0.15}"
        "]"
        "},"
        "options: {plugins: {title: {display: true, text: 'Curva ABC de lucro por produto (Pareto)'}},"
        "scales: {"
        "y: {beginAtZero: true, title: {display: true, text: 'R$'}},"
        "y1: {beginAtZero: true, max: 100, position: 'right', grid: {drawOnChartArea: false}, "
        "title: {display: true, text: '% acumulado'}}"
        "}}"
        "});"
        "</script>"
    )


def _grafico_canal(canal_breakdown):
    labels = [c["canal"] for c in canal_breakdown]
    valores = [c["receita"] for c in canal_breakdown]
    cores = [CANAL_CORES[i % len(CANAL_CORES)] for i in range(len(canal_breakdown))]
    return (
        "<canvas id='chartCanal' height='180'></canvas>"
        "<script>"
        "new Chart(document.getElementById('chartCanal'), {"
        "type: 'doughnut',"
        "data: {"
        f"labels: {json.dumps(labels)},"
        f"datasets: [{{data: {json.dumps(valores)}, backgroundColor: {json.dumps(cores)}}}]"
        "},"
        "options: {plugins: {title: {display: true, text: 'Vendas por canal/tipo de envio (R$)'}}}"
        "});"
        "</script>"
    )


def _grafico_dispersao(ranking):
    pontos = [r for r in ranking if r["preco_medio"] is not None and r["margem"] is not None]
    dados = [
        {"x": r["preco_medio"], "y": r["margem"], "sku": r["sku"], "title": r["title"] or r["sku"]}
        for r in pontos
    ]
    return (
        "<canvas id='chartDispersao' height='140'></canvas>"
        "<script>"
        "new Chart(document.getElementById('chartDispersao'), {"
        "type: 'scatter',"
        "data: {datasets: [{label: 'Produtos', data: "
        f"{json.dumps(dados)}, backgroundColor: '#2563eb'}}]}},"
        "options: {plugins: {"
        "title: {display: true, text: 'Preco de venda vs Margem de lucro (por SKU)'},"
        "tooltip: {callbacks: {label: function(ctx) {"
        "var p = ctx.raw;"
        "return p.title + ': preco ' + p.x.toFixed(2) + ' | margem ' + p.y.toFixed(1) + '%';"
        "}}}"
        "},"
        "scales: {"
        "x: {title: {display: true, text: 'Preco medio de venda (R$)'}},"
        "y: {title: {display: true, text: 'Margem liquida (%)'}}"
        "}}"
        "});"
        "</script>"
    )


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(limit: int = Query(50, le=50), periodo: str = Query("30d")):
    if periodo not in PERIODOS_GRAFICO:
        periodo = "30d"

    try:
        data = get_dashboard_data(periodo)
    except Exception:
        return HTMLResponse(
            f"<h1>Erro ao montar o dashboard</h1><pre>{traceback.format_exc()}</pre>",
            status_code=500,
        )

    cards = "".join(
        [
            _kpi_card("Hoje", data["kpi_hoje"]),
            _kpi_card("Ultimos 7 dias", data["kpi_semana"]),
            _kpi_card("Ultimos 30 dias", data["kpi_mes"]),
            _kpi_card("Ultimos 6 meses", data["kpi_6m"]),
            _kpi_card("Ultimo 1 ano", data["kpi_1y"]),
        ]
    )

    contagem = data["contagem_status"]
    alerta_criticos = ""
    if contagem["critica"] > 0:
        alerta_criticos = (
            "<div style='border:1px solid #c0392b;border-radius:8px;padding:14px;"
            "background:#fdecea;margin-top:12px'>"
            f"<b style='color:#c0392b'>{contagem['critica']} pedido(s) com margem critica</b> "
            "no historico - vale revisar preco, frete ou custo desses produtos."
            "</div>"
        )

    seletor = _seletor_periodo(periodo, limit)

    tem_dados_periodo = data["composicao"]["pedidos"] > 0
    if tem_dados_periodo:
        graficos_html = (
            "<div style='display:grid;grid-template-columns:1.2fr 1fr;gap:24px;margin-top:8px'>"
            f"<div>{_grafico_composicao(data['composicao'])}</div>"
            f"<div>{_grafico_margem(data['margem_series'])}</div>"
            "</div>"
            "<div style='display:grid;grid-template-columns:1.3fr 1fr;gap:24px;margin-top:24px'>"
            f"<div>{_grafico_pareto(data['ranking'])}</div>"
            f"<div>{_grafico_canal(data['canal_breakdown'])}</div>"
            "</div>"
            f"<div style='margin-top:24px;max-width:700px'>{_grafico_dispersao(data['ranking'])}</div>"
        )
    else:
        graficos_html = (
            "<p style='color:#888'>Sem pedidos pagos nesse periodo pra montar os graficos.</p>"
        )

    ranking_rows = []
    for r in data["ranking"][:20]:
        cor = MARGEM_CORES.get(r["margem_status"], "#333")
        margem_txt = "-" if r["margem"] is None else f"{r['margem']:.1f}%"
        classe = r["classe_abc"] or "-"
        ranking_rows.append(
            "<tr>"
            f"<td>{r['sku']}</td><td>{r['title'] or '-'}</td><td>{r['pedidos']}</td>"
            f"<td>{r['quantidade']}</td>"
            f"<td>{_fmt(r['preco_medio'])}</td>"
            f"<td>{_fmt(r['receita'])}</td><td>{_fmt(r['lucro'])}</td>"
            f"<td style='color:{cor};font-weight:bold'>{margem_txt}</td>"
            f"<td>{classe}</td>"
            "</tr>"
        )
    ranking_table = (
        "<table border='1' cellpadding='6' style='border-collapse:collapse'>"
        "<tr><th>SKU</th><th>Produto</th><th>Pedidos</th><th>Qtd</th><th>Preco medio</th>"
        "<th>Receita</th><th>Lucro</th><th>Margem</th><th>Classe ABC</th></tr>"
        + "".join(ranking_rows)
        + "</table>"
        if ranking_rows
        else "<p>Ainda sem dados suficientes pro ranking.</p>"
    )

    return HTMLResponse(
        "<head><meta http-equiv='refresh' content='60'>"
        "<script src='https://cdn.jsdelivr.net/npm/chart.js'></script></head>"
        "<h1>Dashboard DRE</h1>"
        f"<p style='color:#666'>{_fmt_sync_status()} - lido direto do banco local "
        "(instantaneo); recarrega sozinho a cada 60s so relendo o banco. "
        f"Historico total: {data['total_pedidos_historico']} pedido(s) pagos.</p>"
        f"{alerta_criticos}"
        f"<div style='display:flex;gap:16px;margin:16px 0;flex-wrap:wrap'>{cards}</div>"
        f"{seletor}"
        f"{graficos_html}"
        "<h2 style='margin-top:32px'>Ranking de produtos por lucro</h2>"
        f"{ranking_table}"
        "<p style='margin-top:16px'><a href='/orders'>Ver tabela de pedidos</a> | "
        "<a href='/erp'>Atualizar custos do ERP</a> | "
        "<a href='/custo-fixo'>Custo Fixo e Ponto de Equilibrio</a> | "
        f"<a href='/sync?next=/dashboard%3Flimit%3D{limit}%26periodo%3D{periodo}'>Sincronizar agora com o Mercado Livre</a></p>"
    )


@router.get("/api/dashboard")
def api_dashboard(limit: int = Query(50, le=50), periodo: str = Query("30d"), sync: int = Query(0)):
    """Mesmos dados de /dashboard em JSON, pro modulo /dashboard do HUB
    (Next.js) consumir. Reaproveita get_dashboard_data() sem alterar nenhuma
    logica de calculo - so serializa o que a pagina HTML ja usa.

    Desde 21/07/2026 (ver CONTEXT.md): NUNCA chama a API do ML aqui dentro
    - so agrega o que ja esta salvo no banco (instantaneo). O parametro
    `sync` continua aceito por compatibilidade com chamadas antigas, mas e
    ignorado: quem atualiza o banco agora e sempre app/sync_service.py
    (rotina automatica a cada 5 min + POST /api/sync do botao "Atualizar
    agora"). O campo `sync_status` do retorno traz ha quanto tempo foi a
    ultima sincronizacao real, pro frontend mostrar isso.
    """
    if periodo not in PERIODOS_GRAFICO:
        periodo = "30d"

    try:
        data = get_dashboard_data(periodo)
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro interno ao montar o dashboard", "traceback": traceback.format_exc()},
            status_code=500,
        )

    return {
        "aviso_atualizacao": None,
        "sync_status": sync_service.get_status(),
        "atualizado_em": datetime.now().isoformat(),
        **data,
    }


@router.get("/api/lobby-kpis")
def api_lobby_kpis(rng: str = Query("30d", alias="range"), sync: int = Query(0)):
    """Dados do topo do lobby: KPIs hoje/7d/30d/YTD com variacao % vs o
    periodo anterior equivalente, mais a serie diaria de faturamento e
    pedidos/ticket medio do intervalo escolhido no seletor do grafico.

    Sempre le so o que ja esta salvo localmente (nunca chama a API do ML) -
    o parametro `sync` e aceito por compatibilidade mas ignorado, pelo
    mesmo motivo de /api/dashboard acima.
    """
    if rng not in RANGE_DIAS_LOBBY:
        rng = "30d"

    try:
        data = get_lobby_data(rng)
    except Exception:
        return JSONResponse(
            {"error": True, "message": "Erro interno ao montar os KPIs do lobby", "traceback": traceback.format_exc()},
            status_code=500,
        )

    return {
        "aviso_atualizacao": None,
        "sync_status": sync_service.get_status(),
        "atualizado_em": datetime.now().isoformat(),
        **data,
    }
