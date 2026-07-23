"""
Calculadora de Custo Fixo + Ponto de Equilibrio.

Conceitos (resumo das fontes usadas - ver CONTEXT.md secao 'Etapa 8' pra
referencias completas):

- Custo fixo = soma de tudo que a empresa paga todo mes independente do
  volume de vendas (aluguel, pro-labore, softwares, etc.).
- Ponto de Equilibrio Contabil = considera TODOS os custos fixos, inclusive
  depreciacao (desvalorizacao de equipamento/patrimonio, nao gera saida de
  caixa mas precisa ser provisionada).
- Ponto de Equilibrio Financeiro = exclui a depreciacao (foca so no que
  realmente sai do caixa).
- Margem de Contribuicao = Receita - Custos Variaveis (comissao, frete,
  custo do produto, imposto, taxas extra do MP). No sistema, isso e
  exatamente o 'lucro_liquido' que ja calculamos por pedido (o calculo do
  DRE atual nao inclui custo fixo em lugar nenhum) - entao a Margem de
  Contribuicao % de um periodo = lucro_liquido total / receita bruta total
  desse periodo. Isso ja vem naturalmente ponderada pelo mix real de vendas
  (nao e uma media simples entre produtos), que e o metodo recomendado pra
  ponto de equilibrio com varios produtos.
- Ponto de Equilibrio (R$) = Custo Fixo Total / Margem de Contribuicao %
- Ponto de Equilibrio (pedidos) = Ponto de Equilibrio (R$) / ticket medio

Rateio de custo fixo por produto: por participacao na receita (%) - o
criterio mais usado em contabilidade de custos pra ratear fixo entre
produtos diferentes, e o mesmo criterio recomendado pra ponto de
equilibrio multiproduto (pondera pelo mix real de vendas, nao por uma
media simples entre SKUs).
"""

# Categorias predefinidas, com base no material levantado pelo usuario.
# 'depreciacao' fica separada de proposito: e a unica categoria que NAO
# entra no Ponto de Equilibrio Financeiro (nao gera saida de caixa).
CATEGORIAS = [
    {"id": "aluguel_condominio", "label": "Aluguel / Condomínio / IPTU",
     "ajuda": "Espaço físico: escritório, loja, depósito de estoque."},
    {"id": "salarios_fixos", "label": "Salários fixos da equipe",
     "ajuda": "Funcionários administrativos/operacionais sem comissão."},
    {"id": "pro_labore", "label": "Pró-labore (retirada dos sócios)",
     "ajuda": "O 'salário' de quem gerencia o negócio. Erro comum: esquecer de incluir."},
    {"id": "encargos_sociais", "label": "Encargos sociais (FGTS, INSS da folha fixa)",
     "ajuda": "Tributos sobre a folha de pagamento fixa."},
    {"id": "plataforma_software", "label": "Plataforma de e-commerce / Softwares / ERP / CRM",
     "ajuda": "Mensalidade da loja virtual, licenças de software, ferramentas."},
    {"id": "internet_telefone", "label": "Internet / Telefone / Hospedagem / Domínio",
     "ajuda": "Comunicação e infraestrutura online."},
    {"id": "contabilidade_juridico", "label": "Contabilidade / Jurídico",
     "ajuda": "Mensalidade de escritório de contabilidade ou assessoria jurídica."},
    {"id": "tarifas_bancarias", "label": "Tarifas bancárias / Anuidades de cartão",
     "ajuda": "Manutenção de conta, anuidade de cartão corporativo."},
    {"id": "marketing_fixo", "label": "Marketing (orçamento fixo mensal)",
     "ajuda": "Só entra aqui se for um valor FIXO definido por mês, independente do retorno."},
    {"id": "depreciacao", "label": "Depreciação (máquinas, computadores, móveis)",
     "ajuda": "Desvalorização de equipamentos ao longo do tempo. Não gera saída de caixa "
              "agora, mas deve ser provisionada pra troca futura - por isso fica de fora "
              "do Ponto de Equilíbrio Financeiro."},
    {"id": "reenvio_flex_reembolsado", "label": "Reenvio de pacote Flex (quando o ML reembolsa)",
     "ajuda": "Quando o Mercado Livre reembolsa o envio Flex, você paga uma empresa terceira "
              "pra despachar o pacote de novo. Some aqui o total gasto com isso no mês "
              "(pedido do usuário, 21/07/2026 - ver CONTEXT.md). Ainda não há identificação "
              "automática de quais pedidos tiveram esse caso - o valor é digitado manualmente."},
    {"id": "outros_fixos", "label": "Outros custos fixos",
     "ajuda": "Segurança, limpeza, manutenção ou qualquer outro gasto fixo não listado acima."},
]

