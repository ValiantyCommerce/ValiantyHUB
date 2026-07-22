"""
Persistencia simples em SQLite: tokens OAuth, estados temporarios do fluxo
e o historico de DRE calculado por pedido.
"""
import json
import os
import sqlite3
import time
from contextlib import contextmanager

from .config import settings
from .custo_fixo import CATEGORIAS_IDS


def _ensure_dir():
    d = os.path.dirname(settings.DATABASE_PATH)
    if d and not os.path.exists(d):
        os.makedirs(d, exist_ok=True)


@contextmanager
def get_conn():
    _ensure_dir()
    conn = sqlite3.connect(settings.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tokens (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                access_token TEXT NOT NULL,
                refresh_token TEXT NOT NULL,
                user_id TEXT,
                expires_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS oauth_state (
                state TEXT PRIMARY KEY,
                code_verifier TEXT NOT NULL,
                created_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS orders_dre (
                order_id INTEGER PRIMARY KEY,
                date_created TEXT,
                status TEXT,
                venda_nula INTEGER,
                receita_bruta REAL,
                comissao_ml REAL,
                frete REAL,
                is_flex INTEGER,
                logistic_type TEXT,
                compensacao_flex REAL,
                custo_produto REAL,
                skus_sem_custo TEXT,
                imposto REAL,
                lucro_liquido REAL,
                margem_liquida_pct REAL,
                margem_status TEXT,
                items_json TEXT,
                updated_at INTEGER
            )
            """
        )
        # Migracao: bancos criados antes do campo 'logistic_type' existir
        # nao ganham a coluna so com CREATE TABLE IF NOT EXISTS.
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(orders_dre)").fetchall()}
        if "logistic_type" not in cols:
            conn.execute("ALTER TABLE orders_dre ADD COLUMN logistic_type TEXT")

        # Migracao: colunas da conciliacao de repasses (Etapa 7). Guardam o
        # que a API do Mercado Pago (api.mercadopago.com/v1/payments/{id})
        # informou sobre esse pedido: taxas que nao aparecem em lugar
        # nenhum do calculo antigo (mp_processing_fee, mp_financing_fee
        # etc.), status/data de liberacao do dinheiro e valor liquido.
        colunas_conciliacao = {
            "payment_id": "TEXT",
            "taxas_mp_extra": "REAL",
            "money_release_status": "TEXT",
            "money_release_date": "TEXT",
            "net_received_amount": "REAL",
            "valor_reembolsado": "REAL",
            "conciliacao_erro": "TEXT",
            "outros_charges_json": "TEXT",
            "shipment_status": "TEXT",
            "shipment_substatus": "TEXT",
            "estimated_delivery_date": "TEXT",
            "prazo_entrega_estourado": "INTEGER",
            "lead_time_erro": "TEXT",
        }
        for nome, tipo in colunas_conciliacao.items():
            if nome not in cols:
                conn.execute(f"ALTER TABLE orders_dre ADD COLUMN {nome} {tipo}")

        # Etapa 8: calculadora de custo fixo. Um registro por mes de
        # competencia (formato 'YYYY-MM'), editavel - a pessoa entra,
        # ajusta os valores e clica calcular de novo quando algo mudar
        # (aluguel reajustou, contratou alguem, etc.). Nao apaga meses
        # anteriores, entao da pra comparar historico depois.
        colunas_categorias = ", ".join(f"{cid} REAL DEFAULT 0" for cid in CATEGORIAS_IDS)
        conn.execute(
            f"""
            CREATE TABLE IF NOT EXISTS custos_fixos (
                mes_referencia TEXT PRIMARY KEY,
                {colunas_categorias},
                extras_json TEXT,
                total_contabil REAL,
                total_financeiro REAL,
                updated_at INTEGER
            )
            """
        )


def save_oauth_state(state: str, code_verifier: str):
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO oauth_state (state, code_verifier, created_at) VALUES (?, ?, ?)",
            (state, code_verifier, int(time.time())),
        )


def pop_oauth_state(state: str):
    with get_conn() as conn:
        row = conn.execute(
            "SELECT code_verifier FROM oauth_state WHERE state = ?", (state,)
        ).fetchone()
        if row:
            conn.execute("DELETE FROM oauth_state WHERE state = ?", (state,))
        return row["code_verifier"] if row else None


def save_tokens(access_token: str, refresh_token: str, user_id, expires_in):
    expires_at = int(time.time()) + int(expires_in)
    with get_conn() as conn:
        conn.execute("DELETE FROM tokens")
        conn.execute(
            "INSERT INTO tokens (id, access_token, refresh_token, user_id, expires_at) "
            "VALUES (1, ?, ?, ?, ?)",
            (access_token, refresh_token, str(user_id) if user_id else None, expires_at),
        )


def get_tokens():
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM tokens WHERE id = 1").fetchone()
        return dict(row) if row else None


def save_order_dre(d: dict):
    """Salva (ou atualiza, se ja existir) o DRE calculado de um pedido."""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO orders_dre (
                order_id, date_created, status, venda_nula, receita_bruta,
                comissao_ml, frete, is_flex, logistic_type, compensacao_flex, custo_produto,
                skus_sem_custo, imposto, lucro_liquido, margem_liquida_pct,
                margem_status, items_json, updated_at,
                payment_id, taxas_mp_extra, money_release_status, money_release_date,
                net_received_amount, valor_reembolsado, conciliacao_erro, outros_charges_json,
                shipment_status, shipment_substatus, estimated_delivery_date,
                prazo_entrega_estourado, lead_time_erro
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(order_id) DO UPDATE SET
                date_created=excluded.date_created,
                status=excluded.status,
                venda_nula=excluded.venda_nula,
                receita_bruta=excluded.receita_bruta,
                comissao_ml=excluded.comissao_ml,
                frete=excluded.frete,
                is_flex=excluded.is_flex,
                logistic_type=excluded.logistic_type,
                compensacao_flex=excluded.compensacao_flex,
                custo_produto=excluded.custo_produto,
                skus_sem_custo=excluded.skus_sem_custo,
                imposto=excluded.imposto,
                lucro_liquido=excluded.lucro_liquido,
                margem_liquida_pct=excluded.margem_liquida_pct,
                margem_status=excluded.margem_status,
                items_json=excluded.items_json,
                updated_at=excluded.updated_at,
                payment_id=excluded.payment_id,
                taxas_mp_extra=excluded.taxas_mp_extra,
                money_release_status=excluded.money_release_status,
                money_release_date=excluded.money_release_date,
                net_received_amount=excluded.net_received_amount,
                valor_reembolsado=excluded.valor_reembolsado,
                conciliacao_erro=excluded.conciliacao_erro,
                outros_charges_json=excluded.outros_charges_json,
                shipment_status=excluded.shipment_status,
                shipment_substatus=excluded.shipment_substatus,
                estimated_delivery_date=excluded.estimated_delivery_date,
                prazo_entrega_estourado=excluded.prazo_entrega_estourado,
                lead_time_erro=excluded.lead_time_erro
            """,
            (
                d["order_id"],
                d.get("date_created"),
                d.get("status"),
                int(bool(d.get("venda_nula"))),
                d.get("receita_bruta"),
                d.get("comissao_ml"),
                d.get("frete"),
                int(bool(d.get("is_flex"))),
                d.get("logistic_type"),
                d.get("compensacao_flex"),
                d.get("custo_produto"),
                json.dumps(d.get("skus_sem_custo") or [], ensure_ascii=False),
                d.get("imposto"),
                d.get("lucro_liquido"),
                d.get("margem_liquida_pct"),
                d.get("margem_status"),
                json.dumps(d.get("items") or [], ensure_ascii=False),
                int(time.time()),
                str(d.get("payment_id")) if d.get("payment_id") else None,
                d.get("taxas_mp_extra"),
                d.get("money_release_status"),
                d.get("money_release_date"),
                d.get("net_received_amount"),
                d.get("valor_reembolsado"),
                d.get("conciliacao_erro"),
                json.dumps(d.get("outros_charges_nao_classificados") or [], ensure_ascii=False),
                d.get("shipment_status"),
                d.get("shipment_substatus"),
                d.get("estimated_delivery_date"),
                int(bool(d.get("prazo_entrega_estourado"))) if d.get("prazo_entrega_estourado") is not None else None,
                d.get("lead_time_erro"),
            ),
        )


def get_order_dre(order_id) -> dict:
    """Busca o registro ja salvo de um pedido (usado pra reaproveitar dados
    de conciliacao ja confirmados como 'released', sem gastar uma chamada
    de API de novo a cada refresh de pagina)."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM orders_dre WHERE order_id = ?", (order_id,)
        ).fetchone()
        return dict(row) if row else None


def list_repasses(status_filtro: str = None, limit: int = 200):
    """Lista pedidos pagos e validos com dados de conciliacao, pra tela de
    repasses. status_filtro: 'pending', 'released' ou None (todos)."""
    with get_conn() as conn:
        query = (
            "SELECT * FROM orders_dre "
            "WHERE status = 'paid' AND venda_nula = 0"
        )
        params = []
        if status_filtro:
            query += " AND money_release_status = ?"
            params.append(status_filtro)
        query += " ORDER BY date_created DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def list_repasses_erro(limit: int = 100):
    """Pedidos pagos e validos onde a conciliacao falhou (sem payment_id,
    erro de rede, permissao, etc.) - precisam de atencao manual."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders_dre "
            "WHERE status = 'paid' AND venda_nula = 0 "
            "AND conciliacao_erro IS NOT NULL AND conciliacao_erro != '' "
            "ORDER BY date_created DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def list_repasses_atrasados(limit: int = 100):
    """Pedidos pagos e validos onde o prazo de entrega prometido ao
    comprador ja passou E o dinheiro ainda esta retido - o alerta principal
    que o usuario pediu: 'dinheiro deixado na mesa'."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders_dre "
            "WHERE status = 'paid' AND venda_nula = 0 "
            "AND money_release_status = 'pending' AND prazo_entrega_estourado = 1 "
            "ORDER BY date_created ASC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_repasses_totais():
    """Totais de conciliacao: quanto ja foi liberado e quanto ainda esta
    pendente de liberacao, sobre o que ja foi salvo no banco."""
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN money_release_status = 'released' THEN net_received_amount ELSE 0 END), 0) AS total_recebido,
                COALESCE(SUM(CASE WHEN money_release_status = 'pending' THEN net_received_amount ELSE 0 END), 0) AS total_a_receber,
                SUM(CASE WHEN money_release_status = 'released' THEN 1 ELSE 0 END) AS qtd_recebidos,
                SUM(CASE WHEN money_release_status = 'pending' THEN 1 ELSE 0 END) AS qtd_a_receber,
                SUM(CASE WHEN conciliacao_erro IS NOT NULL AND conciliacao_erro != '' THEN 1 ELSE 0 END) AS qtd_erro,
                SUM(CASE WHEN prazo_entrega_estourado = 1 AND money_release_status = 'pending' THEN 1 ELSE 0 END) AS qtd_atrasados
            FROM orders_dre
            WHERE status = 'paid' AND venda_nula = 0
            """
        ).fetchone()
        return dict(row) if row else {
            "total_recebido": 0, "total_a_receber": 0,
            "qtd_recebidos": 0, "qtd_a_receber": 0, "qtd_erro": 0, "qtd_atrasados": 0,
        }


def list_orders_dre(limit: int = 100, offset: int = 0):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders_dre ORDER BY date_created DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]


