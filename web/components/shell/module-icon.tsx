import {
  Receipt,
  LayoutDashboard,
  Landmark,
  Boxes,
  Wallet,
  ShoppingBag,
  Package,
  Clock,
  Calculator,
  Scale,
  Tag,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * Mapa de icones disponiveis pro modules-registry.ts. Adicionar um icone
 * novo pra um modulo futuro = adicionar uma entrada aqui, referenciada pela
 * chave string no registro (mantem o registro como dado puro, sem JSX).
 */
const ICONS: Record<string, LucideIcon> = {
  Receipt,
  LayoutDashboard,
  Landmark,
  Boxes,
  Wallet,
  ShoppingBag,
  Package,
  Clock,
  Calculator,
  Scale,
  Tag,
};

export function ModuleIcon({
  name,
  className,
}: {
  name: string;
  className?: string;
}) {
  const Icon = ICONS[name] ?? Boxes;
  return <Icon className={cn("size-5", className)} />;
}
