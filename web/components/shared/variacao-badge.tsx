import { Minus, TrendingDown, TrendingUp } from "lucide-react";
import { formatPercent } from "@/lib/format";

/** Badge de variacao % (MoM/YoY) - seta pra cima/verde, pra baixo/vermelho,
 * ou "—" quando nao ha base de comparacao (ex.: mes sem historico ainda).
 * Compartilhado entre /dre-mensal e o card "Resumo do mes" do /dashboard
 * (ver CONTEXT.md, item 3 do modulo financeiro, 21/07/2026). */
export function VariacaoBadge({ pct }: { pct: number | null }) {
  if (pct === null || pct === undefined) {
    return (
      <span className="flex items-center gap-1 text-sm text-muted-foreground">
        <Minus className="size-3.5" /> sem dado
      </span>
    );
  }
  const positivo = pct > 0;
  const zero = pct === 0;
  const Icon = zero ? Minus : positivo ? TrendingUp : TrendingDown;
  const cor = zero ? "text-muted-foreground" : positivo ? "text-success" : "text-danger";
  return (
    <span className={`flex items-center gap-1 font-tabular text-sm font-medium ${cor}`}>
      <Icon className="size-3.5" />
      {positivo && "+"}
      {formatPercent(pct)}
    </span>
  );
}
