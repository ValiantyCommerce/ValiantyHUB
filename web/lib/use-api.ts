"use client";

import { useCallback, useEffect, useState } from "react";
import { apiGet, ApiError } from "@/lib/api-client";

interface UseApiOptions<T> {
  /** Se definido, refaz a chamada automaticamente a cada X ms (polling). */
  intervalMs?: number;
  enabled?: boolean;
  /** Chamado apos uma resposta bem-sucedida (fora do corpo sincrono do
   * effect - dentro do .then() - entao seguro pra derivar outro estado a
   * partir dela, ex.: desligar uma flag de "sincronizacao forcada" depois
   * da 1a carga). */
  onSuccess?: (data: T) => void;
}

interface UseApiResult<T> {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  refreshing: boolean;
  fetchedAt: Date | null;
  refetch: () => void;
}

/**
 * Hook de fetch simples pro backend FastAPI, com suporte a polling
 * (usado nos modulos que tinham auto-refresh na versao HTML antiga:
 * /orders e /dashboard recarregavam a cada 60s via meta refresh).
 *
 * `loading` so fica true na primeira carga; chamadas subsequentes
 * (polling ou refetch manual) usam `refreshing`, pra nao substituir a
 * tela inteira por um skeleton toda vez que o auto-refresh dispara.
 */
export function useApiQuery<T>(path: string, options: UseApiOptions<T> = {}): UseApiResult<T> {
  const { intervalMs, enabled = true, onSuccess } = options;
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [fetchedAt, setFetchedAt] = useState<Date | null>(null);
  const [tick, setTick] = useState(0);

  const fetchData = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!enabled) return;
    let cancelled = false;
    // Padrao de fetch-in-effect: liga o indicador de carregamento antes da
    // chamada assincrona, desliga no finally. Nao ha cascata real (so
    // reflete o estado da propria chamada em andamento).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setRefreshing(true);
    apiGet<T>(path)
      .then((result) => {
        if (cancelled) return;
        setData(result);
        setError(null);
        setFetchedAt(new Date());
        onSuccess?.(result);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err : new ApiError("Erro desconhecido ao consultar o backend."));
      })
      .finally(() => {
        if (cancelled) return;
        setLoading(false);
        setRefreshing(false);
      });
    return () => {
      cancelled = true;
    };
    // onSuccess de proposito fora do array de dependencias: as paginas passam
    // uma arrow function nova a cada render, e reagir a ela recriaria o
    // fetch em loop. Cada chamada aqui ja usa a versao mais recente (closure
    // sobre `onSuccess` capturada no momento do proprio efeito rodar).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, enabled, tick]);

  useEffect(() => {
    if (!intervalMs || !enabled) return;
    const id = setInterval(fetchData, intervalMs);
    return () => clearInterval(id);
  }, [intervalMs, enabled, fetchData]);

  return { data, error, loading, refreshing, fetchedAt, refetch: fetchData };
}
