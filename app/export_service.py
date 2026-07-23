"""
Exportacao de relatorios pra Excel (.xlsx), CSV e PDF - item 4 do modulo
financeiro (ver CONTEXT.md, decisoes de 21/07/2026).

Decisao do usuario: os DOIS relatorios sao exportaveis (DRE Mensal
consolidado e a tabela de Pedidos), e quem escolhe o formato (xlsx, csv ou
pdf) na hora e o proprio usuario, na tela - entao os 3 formatos existem
pros 2 relatorios.

Cada funcao aqui recebe o MESMO dict que a rota JSON correspondente ja
devolve (api_dre_mensal / api_orders) - nao recalcula nada, so formata pra
download. Isso evita duplicar qualquer formula financeira aqui.
"""
import csv
import io

from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet


# ---------------------------------------------------------------------------
# DRE Mensal
# ---------------------------------------------------------------------------

def _dre_mensal_linhas(payload: dict) -> list[tuple[str, float | None, bool]]:
    """(rotulo, valor, e_subtotal) na mesma ordem contabil ja usada na tela
    /dre-mensal: Receita Bruta -> Deducoes -> Lucro Operacional -> Custo
    Fixo -> Lucro Liquido Final."""
    d = payload["dre"]
    return [
        ("Receita Bruta", d["receita_bruta"], False),
        ("(-) Comissão ML", -d["comissao_ml"], False),
        ("(-) Frete líquido", -d["frete_liquido"], False),
        ("(-) Taxas MP extra", -d["taxas_mp_extra"], False),
        ("(-) Reembolsos", -d["reembolsos"], False),
        ("(-) Custo do Produto", -d["custo_produto"], False),
        ("(-) Imposto", -d["imposto"], False),
        ("= Lucro Operacional", d["lucro_operacional"], True),
        ("(-) Custo Fixo", -d["custo_fixo_total"], False),
        ("= Lucro Líquido Final", d["lucro_liquido_final"], True),
    ]


def _fmt_moeda(v) -> str:
    if v is None:
        return "-"
    return f"R$ {v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _fmt_pct(v, casas=1) -> str:
    if v is None:
        return "-"
    return f"{v:.{casas}f}%"


