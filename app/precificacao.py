"""
Calculadora de Precificacao - simula o resultado de venda no Mercado Livre
(anuncio Classico x Premium, lado a lado) ANTES de publicar ou reajustar um
anuncio. Diferente do DRE (app/dre.py, que reconstroi o resultado de um
pedido ja acontecido), aqui tudo e simulado: o produto pode nem ter SKU
ainda, entao nao ha integracao com o ERP - custo do produto e digitado na
mao.

Ver CONTEXT.md, secao "Calculadora de Precificacao" (22/07/2026), pra:
- a formula completa (mesma logica algebrica do DRE, generalizada pros 2
  modos de calculo abaixo);
- a hipotese NAO confirmada do endpoint de comissao por MLB
  (GET /sites/MLB/listing_prices);
- a pendencia do toggle "Supermercado (Full Super)" - so informativo por
  enquanto, regra de calculo ainda nao definida pelo usuario.
"""
import re

from . import ml_client
from .dre import classify_margem

# 'listing_type_id' e o nome que a API do Mercado Livre usa (hipotese, ver
# CONTEXT.md) pra identificar cada modalidade de anuncio no endpoint de
# listing_prices - 'gold_special' = Classico, 'gold_pro' = Premium.
MODALIDADES = [
    {"id": "classico", "label": "Clássico", "listing_type_id": "gold_special"},
    {"id": "premium", "label": "Premium", "listing_type_id": "gold_pro"},
]


def extrair_mlb_id(texto: str):
    """Extrai o ID do anuncio (ex.: 'MLB1234567890') de um link colado ou
    do proprio ID digitado direto. Aceita 'https://produto.mercadolivre.
    com.br/MLB-1234567890-...', 'MLB-1234567890' ou 'MLB1234567890'."""
    if not texto:
        return None
    match = re.search(r"MLB-?(\d+)", texto.upper())
    if not match:
        return None
    return f"MLB{match.group(1)}"


def buscar_comissao_mlb(mlb_ou_link: str, preco_referencia: float = None) -> dict:
    """Busca a categoria do anuncio (GET /items/{MLB_ID}) e as comissoes de
    Classico/Premium pra aquela categoria+faixa de preco (GET /sites/MLB/
    listing_prices). Os campos de % continuam editaveis manualmente na tela
    mesmo quando essa busca funciona - isso so pre-preenche.

    HIPOTESE NAO CONFIRMADA COM DADO REAL (ver CONTEXT.md, pendencia
    registrada em 22/07/2026 - o sandbox de testes nao tem acesso a
    internet publica): a resposta de listing_prices e uma lista com 1 item
    por modalidade de anuncio, cada um com 'listing_type_id' ('gold_special'
    /'gold_pro') e 'sale_fee_amount' (valor em R$ da comissao naquele
    preco). Se a API tambem devolver um campo de percentual pronto
    ('sale_fee_percent'), usamos ele; senao derivamos a % aqui
    (sale_fee_amount / preco * 100).

    'preco_referencia': preco a usar na consulta - a comissao do ML pode
    variar por faixa de preco dentro da mesma categoria. Se o usuario ja
    preencheu o Preco de Venda (Modo A), usamos esse valor; se ainda nao
    (Modo B - o preco e o que estamos tentando descobrir), usamos o preco
    ATUAL do proprio anuncio (campo 'price' de GET /items/{MLB_ID}) como
    melhor aproximacao disponivel. E so um fallback tecnico de qual preco
    consultar - nao inventa nenhuma regra de margem/negocio.
    """
    mlb_id = extrair_mlb_id(mlb_ou_link)
    if not mlb_id:
        return {"erro": "Não foi possível identificar o MLB no texto informado."}

    try:
        item = ml_client.get_item(mlb_id)
    except Exception as exc:
        return {"erro": f"Falha ao buscar o anúncio {mlb_id}: {exc}"}

    category_id = item.get("category_id")
    item_price = item.get("price")
    item_title = item.get("title")
    if not category_id:
        return {
            "erro": f"Anúncio {mlb_id} encontrado, mas sem category_id na resposta.",
            "mlb_id": mlb_id,
            "item_title": item_title,
        }

    preco_consulta = preco_referencia if preco_referencia else item_price
    if not preco_consulta:
        return {
            "erro": (
                f"Anúncio {mlb_id} encontrado (categoria {category_id}), mas sem preço pra "
                "consultar a comissão - informe o Preço de Venda ou tente novamente."
            ),
            "mlb_id": mlb_id,
            "category_id": category_id,
            "item_title": item_title,
        }

    try:
        precos = ml_client.get_listing_prices(preco_consulta, category_id)
    except Exception as exc:
        return {
            "erro": f"Falha ao buscar as taxas de comissão: {exc}",
            "mlb_id": mlb_id,
            "category_id": category_id,
            "item_title": item_title,
        }

    resultado = {
        "mlb_id": mlb_id,
        "category_id": category_id,
        "item_title": item_title,
        "item_price": item_price,
        "preco_usado_na_consulta": preco_consulta,
        "comissao_classico_pct": None,
        "comissao_premium_pct": None,
        "erro": None,
    }
    for entrada in precos or []:
        listing_type = entrada.get("listing_type_id")
        fee_amount = entrada.get("sale_fee_amount")
        fee_pct = entrada.get("sale_fee_percent")
        if fee_pct is None and fee_amount is not None and preco_consulta:
            # Arredonda pra 1 casa decimal, nao 2 - as faixas de comissao do
            # ML sao numeros "redondos" (ex.: 11,5% / 12% / 16% / 17%).
            # Corrigido em 22/07/2026: com 2 casas, a divisao fee_amount/preco
            # (fee_amount ja vem arredondado em centavos pela API) dava
            # 11,48% pra uma comissao que na verdade e 11,5% - conferido pelo
            # usuario com um MLB real.
            fee_pct = round((fee_amount / preco_consulta) * 100, 1)
        if listing_type == "gold_special":
            resultado["comissao_classico_pct"] = fee_pct
        elif listing_type == "gold_pro":
            resultado["comissao_premium_pct"] = fee_pct

    if resultado["comissao_classico_pct"] is None and resultado["comissao_premium_pct"] is None:
        resultado["erro"] = (
            "A API respondeu, mas não foi possível identificar as taxas de Clássico/Premium no "
            "formato esperado (hipótese ainda não confirmada - ver CONTEXT.md). Preencha as "
            "comissões manualmente."
        )
    return resultado


