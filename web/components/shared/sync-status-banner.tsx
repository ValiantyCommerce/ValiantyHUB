"use client";

import type { SyncStatus } from "@/lib/use-sync-status";
import { formatSyncLabel } from "@/lib/use-sync-status";

/**
 * Aviso discreto de "ha quanto tempo os dados foram sincronizados com o
 * Mercado Livre" + eventual erro da ultima sincronizacao em background.
 * Ver web/lib/use-sync-status.ts e CONTEXT.md (21/07/2026).
 */
export function SyncStatusBanner({ status }: { status: SyncStatus | null }) {
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
      {status?.sincronizando ? (
        <>
          <span className="size-1.5 animate-pulse rounded-full bg-accent" />
          <span className="text-accent">Sincronizando com o Mercado Livre em segundo plano...</span>
        </>
      ) : (
        <span>{formatSyncLabel(status)}</span>
      )}
      {status?.ultimo_erro && (
        <span className="text-warning">· aviso na última sincronização: {status.ultimo_erro}</span>
      )}
    </div>
  );
}
