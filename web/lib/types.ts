/**
 * Tipos espelhando exatamente o JSON devolvido pelo FastAPI (ver
 * app/orders.py::api_orders, app/dashboard_routes.py::api_dashboard,
 * app/conciliacao_routes.py::api_repasses). Mudou um campo la, muda aqui.
 */

export type MargemStatus = "saudavel" | "atencao" | "critica";

export interface OrderItem {
  sku: string | null;
  title: string | null;
  quantity: number;
  unit_price: number;
  custo_unit: number | null;
}

export interface OrderDre {
  order_id: number;
  date_created: string | null;
  status: string;
  status_label: string;
  venda_nula: boolean;
  receita_bruta: number;
  comissao_ml: number | null;
  frete: number | null;
  frete_erro?: string | null;
  is_flex: boolean;
  logistic_type: string | null;
  compensacao_flex: number | null;
  custo_produto: number | null;
  skus_sem_custo: string[];
  imposto: number | null;
  lucro_liquido: number | null;
  margem_liquida_pct: number | null;
  margem_status: MargemStatus | null;
  items: OrderItem[];
  taxas_mp_extra: number | null;
  valor_reembolsado: number | null;
  conciliacao_erro: string | null;
  outros_charges_nao_classificados: unknown[];
  custo_fixo_rateado: number | null;
  custo_fixo_pct: number | null;
  lucro_selecionado: number | null;
  margem_selecionada: number | null;
  margem_status_selecionada: MargemStatus | null;
}

export interface ComponenteMargem {
  id: string;
  label: string;
}

export interface OrdersResumo {
  pedidos_pagos_considerados: number;
  pedidos_incompletos: number;
  receita_bruta_total: number;
  lucro_liquido_total: number;
  margem_liquida_geral: number | null;
  margem_status_geral: MargemStatus | null;
  custo_fixo_indisponivel_no_periodo: boolean;
}

export interface OrdersResponse {
  seller_id: string;
  total: number | null;
  orders: OrderDre[];
  erp: { exists: boolean; path?: string | null };
  resumo: OrdersResumo;
  componentes: {
    disponiveis: ComponenteMargem[];
    default: string[];
    selecionados: string[];
    custom: boolean;
  };
}

export interface KpiWindow {
  receita: number;
  lucro: number;
  pedidos: number;
  margem: number | null;
}

export interface ComposicaoFinanceira {
  receita_bruta: number;
  comissao_ml: number;
  frete_liquido: number;
  custo_produto: number;
  taxas_mp_extra: number;
  reembolsos: number;
  imposto: number;
  lucro_liquido: number;
  pedidos: number;
}

export interface SeriePeriodo {
  label: string;
  receita: number;
  lucro: number;
  margem: number | null;
  pedidos: number;
}

export interface CanalBreakdown {
  canal: string;
  pedidos: number;
  receita: number;
  lucro: number;
  margem: number | null;
  participacao_pct: number;
}

export interface RankingSku {
  sku: string;
  title: string | null;
  pedidos: number;
  quantidade: number;
  receita: number;
  lucro: number;
  margem: number | null;
  preco_medio: number | null;
  margem_status: MargemStatus | null;
  lucro_acumulado_pct: number | null;
  classe_abc: "A" | "B" | "C" | null;
}

export interface KpiComVariacao {
  receita: number;
  lucro: number;
  pedidos: number;
  margem: number | null;
  variacao_pct: number | null;
  receita_periodo_anterior: number;
}

export type LobbyRange = "7d" | "30d" | "90d" | "12m";

export interface LobbyKpisResponse {
  aviso_atualizacao: string | null;
  atualizado_em: string;
  kpi_hoje: KpiComVariacao;
  kpi_7d: KpiComVariacao;
  kpi_30d: KpiComVariacao;
  kpi_ytd: KpiComVariacao;
  range_grafico: LobbyRange;
  daily_series: SeriePeriodo[];
  pedidos_periodo: number;
  receita_periodo: number;
  ticket_medio_periodo: number | null;
  total_pedidos_historico: number;
}