def _num(v):
    try:
        return float(v) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def _calcular_com_preco(
    preco_venda, comissao_pct, imposto_pct, custo_operacional_valor,
    custo_operacional_modo, custos_fixos_rs, investimento,
) -> dict:
    """Dado o preco de venda (ja definido - veio do usuario no Modo A, ou
    ja resolvido pelo Modo B), calcula comissao/imposto/custo operacional
    em R$, lucro, margem %, markup % e ROI-lucro %. Mesma formula usada
    pelos 2 modos (ver CONTEXT.md), reaproveitada aqui uma unica vez."""
    comissao_frac = comissao_pct / 100
    imposto_frac = imposto_pct / 100
    custo_operacional_frac = (
        (custo_operacional_valor / 100) if custo_operacional_modo == "percentual" else 0.0
    )
    percentuais_frac = comissao_frac + imposto_frac + custo_operacional_frac

    comissao_rs = round(preco_venda * comissao_frac, 2)
    imposto_rs = round(preco_venda * imposto_frac, 2)
    custo_operacional_rs = (
        round(preco_venda * custo_operacional_frac, 2)
        if custo_operacional_modo == "percentual"
        else round(custo_operacional_valor, 2)
    )

    lucro = round(preco_venda - (preco_venda * percentuais_frac) - custos_fixos_rs, 2)
    margem_pct = round((lucro / preco_venda) * 100, 2) if preco_venda else None

    # Markup e sobre o CUSTO, margem e sobre o PRECO - conceitos diferentes,
    # deixados separados na tela de proposito (ver CONTEXT.md/task).
    custo_total = round(custos_fixos_rs + (preco_venda * percentuais_frac), 2)
    markup_pct = round(((preco_venda - custo_total) / custo_total) * 100, 2) if custo_total > 0 else None

    roi_pct = round((lucro / investimento) * 100, 2) if investimento > 0 else None

    return {
        "preco_venda": round(preco_venda, 2),
        "comissao_pct": comissao_pct,
        "comissao_rs": comissao_rs,
        "imposto_rs": imposto_rs,
        "custo_operacional_rs": custo_operacional_rs,
        "lucro": lucro,
        "margem_pct": margem_pct,
        "margem_status": classify_margem(margem_pct),
        "markup_pct": markup_pct,
        "roi_pct": roi_pct,
        "custo_total": custo_total,
        "inviavel": False,
        "aviso": None,
    }