def build_dre_mensal_xlsx(payload: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "DRE Mensal"

    ws["A1"] = f"DRE Mensal - {payload['mes_label']}"
    ws["A1"].font = Font(bold=True, size=14)
    ws.merge_cells("A1:B1")

    linha = 3
    for rotulo, valor, subtotal in _dre_mensal_linhas(payload):
        ws.cell(row=linha, column=1, value=rotulo)
        cel_valor = ws.cell(row=linha, column=2, value=valor)
        cel_valor.number_format = '"R$" #,##0.00'
        if subtotal:
            ws.cell(row=linha, column=1).font = Font(bold=True)
            cel_valor.font = Font(bold=True)
        linha += 1

    linha += 1
    ws.cell(row=linha, column=1, value="Margem Operacional").font = Font(bold=True)
    ws.cell(row=linha, column=2, value=_fmt_pct(payload["dre"]["margem_operacional_pct"]))
    linha += 1
    ws.cell(row=linha, column=1, value="Margem Líquida Final").font = Font(bold=True)
    ws.cell(row=linha, column=2, value=_fmt_pct(payload["dre"]["margem_final_pct"]))
    linha += 2

    meta = payload.get("meta") or {}
    if meta.get("margem_liquida_pct") is not None or meta.get("receita_bruta") is not None:
        ws.cell(row=linha, column=1, value="Meta de Receita Bruta").font = Font(italic=True)
        ws.cell(row=linha, column=2, value=_fmt_moeda(meta.get("receita_bruta")))
        linha += 1
        ws.cell(row=linha, column=1, value="Meta de Margem Líquida Final").font = Font(italic=True)
        ws.cell(row=linha, column=2, value=_fmt_pct(meta.get("margem_liquida_pct")))
        linha += 2

    for nome_bloco, bloco in (("Vs. mês anterior (MoM)", payload.get("comparacao_mom")),
                                ("Vs. mesmo mês ano passado (YoY)", payload.get("comparacao_yoy"))):
        if bloco and bloco.get("tem_dados"):
            ws.cell(row=linha, column=1, value=nome_bloco).font = Font(italic=True)
            ws.cell(row=linha, column=2, value=_fmt_pct(bloco.get("variacao_lucro_pct"), 2))
            linha += 1

    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 20

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_dre_mensal_csv(payload: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow([f"DRE Mensal - {payload['mes_label']}"])
    w.writerow([])
    for rotulo, valor, _subtotal in _dre_mensal_linhas(payload):
        w.writerow([rotulo, f"{valor:.2f}" if valor is not None else ""])
    w.writerow([])
    w.writerow(["Margem Operacional", _fmt_pct(payload["dre"]["margem_operacional_pct"])])
    w.writerow(["Margem Líquida Final", _fmt_pct(payload["dre"]["margem_final_pct"])])
    meta = payload.get("meta") or {}
    if meta.get("margem_liquida_pct") is not None or meta.get("receita_bruta") is not None:
        w.writerow([])
        w.writerow(["Meta de Receita Bruta", _fmt_moeda(meta.get("receita_bruta"))])
        w.writerow(["Meta de Margem Líquida Final", _fmt_pct(meta.get("margem_liquida_pct"))])
    return buf.getvalue().encode("utf-8-sig")  # BOM p/ abrir certo acentuado no Excel


def build_dre_mensal_pdf(payload: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=1.5 * cm, bottomMargin=1.5 * cm)
    styles = getSampleStyleSheet()
    elementos = [Paragraph(f"DRE Mensal - {payload['mes_label']}", styles["Title"]), Spacer(1, 12)]

    dados = [["Linha", "Valor"]]
    estilos_linha = []
    for i, (rotulo, valor, subtotal) in enumerate(_dre_mensal_linhas(payload), start=1):
        dados.append([rotulo, _fmt_moeda(valor)])
        if subtotal:
            estilos_linha.append(("FONTNAME", (0, i), (-1, i), "Helvetica-Bold"))
            estilos_linha.append(("LINEABOVE", (0, i), (-1, i), 0.75, colors.black))

    dados.append(["Margem Operacional", _fmt_pct(payload["dre"]["margem_operacional_pct"])])
    dados.append(["Margem Líquida Final", _fmt_pct(payload["dre"]["margem_final_pct"])])

    tabela = Table(dados, colWidths=[10 * cm, 6 * cm])
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f5132")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        *estilos_linha,
    ]))
    elementos.append(tabela)

    meta = payload.get("meta") or {}
    if meta.get("margem_liquida_pct") is not None or meta.get("receita_bruta") is not None:
        elementos.append(Spacer(1, 16))
        elementos.append(Paragraph("Meta do mês", styles["Heading3"]))
        dados_meta = [
            ["Meta de Receita Bruta", _fmt_moeda(meta.get("receita_bruta"))],
            ["Meta de Margem Líquida Final", _fmt_pct(meta.get("margem_liquida_pct"))],
        ]
        tabela_meta = Table(dados_meta, colWidths=[10 * cm, 6 * cm])
        tabela_meta.setStyle(TableStyle([
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ]))
        elementos.append(tabela_meta)

    doc.build(elementos)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Pedidos (/orders)
# ---------------------------------------------------------------------------

_COLUNAS_PEDIDOS = [
    ("order_id", "Pedido"),
    ("date_created", "Data"),
    ("status_label", "Status"),
    ("receita_bruta", "Receita Bruta"),
    ("comissao_ml", "Comissão ML"),
    ("frete", "Frete"),
    ("compensacao_flex", "Compensação Flex"),
    ("taxas_mp_extra", "Taxas MP extra"),
    ("custo_produto", "Custo Produto"),
    ("imposto", "Imposto"),
    ("valor_reembolsado", "Reembolso"),
    ("custo_fixo_rateado", "Custo Fixo rateado"),
    ("lucro_selecionado", "Lucro Líquido"),
    ("margem_selecionada", "Margem Líquida (%)"),
]


