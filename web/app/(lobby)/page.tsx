"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { moduleGroups, getModulesInGroup, getStandaloneModules } from "@/lib/modules-registry";
import { ModuleCard } from "@/components/shared/module-card";
import { QuickStats } from "@/components/lobby/quick-stats";
import { EASE_OUT_EXPO } from "@/lib/motion";

function groupDescription(groupSlug: string, fallback: string) {
  const nomes = getModulesInGroup(groupSlug).map((m) => m.name);
  return nomes.length ? `${nomes.join(", ")}.` : fallback;
}

function saudacao(hora: number) {
  if (hora < 6) return "Boa madrugada";
  if (hora < 12) return "Bom dia";
  if (hora < 18) return "Boa tarde";
  return "Boa noite";
}

const gridVariants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.08, delayChildren: 0.1 } },
};
const cardVariants = {
  hidden: { opacity: 0, y: 20, scale: 0.98 },
  show: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.5, ease: EASE_OUT_EXPO } },
};

export default function LobbyPage() {
  const standalone = getStandaloneModules();
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    // Mesmo padrao do theme-toggle: hora certa so existe no client (SSR
    // sempre renderiza sem data pra nao gerar mismatch de hidratacao).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setNow(new Date());
    // A cada segundo (nao 30s) - o relogio ticando e parte do reforco visual
    // de "isso e ao vivo" pedido pelo usuario (20/07/2026).
    const id = setInterval(() => setNow(new Date()), 1_000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="mx-auto min-h-[calc(100vh-8rem)] max-w-6xl space-y-10">
      <motion.div
        initial={{ opacity: 0, y: -12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, ease: EASE_OUT_EXPO }}
        className="flex flex-wrap items-end justify-between gap-4 pt-2"
      >
        <div>
          <div className="mb-1.5 flex items-center gap-2 text-xs text-muted-foreground">
            <span className="relative flex size-2">
              <span className="pulse-dot absolute inline-flex size-2 rounded-full bg-success" />
            </span>
            <span className="font-medium uppercase tracking-wide text-success">Painel ao vivo</span>
            {now && (
              <span>
                · {now.toLocaleDateString("pt-BR", { weekday: "long", day: "2-digit", month: "long" })}
              </span>
            )}
          </div>
          <h1 className="gradient-text text-3xl font-bold tracking-tight sm:text-4xl">
            {now ? saudacao(now.getHours()) : "Bem-vindo"}, Valianty.
          </h1>
          <p className="mt-2 max-w-xl text-sm text-muted-foreground">
            Dado real, decisao rapida. Tudo que voce precisa acompanhar hoje, num lugar so.
          </p>
        </div>
        {now && (
          <div className="hidden shrink-0 flex-col items-end font-tabular text-muted-foreground sm:flex">
            <span className="text-2xl font-semibold text-foreground">
              {now.toLocaleTimeString("pt-BR")}
            </span>
            <span className="text-[11px]">horario local</span>
          </div>
        )}
      </motion.div>

      <QuickStats />

      <div>
        <div className="mb-3">
          <h2 className="text-sm font-semibold text-foreground">Modulos</h2>
          <p className="text-xs text-muted-foreground">
            Novos modulos aparecem aqui automaticamente assim que forem registrados.
          </p>
        </div>

        <motion.div
          initial="hidden"
          animate="show"
          variants={gridVariants}
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
        >
          {moduleGroups.map((group) => (
            <motion.div key={group.slug} variants={cardVariants}>
              <ModuleCard
                icon={group.icon}
                name={group.name}
                description={groupDescription(group.slug, group.description)}
                href={`/${group.slug}`}
                variant="glass"
              />
            </motion.div>
          ))}
          {standalone.map((mod) => (
            <motion.div key={mod.slug} variants={cardVariants}>
              <ModuleCard
                icon={mod.icon}
                name={mod.name}
                description={mod.description}
                href={mod.route}
                status={mod.status}
                variant="glass"
              />
            </motion.div>
          ))}
        </motion.div>
      </div>
    </div>
  );
}