def get_paid_orders_dre():
    """Todo o historico de pedidos pagos e validos (com DRE completo),
    usado pelas agregacoes do dashboard."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders_dre "
            "WHERE status = 'paid' AND venda_nula = 0 AND lucro_liquido IS NOT NULL "
            "ORDER BY date_created"
        ).fetchall()
        return [dict(r) for r in rows]


def save_custo_fixo(mes_referencia: str, categorias: dict, extras: list, totais: dict):
    """Salva (ou atualiza) os custos fixos de um mes de competencia."""
    cols = CATEGORIAS_IDS
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols)
    valores = [float(categorias.get(c) or 0) for c in cols]
    with get_conn() as conn:
        conn.execute(
            f"""
            INSERT INTO custos_fixos (
                mes_referencia, {", ".join(cols)}, extras_json,
                total_contabil, total_financeiro, updated_at
            ) VALUES (?, {placeholders}, ?, ?, ?, ?)
            ON CONFLICT(mes_referencia) DO UPDATE SET
                {updates},
                extras_json=excluded.extras_json,
                total_contabil=excluded.total_contabil,
                total_financeiro=excluded.total_financeiro,
                updated_at=excluded.updated_at
            """,
            [
                mes_referencia,
                *valores,
                json.dumps(extras or [], ensure_ascii=False),
                totais.get("total_contabil"),
                totais.get("total_financeiro"),
                int(time.time()),
            ],
        )


def get_custo_fixo(mes_referencia: str) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM custos_fixos WHERE mes_referencia = ?", (mes_referencia,)
        ).fetchone()
        return dict(row) if row else None


def get_custo_fixo_mais_recente() -> dict:
    """Usado como fallback quando o mes atual ainda nao foi preenchido -
    reaproveita o ultimo mes salvo como ponto de partida (na maioria dos
    negocios o custo fixo muda pouco de um mes pro outro)."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM custos_fixos ORDER BY mes_referencia DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def list_meses_custo_fixo() -> list:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT mes_referencia FROM custos_fixos ORDER BY mes_referencia DESC"
        ).fetchall()
        return [r["mes_referencia"] for r in rows]


def get_dre_totals():
    """Totais acumulados de tudo que ja foi salvo (pedidos pagos, nao nulos)."""
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                COUNT(*) AS qtd_pedidos,
                COALESCE(SUM(receita_bruta), 0) AS receita_total,
                COALESCE(SUM(lucro_liquido), 0) AS lucro_total
            FROM orders_dre
            WHERE status = 'paid' AND venda_nula = 0 AND lucro_liquido IS NOT NULL
            """
        ).fetchone()
        return dict(row) if row else {"qtd_pedidos": 0, "receita_total": 0, "lucro_total": 0}
