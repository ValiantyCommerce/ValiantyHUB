"use client";

import { RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function PageToolbar({
  fetchedAt,
  refreshing,
  onRefresh,
  autoRefreshLabel,
}: {
  fetchedAt: Date | null;
  refreshing: boolean;
  onRefresh: () => void;
  autoRefreshLabel?: string;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
      <span>
        {fetchedAt
          ? `Atualizado as ${fetchedAt.toLocaleTimeString("pt-BR")}`
          : "Carregando..."}
        {autoRefreshLabel ? ` · ${autoRefreshLabel}` : ""}
      </span>
      <Button variant="outline" size="sm" onClick={onRefresh} disabled={refreshing}>
        <RefreshCw className={cn("size-3.5", refreshing && "animate-spin")} />
        Atualizar agora
      </Button>
    </div>
  );
}
