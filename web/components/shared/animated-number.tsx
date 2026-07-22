"use client";

import { useEffect, useRef } from "react";
import { animate } from "framer-motion";
import { EASE_OUT_EXPO } from "@/lib/motion";

export function AnimatedNumber({
  value,
  format,
}: {
  value: number;
  format: (n: number) => string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const prev = useRef(0);

  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    const controls = animate(prev.current, value, {
      duration: 0.9,
      ease: EASE_OUT_EXPO,
      onUpdate(v) {
        node.textContent = format(v);
      },
    });
    prev.current = value;
    return () => controls.stop();
  }, [value, format]);

  return <span ref={ref}>{format(value)}</span>;
}
