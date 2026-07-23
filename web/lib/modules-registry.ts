/**
 * Registro central dos modulos do HUB.
 *
 * Regra de ouro do projeto: adicionar um modulo novo = criar uma pasta em
 * /app + adicionar uma entrada aqui. O lobby (app/page.tsx), a sidebar
 * (components/shell/sidebar.tsx) e as paginas de grupo (app/[group]/page.tsx)
 * leem essa lista dinamicamente — nunca editar essas telas na mao pra um
 * modulo novo aparecer.
 *
 * `icon` referencia uma chave de components/shell/module-icon.tsx (mapa de
 * icones lucide-react), nao o componente em si — mantem esse arquivo como
 * dado puro, sem JSX.
 *
 * Grupos: modulos podem pertencer a um `group` (ex.: "financeiro"). O lobby
 * mostra 1 card por grupo em vez de 1 card por modulo (pra nao poluir a
 * tela conforme o HUB cresce) — clicar no grupo abre `/[group]`, uma
 * pagina generica que lista os modulos daquele grupo. Modulo sem `group`
 * aparece direto no lobby como card individual. Criar um grupo novo =
 * so adicionar uma entrada em `moduleGroups`, nenhuma pasta nova precisa
 * ser criada (a rota `/[group]` e generica).
 */

export type ModuleStatus = "active" | "beta" | "coming-soon";

export interface ModuleDefinition {
  slug: string;
  name: string;
  description: string;
  icon: string;
  route: string;
  status: ModuleStatus;
  group?: string;
}

export interface ModuleGroup {
  slug: string;
  name: string;
  description: string;
  icon: string;
}

export const moduleGroups: ModuleGroup[] = [
  {
    slug: "financeiro",
    name: "Financeiro",
    description: "DRE, indicadores de venda e conciliação de repasses do Mercado Livre.",
    icon: "Wallet",
  },
];

export const modulesRegistry: ModuleDefinition[] = [
  {
    slug: "custo-fixo",
    name: "Custo Fixo",
    description:
      "Calculadora de custo fixo mensal, ponto de equilíbrio (contábil e financeiro) e rateio por produto.",
    icon: "Calculator",
    route: "/custo-fixo",
    status: "active",
    group: "financeiro",
  },
  {
    slug: "dre",
    name: "DRE",
    description:
      "Demonstrativo de resultado por pedido do Mercado Livre: receita, comissão, frete, custo do produto, imposto e margem líquida.",
    icon: "Receipt",
    route: "/dre",
    status: "active",
    group: "financeiro",
  },
  {
    slug: "dre-mensal",
    name: "DRE Mensal",
    description:
      "DRE consolidado do mês em formato contábil (Receita Bruta, deduções, Lucro Operacional e Lucro Líquido Final após custo fixo).",
    icon: "Scale",
    route: "/dre-mensal",
    status: "active",
    group: "financeiro",
  },
  {
    slug: "dashboard",
    name: "Dashboard",
    description:
      "KPIs por período, composição da receita, evolução de margem, curva ABC de produtos e canais de envio.",
    icon: "LayoutDashboard",
    route: "/dashboard",
    status: "active",
    group: "financeiro",
  },
  {
    slug: "repasse-ml",
    name: "Repasse ML",
    description:
      "Conciliação de repasses do Mercado Pago: valores já recebidos, pendências e alertas de prazo de entrega.",
    icon: "Landmark",
    route: "/repasse-ml",
    status: "active",
    group: "financeiro",
  },
  {
    slug: "precificacao",
    name: "Precificação",
    description:
      "Calculadora de preço de venda: simula o resultado no anúncio Clássico e no Premium lado a lado antes de publicar ou reajustar.",
    icon: "Tag",
    route: "/precificacao",
    status: "active",
    // Sem `group` de proposito (pedido do usuario, 22/07/2026): aparece
    // como card individual ABAIXO do grupo "Financeiro" no lobby e na
    // sidebar, mas nao "dentro" dele (nao entra no accordion nem na pagina
    // /financeiro). Sidebar nao mostra mais o rotulo "Outros modulos" pra
    // isso (ver components/shell/sidebar.tsx) - so lista o modulo direto.
  },
];

export function getModuleBySlug(slug: string): ModuleDefinition | undefined {
  return modulesRegistry.find((m) => m.slug === slug);
}

export function getGroupBySlug(slug: string): ModuleGroup | undefined {
  return moduleGroups.find((g) => g.slug === slug);
}

export function getModulesInGroup(groupSlug: string): ModuleDefinition[] {
  return modulesRegistry.filter((m) => m.group === groupSlug);
}

/** Modulos sem grupo — aparecem como card individual no lobby. */
export function getStandaloneModules(): ModuleDefinition[] {
  return modulesRegistry.filter((m) => !m.group);
}
