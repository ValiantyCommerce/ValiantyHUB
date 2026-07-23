"""
Leitura do custo de produto exportado do ERP, casado por SKU.

Aceita .xls, .xlsx ou .csv. Detecta as colunas de SKU e Custo por nome
(com alguma tolerancia de variacao), pra funcionar com o "Relatorio de
Precos de Produtos" do ERP Olist e formatos parecidos.
"""
import io
import time
from pathlib import Path

import pandas as pd

from .config import settings

ERP_FILE_PATH = Path(settings.DATABASE_PATH).parent / "custos_erp.xlsx"

_SKU_COL_CANDIDATES = ["código (sku)", "codigo (sku)", "sku", "código", "codigo"]
_CUSTO_COL_CANDIDATES = [
    "custo",
    "custo unitario",
    "custo unitário",
    "preco de custo",
    "preço de custo",
]


def _find_col(columns, candidates):
    lower_map = {str(c).strip().lower(): c for c in columns}
    for cand in candidates:
        if cand in lower_map:
            return lower_map[cand]
    return None


def _read_dataframe(file_bytes: bytes, filename: str) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    buffer = io.BytesIO(file_bytes)
    if suffix == ".csv":
        return pd.read_csv(buffer)
    if suffix in (".xls", ".xlsx"):
        return pd.read_excel(buffer)
    raise ValueError(f"Formato não suportado: '{suffix}'. Use .xls, .xlsx ou .csv")


def _resolve_source_path():
    """Acha o arquivo configurado em ERP_SOURCE_PATH no disco. Se o caminho
    exato nao existir e nao tiver extensao, tenta .xls/.xlsx/.csv."""
    raw = (settings.ERP_SOURCE_PATH or "").strip()
    if not raw:
        return None
    p = Path(raw)
    if p.exists():
        return p
    if not p.suffix:
        for ext in (".xls", ".xlsx", ".csv"):
            candidate = p.with_suffix(ext)
            if candidate.exists():
                return candidate
    return None


def _dataframe_to_costs(df: pd.DataFrame) -> dict:
    sku_col = _find_col(df.columns, _SKU_COL_CANDIDATES)
    custo_col = _find_col(df.columns, _CUSTO_COL_CANDIDATES)
    if not sku_col or not custo_col:
        raise ValueError(
            "Não encontrei as colunas de SKU e/ou Custo nesse arquivo. "
            f"Colunas encontradas: {list(df.columns)}"
        )
    df = df[[sku_col, custo_col]].copy()
    df.columns = ["sku", "custo"]
    df["sku"] = df["sku"].astype(str).str.strip()
    df["custo"] = pd.to_numeric(df["custo"], errors="coerce")
    df = df.dropna(subset=["sku", "custo"])
    df = df[df["sku"] != ""]
    return {row["sku"]: float(row["custo"]) for _, row in df.iterrows()}


def _read_costs_from_local_path(path: Path) -> dict:
    with open(path, "rb") as f:
        content = f.read()
    df = _read_dataframe(content, path.name)
    return _dataframe_to_costs(df)


def save_erp_file(file_bytes: bytes, filename: str) -> int:
    """Valida, normaliza e salva a lista de custos. Retorna quantos SKUs foram carregados."""
    df = _read_dataframe(file_bytes, filename)

    sku_col = _find_col(df.columns, _SKU_COL_CANDIDATES)
    custo_col = _find_col(df.columns, _CUSTO_COL_CANDIDATES)
    if not sku_col or not custo_col:
        raise ValueError(
            "Não encontrei as colunas de SKU e/ou Custo nesse arquivo. "
            f"Colunas encontradas: {list(df.columns)}"
        )

    df = df[[sku_col, custo_col]].copy()
    df.columns = ["sku", "custo"]
    df["sku"] = df["sku"].astype(str).str.strip()
    df["custo"] = pd.to_numeric(df["custo"], errors="coerce")
    df = df.dropna(subset=["sku", "custo"])
    df = df[df["sku"] != ""]

    if df.empty:
        raise ValueError("O arquivo não tem nenhuma linha válida de SKU + Custo.")

    ERP_FILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    df.to_excel(ERP_FILE_PATH, index=False)
    return len(df)


def load_product_costs() -> dict:
    """Retorna {sku: custo}. Prioridade: arquivo local configurado em
    ERP_SOURCE_PATH (sempre lido fresco, reflete edicoes na hora) e, se
    nao existir/der erro, cai pro ultimo arquivo enviado manualmente."""
    source = _resolve_source_path()
    if source:
        try:
            return _read_costs_from_local_path(source)
        except Exception:
            pass  # cai pro arquivo enviado manualmente, se tiver

    if not ERP_FILE_PATH.exists():
        return {}
    df = pd.read_excel(ERP_FILE_PATH)
    return {str(row["sku"]).strip(): float(row["custo"]) for _, row in df.iterrows()}


def erp_file_info() -> dict:
    source = _resolve_source_path()
    if source:
        try:
            costs = _read_costs_from_local_path(source)
            stat = source.stat()
            return {
                "exists": True,
                "origem": "arquivo local",
                "caminho": str(source),
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                "sku_count": len(costs),
            }
        except Exception as exc:
            return {
                "exists": False,
                "origem": "arquivo local",
                "caminho": str(source),
                "erro": str(exc),
            }

    raw_configurado = (settings.ERP_SOURCE_PATH or "").strip()
    if raw_configurado:
        return {
            "exists": False,
            "origem": "arquivo local",
            "caminho": raw_configurado,
            "erro": "Arquivo não encontrado nesse caminho.",
        }

    if not ERP_FILE_PATH.exists():
        return {"exists": False, "origem": None}

    stat = ERP_FILE_PATH.stat()
    costs = load_product_costs()
    return {
        "exists": True,
        "origem": "upload manual",
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
        "sku_count": len(costs),
    }
