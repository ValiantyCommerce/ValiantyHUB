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
}
