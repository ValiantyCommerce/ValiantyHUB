"use client";

import { motion } from "framer-motion";
import { ModuleCard } from "@/components/shared/module-card";
import { EASE_OUT_EXPO } from "@/lib/motion";
import type { ModuleDefinition } from "@/lib/modules-registry";

const gridVariants = {
  hidden: {},
  show: { transition: { staggerChildren: 0.09, delayChildren: 0.05 } },
};
const cardVariants = {
  hidden: { opacity: 0, y: 24, scale: 0.96 },
  show: { opacity: 1, y: 0, scale: 1, transition: { duration: 0.45, ease: EASE_OUT_EXPO } },
};

/**
 * Grid de modulos com entrada em cascata (usado em /[group] - "quando
 * clicar em Financeiro, mostra as funcoes com animacao"). Client component
 * separado do page.tsx do grupo (que fica async/server pra resolver
 * `params` e `notFound()` do jeito normal do Next).
 */
export function AnimatedModuleGrid({ modules }: { modules: ModuleDefinition[] }) {
  return (
    <motion.div
      initial="hidden"
      animate="show"
      variants={gridVariants}
      className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
    >
      {modules.map((mod) => (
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
  );
}
