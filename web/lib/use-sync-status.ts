"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet, apiPost } from "@/lib/api-client";

export interface SyncStatus {
  sincronizando: boolean;
  ultima_sincronizacao_em: number | null;
  segundos_desde_ultima_sincronizacao: number | null;
  ultima_sincronizacao_ok: boolean | null;
  ultimo_erro: string | null;
  pedidos_na_ultima_sincronizacao: number | null;
  duracao_ultima_sincronizacao_ms: number | null;
}

/**
 * Status da sincronizacao em background com a API do Mercado Livre.
 *
 * Substitui o padrao antigo de `sync=1` na 1a carga de cada pagina (ver
 * ARCHITECTURE.md/CONTEXT.md, mudanca de 21/07/2026): agora o backend
 * SEMPRE le so do banco local nas rotas /api/orders, /api/dashboard,
 * /api/repasses etc. Quem mantem o banco atualizado e uma rotina
 * automatica no backend (a cada 5 min) + o botao "Atualizar agora"
 * (POST /api/sync). Este hook so consulta GET /api/sync/status (nunca
 * chama a API do ML direto) pra mostrar "atualizado ha X min" e permite
 * disparar uma sincronizacao manual.
 */
export function useSyncStatus(pollMs = 15_000) {
  const [status, setStatus] = useState<SyncStatus | null>(null);
  const [triggering, setTriggering] = useState(false);

  const refresh = useCallback(() => {
    apiGet<SyncStatus>("/api/sync/status")
      .then(setStatus)
      .catch(() => {
        // Falha silenciosa aqui de proposito - se o backend estiver fora
        // do ar, os outros hooks de dados (useApiQuery) ja mostram o
        // ApiErrorAlert visivel; nao vale duplicar o aviso so por causa
        // do status de sincronizacao.
      });
  }, []);

  useEffect(() => {
    refresh();
    const id = setInterval(refresh, pollMs);
    return () => clearInterval(id);
  }, [refresh, pollMs]);

  const triggerSync = useCallback(async () => {
    setTriggering(true);
    try {
      const result = await apiPost<SyncStatus>("/api/sync", {});
      setStatus(result);
    } catch {
      // POST /api/sync nunca derruba por erro de API do ML (o backend
      // registra o erro em sync_state) - um erro aqui e so de conexao com
      // o proprio backend local.
    } finally {
      setTriggering(false);
    }
  }, []);

  return { status, triggering, refresh, triggerSync };
}

export function formatSyncLabel(status: SyncStatus | null): string {
  if (!status) return "Carregando status de sincronizacao...";
  if (status.segundos_desde_ultima_sincronizacao === null || status.segundos_desde_ultima_sincronizacao === undefined) {
    return "Ainda sem nenhuma sincronizacao concluida";
  }
  const segs = status.segundos_desde_ultima_sincronizacao;
  if (segs < 60) return "Dados sincronizados agora mesmo";
  if (segs < 3600) return `Dados sincronizados ha ${Math.floor(segs / 60)} min`;
  const horas = Math.floor(segs / 3600);
  const min = String(Math.floor((segs % 3600) / 60)).padStart(2, "0");
  return `Dados sincronizados ha ${horas}h${min}`;
}