def _linha_pedido(o: dict) -> list:
    if o.get("venda_nula"):
        return [o.get("order_id"), o.get("date_created"), f"{o.get('status_label')} (não contabilizado)"] + ["-"] * 11
    valores = [o.get(campo) for campo, _rotulo in _COLUNAS_PEDIDOS[3:]]
    return [o.get("order_id"), o.get("date_created"), o.get("status_label")] + valores


def build_orders_xlsx(payload: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Pedidos"

    for col, (_campo, rotulo) in enumerate(_COLUNAS_PEDIDOS, start=1):
        c = ws.cell(row=1, column=col, value=rotulo)
        c.font = Font(bold=True, color="FFFFFF")
        c.alignment = Alignment(horizontal="center")
        c.fill = PatternFill(start_color="0F5132", end_color="0F5132", fill_type="solid")

    linha = 2
    for o in payload.get("orders", []):
        valores = _linha_pedido(o)
        for col, v in enumerate(valores, start=1):
            cel = ws.cell(row=linha, column=col, value=v)
            campo = _COLUNAS_PEDIDOS[col - 1][0]
            if campo == "margem_selecionada" and isinstance(v, (int, float)):
                cel.number_format = "0.00%"
                cel.value = v / 100
            elif campo not in ("order_id", "date_created", "status_label") and isinstance(v, (int, float)):
                cel.number_format = '"R$" #,##0.00'
        linha += 1

    for col in range(1, len(_COLUNAS_PEDIDOS) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 16

    resumo = payload.get("resumo", {})
    linha += 1
    ws.cell(row=linha, column=1, value="Resumo do período").font = Font(bold=True)
    linha += 1
    ws.cell(row=linha, column=1, value="Receita bruta total")
    ws.cell(row=linha, column=2, value=resumo.get("receita_bruta_total"))
    linha += 1
    ws.cell(row=linha, column=1, value="Lucro líquido total")
    ws.cell(row=linha, column=2, value=resumo.get("lucro_liquido_total"))
    linha += 1
    ws.cell(row=linha, column=1, value="Margem líquida geral")
    ws.cell(row=linha, column=2, value=_fmt_pct(resumo.get("margem_liquida_geral"), 2))

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_orders_csv(payload: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow([rotulo for _campo, rotulo in _COLUNAS_PEDIDOS])
    for o in payload.get("orders", []):
        w.writerow(_linha_pedido(o))
    w.writerow([])
    resumo = payload.get("resumo", {})
    w.writerow(["Receita bruta total", resumo.get("receita_bruta_total")])
    w.writerow(["Lucro líquido total", resumo.get("lucro_liquido_total")])
    w.writerow(["Margem líquida geral", _fmt_pct(resumo.get("margem_liquida_geral"), 2)])
    return buf.getvalue().encode("utf-8-sig")


def build_orders_pdf(payload: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=1 * cm, bottomMargin=1 * cm)
    styles = getSampleStyleSheet()
    elementos = [Paragraph("Pedidos - DRE por pedido", styles["Title"]), Spacer(1, 10)]

    cabecalho = [rotulo for _campo, rotulo in _COLUNAS_PEDIDOS]
    dados = [cabecalho]
    for o in payload.get("orders", []):
        linha = _linha_pedido(o)
        linha_fmt = [linha[0], linha[1], linha[2]]
        for campo, v in zip((c for c, _r in _COLUNAS_PEDIDOS[3:]), linha[3:]):
            if v == "-" or v is None:
                linha_fmt.append("-")
            elif campo == "margem_selecionada":
                linha_fmt.append(_fmt_pct(v, 2))
            else:
                linha_fmt.append(_fmt_moeda(v))
        dados.append(linha_fmt)

    tabela = Table(dados, repeatRows=1)
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f5132")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f2f2")]),
    ]))
    elementos.append(tabela)

    resumo = payload.get("resumo", {})
    elementos.append(Spacer(1, 14))
    elementos.append(Paragraph(
        f"Receita bruta total: {_fmt_moeda(resumo.get('receita_bruta_total'))} | "
        f"Lucro líquido total: {_fmt_moeda(resumo.get('lucro_liquido_total'))} | "
        f"Margem líquida geral: {_fmt_pct(resumo.get('margem_liquida_geral'), 2)}",
        styles["Normal"],
    ))

    doc.build(elementos)
    return buf.getvalue()
