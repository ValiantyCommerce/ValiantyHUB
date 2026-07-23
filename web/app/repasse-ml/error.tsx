"use client";

import { AlertOctagon } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";

export default function Error({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <Alert variant="danger">
      <AlertOctagon className="mt-0.5 size-4 shrink-0" />
      <div className="flex-1">
        <AlertTitle>Algo quebrou ao renderizar este módulo</AlertTitle>
        <AlertDescription className="mt-1">{error.message || "Erro inesperado."}</AlertDescription>
        <Button variant="outline" size="sm" className="mt-3" onClick={reset}>
          Tentar de novo
        </Button>
      </div>
    </Alert>
  );
}