export interface DashboardResponse {
  aviso_atualizacao: string | null;
  atualizado_em: string;
  kpi_hoje: KpiWindow;
  kpi_semana: KpiWindow;
  kpi_mes: KpiWindow;
  kpi_6m: KpiWindow;
  kpi_1y: KpiWindow;
  contagem_status: { saudavel: number; atencao: number; critica: number };
  total_pedidos_historico: number;
  periodo_grafico: string;
  granularidade: string;
  daily_series: SeriePeriodo[];
  margem_series: SeriePeriodo[];
  composicao: ComposicaoFinanceira;
  canal_breakdown: CanalBreakdown[];
  ranking: RankingSku[];
}

export interface RepasseRow {
  order_id: number;
  date_created: string | null;
  status: string;
  net_received_amount: number | null;
  money_release_status: string | null;
  money_release_date: string | null;
  taxas_mp_extra: number | null;
  conciliacao_erro: string | null;
  estimated_delivery_date: string | null;
  prazo_entrega_estourado: boolean | number;
  shipment_status: string | null;
  shipment_substatus: string | null;
  dias_desde_venda: number | null;
  order_status_label: string;
  shipment_status_label: string;
  shipment_substatus_label: string;
}

export interface RepassesTotais {
  total_recebido: number;
  total_a_receber: number;
  qtd_recebidos: number;
  qtd_a_receber: number;
  qtd_erro: number;
  qtd_atrasados: number;
}

export interface RepassesResponse {
  aviso_sync: string | null;
  atualizado_em: string;
  totais: RepassesTotais;
  pendentes: RepasseRow[];
  recebidos: RepasseRow[];
  erros: RepasseRow[];
  atrasados: RepasseRow[];
}


export interface CategoriaDefinicao {
  id: string;
  label: string;
  ajuda: string;
}

export interface CustoFixoExtraLine {
  nome: string;
  valor: number;
}

export interface PontoEquilibrio {
  margem_contribuicao_pct: number | null;
  ticket_medio: number | null;
  pe_reais: number | null;
  pe_pedidos: number | null;
  aviso: string | null;
}

export interface RateioProduto {
  sku: string;
  title: string | null;
  receita: number;
  lucro: number;
  participacao_pct: number;
  custo_fixo_rateado: number;
  lucro_com_custo_fixo: number;
  margem_com_custo_fixo_pct: number | null;
}

export interface CustoFixoTotais {
  total_contabil: number;
  total_financeiro: number;
  depreciacao: number;
}

export interface CustoFixoResultado {
  totais: CustoFixoTotais;
  ponto_equilibrio_contabil: PontoEquilibrio;
  ponto_equilibrio_financeiro: PontoEquilibrio;
  rateio_por_produto: RateioProduto[];
  usou_fallback_historico: boolean;
  total_pedidos_historico: number;
}

export interface DreMensalLinhas {
  receita_bruta: number;
  comissao_ml: number;
  frete_liquido: number;
  taxas_mp_extra: number;
  reembolsos: number;
  custo_produto: number;
  imposto: number;
  lucro_operacional: number;
  margem_operacional_pct: number | null;
  custo_fixo_total: number;
  lucro_liquido_final: number;
  margem_final_pct: number | null;
}

export interface DreMensalMeta {
  receita_bruta: number | null;
  /** Meta de margem liquida final, em % (nao R$) - decisao do usuario em
   * 21/07/2026: comparar R$ de lucro entre meses de faturamento diferente
   * nao fazia sentido; % de margem e o que ele acompanha de verdade. */
  margem_liquida_pct: number | null;
  origem: "salvo" | "fallback" | "vazio";
  mes_fallback_usado: string | null;
}

export interface DreMensalRealizadoVsMeta {
  receita_pct: number | null;
  receita_atingida: boolean | null;
  /** Diferenca em pontos percentuais entre a margem realizada e a meta
   * (positivo = acima da meta). */
  margem_diferenca_pp: number | null;
  margem_atingida: boolean | null;
}

export interface DreMensalComparacao {
  mes: string;
  mes_label: string;
  tem_dados: boolean;
  receita_bruta: number | null;
  lucro_liquido_final: number | null;
  variacao_receita_pct: number | null;
  variacao_lucro_pct: number | null;
}

