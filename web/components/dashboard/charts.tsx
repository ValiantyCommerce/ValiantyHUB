"use client";

import {
  BarChart,
  Bar,
  Line,
  ComposedChart,
  PieChart,
  Pie,
  Cell,
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  ZAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatCurrencyBRL, formatPercent } from "@/lib/format";
import { CHART_COLORS, CANAL_PALETTE } from "@/lib/chart-colors";
import type { CanalBreakdown, ComposicaoFinanceira, RankingSku, SeriePeriodo } from "@/lib/types";

const AXIS_STYLE = { fontSize: 11, fill: "var(--color-muted-foreground)" };
const GRID_STROKE = "var(--color-border)";
const TOOLTIP_STYLE = {
  background: "var(--color-card)",
  border: "1px solid var(--color-border)",
  borderRadius: 8,
  fontSize: 12,
  color: "var(--color-foreground)",
};

function ChartCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card>
      <CardHeader className="pb-1">
        <CardTitle className="text-foreground">{title}</CardTitle>
      </CardHeader>
      <CardContent className="pt-2">{children}</CardContent>
    </Card>
  );
}

export function ComposicaoChart({ data }: { data: ComposicaoFinanceira }) {
  const row = [
    {
      name: `Receita Bruta (${formatCurrencyBRL(data.receita_bruta)})`,
      "Comissão ML": data.comissao_ml,
      "Frete líquido": data.frete_liquido,
      "Custo Produto": data.custo_produto,
      "Taxas MP extra": data.taxas_mp_extra,
      Reembolsos: data.reembolsos,
      Imposto: data.imposto,
      "Lucro Líquido": data.lucro_liquido,
    },
  ];
  return (
    <ChartCard title="Para onde vai o meu dinheiro">
      <ResponsiveContainer width="100%" height={140}>
        <BarChart data={row} layout="vertical" margin={{ left: 8, right: 16 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} horizontal={false} />
          <XAxis type="number" tick={AXIS_STYLE} tickFormatter={(v) => formatCurrencyBRL(v)} />
          <YAxis type="category" dataKey="name" tick={false} width={0} />
          <Tooltip
            contentStyle={TOOLTIP_STYLE}
            formatter={(v) => formatCurrencyBRL(Number(v))}
          />
          <Bar dataKey="Comissão ML" stackId="s" fill={CHART_COLORS.comissao} />
          <Bar dataKey="Frete líquido" stackId="s" fill={CHART_COLORS.frete} />
          <Bar dataKey="Custo Produto" stackId="s" fill={CHART_COLORS.custoProduto} />
          <Bar dataKey="Taxas MP extra" stackId="s" fill={CHART_COLORS.taxasMpExtra} />
          <Bar dataKey="Reembolsos" stackId="s" fill={CHART_COLORS.reembolsos} />
          <Bar dataKey="Imposto" stackId="s" fill={CHART_COLORS.imposto} />
          <Bar dataKey="Lucro Líquido" stackId="s" fill={CHART_COLORS.lucro} radius={[0, 4, 4, 0]} />
        </BarChart>
      </ResponsiveContainer>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {[
          ["Comissão ML", data.comissao_ml, CHART_COLORS.comissao],
          ["Frete líquido", data.frete_liquido, CHART_COLORS.frete],
          ["Custo Produto", data.custo_produto, CHART_COLORS.custoProduto],
          ["Taxas MP extra", data.taxas_mp_extra, CHART_COLORS.taxasMpExtra],
          ["Reembolsos", data.reembolsos, CHART_COLORS.reembolsos],
          ["Imposto", data.imposto, CHART_COLORS.imposto],
          ["Lucro Líquido", data.lucro_liquido, CHART_COLORS.lucro],
        ].map(([label, val, color]) => (
          <span key={label as string} className="flex items-center gap-1.5">
            <span className="size-2 rounded-full" style={{ background: color as string }} />
            {label}: <span className="font-tabular">{formatCurrencyBRL(val as number)}</span>
          </span>
        ))}
      </div>
    </ChartCard>
  );
}

export function MargemEvolucaoChart({ data }: { data: SeriePeriodo[] }) {
  return (
    <ChartCard title="Evolução da margem líquida (%)">
      <ResponsiveContainer width="100%" height={220}>
        <ComposedChart data={data} margin={{ left: 4, right: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} />
          <XAxis dataKey="label" tick={AXIS_STYLE} />
          <YAxis yAxisId="left" tick={AXIS_STYLE} tickFormatter={(v) => formatCurrencyBRL(v)} />
          <YAxis
            yAxisId="right"
            orientation="right"
            tick={AXIS_STYLE}
            tickFormatter={(v) => `${v}%`}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Legend wrapperStyle={{ fontSize: 11 }} />
          <Bar
            yAxisId="left"
            dataKey="lucro"
            name="Lucro Líquido (R$)"
            fill={`${CHART_COLORS.lucro}66`}
            radius={[3, 3, 0, 0]}
          />
          <Line
            yAxisId="right"
            type="monotone"
            dataKey="margem"
            name="Margem Líquida (%)"
            stroke={CHART_COLORS.margemLine}
            strokeWidth={2}
            dot={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function ParetoChart({ ranking }: { ranking: RankingSku[] }) {
  const top = ranking.filter((r) => r.lucro_acumulado_pct !== null).slice(0, 15);
  return (
    <ChartCard title="Curva ABC de lucro por produto (Pareto)">
      <ResponsiveContainer width="100%" height={240}>
        <ComposedChart data={top} margin={{ left: 4, right: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} />
          <XAxis dataKey="sku" tick={AXIS_STYLE} interval={0} angle={-30} textAnchor="end" height={60} />
          <YAxis yAxisId="left" tick={AXIS_STYLE} tickFormatter={(v) => formatCurrencyBRL(v)} />
          <YAxis
            yAxisId="right"
            orientation="right"
            domain={[0, 100]}
            tick={AXIS_STYLE}
            tickFormatter={(v) => `${v}%`}
          />
          <Tooltip contentStyle={TOOLTIP_STYLE} />
          <Bar yAxisId="left" dataKey="lucro" name="Lucro (R$)" fill={CHART_COLORS.lucro} radius={[3, 3, 0, 0]} />
          <Line
            yAxisId="right"
            type="monotone"
            dataKey="lucro_acumulado_pct"
            name="Acumulado (%)"
            stroke={CHART_COLORS.paretoLine}
            strokeWidth={2}
            dot={false}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function CanalChart({ data }: { data: CanalBreakdown[] }) {
  return (
    <ChartCard title="Vendas por canal/tipo de envio (R$)">
      <ResponsiveContainer width="100%" height={240}>
        <PieChart>
          <Pie data={data} dataKey="receita" nameKey="canal" innerRadius={50} outerRadius={85} paddingAngle={2}>
            {data.map((_, i) => (
              <Cell key={i} fill={CANAL_PALETTE[i % CANAL_PALETTE.length]} />
            ))}
          </Pie>
          <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v) => formatCurrencyBRL(Number(v))} />
          <Legend wrapperStyle={{ fontSize: 11 }} />
        </PieChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

export function DispersaoChart({ ranking }: { ranking: RankingSku[] }) {
  const pontos = ranking.filter((r) => r.preco_medio !== null && r.margem !== null);
  return (
    <ChartCard title="Preço de venda vs Margem de lucro (por SKU)">
      <ResponsiveContainer width="100%" height={240}>
        <ScatterChart margin={{ left: 4, right: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke={GRID_STROKE} />
          <XAxis
            type="number"
            dataKey="preco_medio"
            name="Preço médio"
            tick={AXIS_STYLE}
            tickFormatter={(v) => formatCurrencyBRL(v)}
          />
          <YAxis
            type="number"
            dataKey="margem"
            name="Margem"
            tick={AXIS_STYLE}
            tickFormatter={(v) => `${v}%`}
          />
          <ZAxis range={[60, 60]} />
          <Tooltip
            contentStyle={TOOLTIP_STYLE}
            formatter={(value, name) =>
              name === "Preço médio" ? formatCurrencyBRL(Number(value)) : formatPercent(Number(value))
            }
            labelFormatter={() => ""}
          />
          <Scatter data={pontos} fill={CHART_COLORS.dispersao} />
        </ScatterChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}
