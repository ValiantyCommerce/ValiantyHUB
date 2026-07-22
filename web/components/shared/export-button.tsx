"use client";

import { Download } from "lucide-react";
import { API_BASE_URL } from "@/lib/api-client";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const FORMATOS: { value: "xlsx" | "csv" | "pdf"; label: string }[] = [
  { value: "xlsx", label: "Excel (.xlsx)" },
  { value: "csv", label: "CSV" },
  { value: "pdf", label: "PDF" },
];

/**
 * Botao de exportar com escolha de formato (item 4 do modulo financeiro,
 * 21/07/2026) - decisao do usuario: quem escolhe o formato (xlsx, csv ou
 * pdf) e ele, na hora, entao os 3 formatos ficam sempre disponiveis aqui.
 * Usa <details>/<summary> nativo em vez de um componente de dropdown novo
 * (o projeto ainda nao tem um) - menos uma dependencia pra manter.
 * O download em si e so um link direto pro backend (GET com
 * Content-Disposition: attachment) - o navegador cuida do resto.
 */
export function ExportButton({
  basePath,
  params,
}: {
  basePath: string;
  params?: Record<string, string | number | string[] | undefined>;
}) {
  function href(formato: string) {
    const usp = new URLSearchParams();
    for (const [k, v] of Object.entries(params ?? {})) {
      if (v === undefined || v === null) continue;
      if (Array.isArray(v)) {
        v.forEach((item) => usp.append(k, item));
      } else {
        usp.set(k, String(v));
      }
    }
    usp.set("formato", formato);
    return `${API_BASE_URL}${basePath}?${usp.toString()}`;
  }

  return (
    <details className="group relative inline-block">
      <summary
        className={cn(buttonVariants({ variant: "outline", size: "sm" }), "cursor-pointer list-none")}
      >
        <Download className="size-3.5" />
        Exportar
      </summary>
      <div className="absolute right-0 z-10 mt-1 w-40 rounded-md border border-border bg-card p-1 shadow-md">
        {FORMATOS.map((f) => (
          <a
            key={f.value}
            href={href(f.value)}
            className="block rounded px-2 py-1.5 text-sm text-card-foreground hover:bg-muted"
          >
            {f.label}
          </a>
        ))}
      </div>
    </details>
  );
}
