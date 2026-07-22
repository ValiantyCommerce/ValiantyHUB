import * as React from "react";
import { Sidebar } from "@/components/shell/sidebar";
import { Header } from "@/components/shell/header";
import { AmbientBackground } from "@/components/lobby/ambient-background";

export function AppShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-dvh overflow-hidden bg-background text-foreground">
      <Sidebar />
      {/* Coluna de conteudo e `relative` pra ancorar o brilho ambiente
          (AmbientBackground = absolute inset-0) atras de todas as telas,
          cobrindo a area inteira a direita da sidebar sem recorte. */}
      <div className="relative flex flex-1 flex-col overflow-hidden">
        <AmbientBackground />
        <div className="relative z-10 flex flex-1 flex-col overflow-hidden">
          <Header />
          <main className="flex-1 overflow-y-auto p-6">{children}</main>
        </div>
      </div>
    </div>
  );
}