export interface DreMensalResponse {
  mes: string;
  mes_label: string;
  mes_anterior: string;
  mes_proximo: string;
  mes_atual_calendario: string;
  tem_vendas_no_mes: boolean;
  pedidos_no_mes: number;
  dre: DreMensalLinhas;
  custo_fixo_indisponivel: boolean;
  custo_fixo_mes_usado: string | null;
  custo_fixo_e_fallback: boolean;
  meta: DreMensalMeta;
  realizado_vs_meta: DreMensalRealizadoVsMeta;
  comparacao_mom: DreMensalComparacao;
  comparacao_yoy: DreMensalComparacao;
}

export interface AlertasStatus {
  ativo: boolean;
  configurado: boolean;
  horario_configurado: string;
  email_destino: string | null;
  ultimo_resumo_enviado_em: string | null;
  ultimo_resumo_ok: boolean | null;
  ultimo_resumo_erro: string | null;
  ultimo_resumo_qtd_criticos: number | null;
}

export interface PrecificacaoDeducaoLinha {
  label: string;
  valor: number;
}

export interface PrecificacaoMetaReferencia {
  tipo: "valor" | "percentual";
  meta: number;
  bateu: boolean;
  diferenca: number | null;
}

export interface PrecificacaoModalidadeResultado {
  preco_venda: number | null;
  comissao_pct: number;
  comissao_rs?: number;
  imposto_rs?: number;
  custo_operacional_rs?: number;
  lucro: number | null;
  margem_pct: number | null;
  margem_status: MargemStatus | null;
  markup_pct: number | null;
  roi_pct: number | null;
  custo_total?: number;
  inviavel: boolean;
  aviso: string | null;
  meta_referencia: PrecificacaoMetaReferencia | null;
  deducoes: PrecificacaoDeducaoLinha[];
}

export interface PrecificacaoResultado {
  nome_produto: string;
  modo_usado: "A" | "B";
  custos_fixos_rs: number;
  investimento: number;
  custo_produto_total: number;
  antecipacao_pct: number | null;
  classico: PrecificacaoModalidadeResultado;
  premium: PrecificacaoModalidadeResultado;
}

export interface PrecificacaoHistoricoItem {
  id: number;
  created_at: number;
  nome_produto: string;
  modo_usado: string;
  inputs: Record<string, unknown>;
  classico: PrecificacaoModalidadeResultado;
  premium: PrecificacaoModalidadeResultado;
}

export interface PrecificacaoCalcularResponse {
  id: number;
  resultado: PrecificacaoResultado;
  historico: PrecificacaoHistoricoItem[];
}

export interface PrecificacaoHistoricoResponse {
  historico: PrecificacaoHistoricoItem[];
}

export interface PrecificacaoMlbInfo {
  mlb_id?: string;
  category_id?: string;
  item_title?: string | null;
  item_price?: number | null;
  preco_usado_na_consulta?: number | null;
  comissao_classico_pct?: number | null;
  comissao_premium_pct?: number | null;
  erro?: string | null;
}

export interface CustoFixoResponse {
  mes: string;
  mes_label: string;
  categorias: Record<string, number>;
  extras: CustoFixoExtraLine[];
  categorias_definicoes: CategoriaDefinicao[];
  origem: "salvo" | "fallback" | "vazio";
  mes_fallback_usado: string | null;
  ja_calculado_neste_mes: boolean;
  resultado: CustoFixoResultado | null;
  /** Aliquota efetiva de imposto (item 6, 21/07/2026) - ver CONTEXT.md.
   * 'aliquota_imposto_pct' e o que foi CADASTRADO pra este mes (null se
   * nenhum); 'aliquota_imposto_efetiva_pct' e o que esta REALMENTE em uso
   * no DRE (com fallback ja resolvido). */
  aliquota_imposto_pct: number | null;
  aliquota_imposto_efetiva_pct: number;
  aliquota_imposto_origem: "salvo" | "fallback" | "padrao_env";
  aliquota_imposto_mes_fallback_usado: string | null;
}