def _calcular_preco_modo_b(
    lucro_desejado_valor, lucro_desejado_modo, comissao_pct, imposto_pct,
    custo_operacional_valor, custo_operacional_modo, custos_fixos_rs,
):
    """Resolve o preco MINIMO necessario pra bater o lucro desejado (Modo
    B). Salvaguarda (mesmo principio do ponto de equilibrio da Etapa 8 em
    custo_fixo.py): se o denominador for <= 0, a meta e matematicamente
    impossivel com essas taxas - devolve (None, aviso) em vez de um preco
    quebrado/negativo."""
    comissao_frac = comissao_pct / 100
    imposto_frac = imposto_pct / 100
    custo_operacional_frac = (
        (custo_operacional_valor / 100) if custo_operacional_modo == "percentual" else 0.0
    )
    percentuais_frac = comissao_frac + imposto_frac + custo_operacional_frac

    if lucro_desejado_modo == "percentual":
        denom = 1 - percentuais_frac - (lucro_desejado_valor / 100)
    else:
        denom = 1 - percentuais_frac

    if denom <= 0:
        return None, (
            "Meta inviável com os custos e taxas informados: somando comissão, imposto, custo "
            "operacional (e a margem desejada, se em %), o total passa de 100% da receita - não "
            "existe preço que bata essa meta. Reduza a margem desejada ou revise os custos "
            "percentuais."
        )

    if lucro_desejado_modo == "percentual":
        preco = custos_fixos_rs / denom
    else:
        preco = (lucro_desejado_valor + custos_fixos_rs) / denom

    if preco <= 0:
        return None, "O preço mínimo calculado ficou zero ou negativo - revise os valores informados."

    return preco, None


def _comparar_meta(resultado_modo_a: dict, lucro_desejado_valor, lucro_desejado_modo) -> dict:
    """Quando Preco de Venda E Lucro Desejado vem preenchidos ao mesmo
    tempo, o Preco de Venda tem prioridade (Modo A) e o Lucro Desejado vira
    so uma referencia visual - mostra se a margem/lucro resultante bateu ou
    ficou abaixo da meta, sem derivar o preco a partir dela."""
    if lucro_desejado_modo == "percentual":
        margem_pct = resultado_modo_a.get("margem_pct")
        diferenca = round(margem_pct - lucro_desejado_valor, 2) if margem_pct is not None else None
        bateu = diferenca is not None and diferenca >= 0
    else:
        lucro = resultado_modo_a.get("lucro")
        diferenca = round(lucro - lucro_desejado_valor, 2) if lucro is not None else None
        bateu = diferenca is not None and diferenca >= 0
    return {
        "tipo": lucro_desejado_modo,
        "meta": lucro_desejado_valor,
        "bateu": bateu,
        "diferenca": diferenca,
    }


def _montar_deducoes(r: dict, frete, custo_produto_total, embalagem, custo_operacional_valor, imposto_pct) -> list:
    """Linhas de deducao mostradas em vermelho no card - Comissao, Frete e
    Custo do Produto sempre aparecem; Embalagem/Custo Operacional/Imposto
    so aparecem se tiverem sido preenchidos (mesmo padrao pedido pro
    resto da tela)."""
    if r.get("inviavel"):
        return []
    itens = [
        {"label": "Comissão ML", "valor": r["comissao_rs"]},
        {"label": "Frete", "valor": round(frete, 2)},
        {"label": "Custo do Produto", "valor": round(custo_produto_total, 2)},
    ]
    if embalagem:
        itens.append({"label": "Embalagem", "valor": round(embalagem, 2)})
    if custo_operacional_valor:
        itens.append({"label": "Custo Operacional", "valor": r["custo_operacional_rs"]})
    if imposto_pct:
        itens.append({"label": "Imposto", "valor": r["imposto_rs"]})
    return itens