CATEGORIAS_IDS = [c["id"] for c in CATEGORIAS]


def calcular_totais(categorias: dict, extras: list) -> dict:
    """categorias: {id_categoria: valor}. extras: [{'nome':..., 'valor':...}, ...].

    Retorna os totais contabil (tudo) e financeiro (tudo menos depreciacao),
    mais o valor de depreciacao isolado (pra mostrar a diferenca na tela).
    """
    categorias = categorias or {}
    extras = extras or []

    soma_categorias = sum(float(categorias.get(cid) or 0) for cid in CATEGORIAS_IDS)
    soma_extras = sum(float(e.get("valor") or 0) for e in extras)
    depreciacao = float(categorias.get("depreciacao") or 0)

    total_contabil = round(soma_categorias + soma_extras, 2)
    total_financeiro = round(total_contabil - depreciacao, 2)

    return {
        "total_contabil": total_contabil,
        "total_financeiro": total_financeiro,
        "depreciacao": round(depreciacao, 2),
        "soma_extras": round(soma_extras, 2),
    }


def ratear_por_produto(custo_fixo_total: float, ranking: list) -> list:
    """Rateia o custo fixo total entre os produtos do 'ranking' (formato de
    dashboard._ranking_sku: cada item tem 'receita' e 'lucro' do periodo),
    proporcional a participacao de cada SKU na receita do periodo.

    Adiciona em cada item: participacao_pct, custo_fixo_rateado,
    lucro_com_custo_fixo, margem_com_custo_fixo_pct.
    """
    receita_total = sum(r["receita"] for r in ranking)
    resultado = []
    for r in ranking:
        item = dict(r)
        if receita_total > 0:
            participacao = item["receita"] / receita_total
        else:
            participacao = 0.0
        custo_fixo_rateado = round(custo_fixo_total * participacao, 2)
        lucro_com_custo_fixo = round(item["lucro"] - custo_fixo_rateado, 2)
        margem_com_custo_fixo_pct = (
            round((lucro_com_custo_fixo / item["receita"]) * 100, 2) if item["receita"] else None
        )
        item["participacao_pct"] = round(participacao * 100, 2)
        item["custo_fixo_rateado"] = custo_fixo_rateado
        item["lucro_com_custo_fixo"] = lucro_com_custo_fixo
        item["margem_com_custo_fixo_pct"] = margem_com_custo_fixo_pct
        resultado.append(item)

    resultado.sort(key=lambda x: x["lucro_com_custo_fixo"], reverse=True)
    return resultado


def calcular_ponto_equilibrio(custo_fixo_total: float, composicao: dict) -> dict:
    """composicao: formato de dashboard._composicao_from_rows (tem
    'receita_bruta', 'lucro_liquido' e 'pedidos' do periodo usado como
    referencia pra Margem de Contribuicao e ticket medio).

    Retorna None nos campos de resultado quando nao da pra calcular
    (sem vendas no periodo, ou margem de contribuicao <= 0 - nesse caso a
    loja perde dinheiro a cada venda adicional e nao existe ponto de
    equilibrio possivel so aumentando volume).
    """
    receita = composicao.get("receita_bruta") or 0
    lucro = composicao.get("lucro_liquido") or 0
    pedidos = composicao.get("pedidos") or 0

    if receita <= 0 or pedidos <= 0:
        return {
            "margem_contribuicao_pct": None,
            "ticket_medio": None,
            "pe_reais": None,
            "pe_pedidos": None,
            "aviso": "Sem vendas no período de referência - não dá pra calcular a margem de "
                     "contribuição. Ajuste o período ou registre vendas antes de calcular.",
        }

    margem_contribuicao_pct = (lucro / receita) * 100
    ticket_medio = round(receita / pedidos, 2)

    if margem_contribuicao_pct <= 0:
        return {
            "margem_contribuicao_pct": round(margem_contribuicao_pct, 2),
            "ticket_medio": ticket_medio,
            "pe_reais": None,
            "pe_pedidos": None,
            "aviso": "A margem de contribuição do período é zero ou negativa - cada venda "
                     "adicional não cobre nem os custos variáveis dela. Vender mais não "
                     "resolve sozinho: revise preço, frete ou custo dos produtos primeiro.",
        }

    pe_reais = round(custo_fixo_total / (margem_contribuicao_pct / 100), 2) if custo_fixo_total > 0 else 0.0
    pe_pedidos = round(pe_reais / ticket_medio, 1) if ticket_medio else None

    return {
        "margem_contribuicao_pct": round(margem_contribuicao_pct, 2),
        "ticket_medio": ticket_medio,
        "pe_reais": pe_reais,
        "pe_pedidos": pe_pedidos,
        "aviso": None,
    }
