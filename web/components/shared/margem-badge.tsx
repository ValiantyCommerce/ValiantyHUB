import { Badge } from "@/components/ui/badge";
import { formatPercent } from "@/lib/format";
import type { MargemStatus } from "@/lib/types";

const LABELS: Record<MargemStatus, string> = {
  saudavel: "Saudável",
  atencao: "Atenção",
  critica: "Crítica",
};

const VARIANTS: Record<MargemStatus, "success" | "warning" | "danger"> = {
  saudavel: "success",
  atencao: "warning",
  critica: "danger",
};

export function MargemBadge({
  status,
  value,
}: {
  status: MargemStatus | null;
  value: number | null;
}) {
  if (!status || value === null) {
    return <span className="font-tabular text-muted-foreground">—</span>;
  }
  return (
    <div className="flex items-center gap-1.5">
      <span className="font-tabular font-medium">{formatPercent(value)}</span>
      <Badge variant={VARIANTS[status]}>{LABELS[status]}</Badge>
    </div>
  );
}

export function MargemLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      <span className="flex items-center gap-1.5">
        <span className="size-2 rounded-full bg-success" /> Saudável (a partir de 12,01%)
      </span>
      <span className="flex items-center gap-1.5">
        <span className="size-2 rounded-full bg-warning" /> Atenção (8% a 12%)
      </span>
      <span className="flex items-center gap-1.5">
        <span className="size-2 rounded-full bg-danger" /> Crítica (abaixo de 8%)
      </span>
    </div>
  );
}