def calcular_precificacao(payload: dict) -> dict:
    """Orquestra o calculo completo (Modo A ou B, decidido pelo campo que
    ficou vazio) pras 2 modalidades (Classico e Premium) - ver CONTEXT.md
    "Calculadora de Precificacao" pra formula e regra de prioridade quando
    Preco de Venda E Lucro Desejado vem preenchidos ao mesmo tempo."""
    nome_produto = (payload.get("nome_produto") or "").strip()
    preco_venda_in = payload.get("preco_venda")
    custo_produto_unit = _num(payload.get("custo_produto"))
    embalagem = _num(payload.get("embalagem"))
    try:
        kit_qtd = int(payload.get("kit_qtd") or 1)
    except (TypeError, ValueError):
        kit_qtd = 1
    kit_qtd = kit_qtd if kit_qtd > 0 else 1
    imposto_pct = _num(payload.get("imposto_pct"))
    custo_operacional_valor = _num(payload.get("custo_operacional_valor"))
    custo_operacional_modo = payload.get("custo_operacional_modo") or "valor"  # "valor" | "percentual"
    lucro_desejado_in = payload.get("lucro_desejado_valor")
    lucro_desejado_modo = payload.get("lucro_desejado_modo") or "percentual"  # "valor" | "percentual"
    frete = _num(payload.get("frete"))
    antecipacao_pct = payload.get("antecipacao_pct")  # so informativo, nunca entra em nenhuma conta

    custo_produto_total = round(custo_produto_unit * kit_qtd, 2)
    custos_fixos_rs = round(
        frete + custo_produto_total + embalagem
        + (custo_operacional_valor if custo_operacional_modo == "valor" else 0.0),
        2,
    )
    # Base do ROI - confirmado batendo com o exemplo numerico do usuario:
    # nao inclui frete nem comissao, so o que foi de fato investido no
    # produto em si (ver CONTEXT.md).
    investimento = round(custo_produto_total + embalagem, 2)

    preco_preenchido = preco_venda_in not in (None, "")
    lucro_preenchido = lucro_desejado_in not in (None, "")

    # Preco de Venda tem prioridade quando os 2 vem preenchidos (regra do
    # usuario) - so cai no Modo B (margem->preco) se o preco estiver vazio
    # E o lucro desejado estiver preenchido.
    if preco_preenchido:
        modo_usado = "A"
    elif lucro_preenchido:
        modo_usado = "B"
    else:
        modo_usado = "A"

    resultados = {}
    for mod in MODALIDADES:
        comissao_pct = _num(payload.get(f"comissao_{mod['id']}_pct"))

        if preco_preenchido:
            preco_venda = _num(preco_venda_in)
            r = _calcular_com_preco(
                preco_venda, comissao_pct, imposto_pct, custo_operacional_valor,
                custo_operacional_modo, custos_fixos_rs, investimento,
            )
            if lucro_preenchido:
                r["meta_referencia"] = _comparar_meta(r, _num(lucro_desejado_in), lucro_desejado_modo)
            else:
                r["meta_referencia"] = None
        elif lucro_preenchido:
            preco_calculado, aviso = _calcular_preco_modo_b(
                _num(lucro_desejado_in), lucro_desejado_modo, comissao_pct, imposto_pct,
                custo_operacional_valor, custo_operacional_modo, custos_fixos_rs,
            )
            if aviso:
                r = {
                    "preco_venda": None, "comissao_pct": comissao_pct, "lucro": None,
                    "margem_pct": None, "margem_status": None, "markup_pct": None, "roi_pct": None,
                    "inviavel": True, "aviso": aviso, "meta_referencia": None,
                }
            else:
                r = _calcular_com_preco(
                    preco_calculado, comissao_pct, imposto_pct, custo_operacional_valor,
                    custo_operacional_modo, custos_fixos_rs, investimento,
                )
                r["meta_referencia"] = None
        else:
            r = {
                "preco_venda": None, "comissao_pct": comissao_pct, "lucro": None,
                "margem_pct": None, "margem_status": None, "markup_pct": None, "roi_pct": None,
                "inviavel": True,
                "aviso": "Preencha o Preço de Venda ou o Lucro Desejado pra calcular.",
                "meta_referencia": None,
            }

        r["deducoes"] = _montar_deducoes(
            r, frete, custo_produto_total, embalagem, custo_operacional_valor, imposto_pct
        )
        resultados[mod["id"]] = r

    return {
        "nome_produto": nome_produto,
        "modo_usado": modo_usado,
        "custos_fixos_rs": custos_fixos_rs,
        "investimento": investimento,
        "custo_produto_total": custo_produto_total,
        "antecipacao_pct": antecipacao_pct,
        "classico": resultados["classico"],
        "premium": resultados["premium"],
    }
