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
        # Migracao defensiva: se uma categoria nova for adicionada em
        # CATEGORIAS_IDS depois que a tabela ja existia (ex.: "custo de
        # reenvio Flex quando o ML reembolsa", pedido do usuario em
        # 21/07/2026), o CREATE TABLE IF NOT EXISTS acima nao cria a
        # coluna sozinho - precisa de ALTER TABLE.
        cols_custo_fixo = {row["name"] for row in conn.execute("PRAGMA table_info(custos_fixos)").fetchall()}
        for cid in CATEGORIAS_IDS:
            if cid not in cols_custo_fixo:
                conn.execute(f"ALTER TABLE custos_fixos ADD COLUMN {cid} REAL DEFAULT 0")

        # Aliquota efetiva de imposto, editavel por mes de competencia
        # (item 6 do modulo financeiro, 21/07/2026 - ver CONTEXT.md):
        # decisao do usuario apos migrar de MEI pra Simples Nacional em
        # abril/2026 - a aliquota fixa de 4% no .env (TAX_RATE) nao reflete
        # mais a aliquota efetiva real (que no Simples Nacional depende da
        # receita acumulada dos ultimos 12 meses, ver
        # storage.resolver_aliquota_imposto). Guardada junto de
        # 'custos_fixos' (mesmo padrao de 1 registro por mes), mas NAO
        # soma no total_contabil/total_financeiro - e uma % aplicada sobre
        # a receita de cada pedido, nao um valor fixo em R$.
        if "aliquota_imposto_pct" not in cols_custo_fixo:
            conn.execute("ALTER TABLE custos_fixos ADD COLUMN aliquota_imposto_pct REAL")

        # Metas mensais (item 3 do modulo financeiro, 21/07/2026): meta de
        # Receita Bruta (R$) e de Margem Liquida Final (%) por mes de
        # competencia, editavel - mesmo padrao de 'custos_fixos' (1
        # registro por mes, nao apaga historico).
        # CORRIGIDO em 21/07/2026 (mesmo dia, feedback do usuario rodando
        # local): a meta de lucro e mais util como % de margem (quanto o
        # negocio quer manter de margem liquida) do que como R$ absoluto
        # (que fica sem sentido comparar entre meses de faturamento bem
        # diferente). Coluna renomeada de 'meta_lucro_liquido_final' pra
        # 'meta_margem_liquida_pct' - como a tabela e nova (criada nesta
        # mesma sessao, sem dado real do usuario ainda), a coluna antiga
        # nem chegou a ser usada de verdade; ainda assim a migracao abaixo
        # e defensiva (ADD COLUMN se por acaso o banco local do usuario ja
        # tiver a tabela no formato antigo).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS metas_mensais (
                mes_referencia TEXT PRIMARY KEY,
                meta_receita_bruta REAL,
                meta_margem_liquida_pct REAL,
                updated_at INTEGER
            )
            """
        )
        cols_metas = {row["name"] for row in conn.execute("PRAGMA table_info(metas_mensais)").fetchall()}
        if "meta_margem_liquida_pct" not in cols_metas:
            conn.execute("ALTER TABLE metas_mensais ADD COLUMN meta_margem_liquida_pct REAL")

        # Sincronizacao em background (separar leitura da API): guarda
        # metadados simples da ultima sincronizacao com a API do ML, pra
        # mostrar "atualizado ha X min" na tela sem depender de estado em
        # memoria (que se perderia a cada restart do processo, inclusive
        # com --reload). Uma unica linha (id=1), sobrescrita a cada sync.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sync_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                last_sync_at INTEGER,
                last_sync_ok INTEGER,
                last_error TEXT,
                last_count INTEGER,
                last_duration_ms INTEGER
            )
            """
        )

        # Calculadora de Precificacao (22/07/2026 - ver CONTEXT.md): guarda
        # cada simulacao calculada na tela /precificacao - inputs completos
        # + os 2 resultados (Classico e Premium), pra listar o historico
        # abaixo do formulario. Diferente de 'custos_fixos'/'metas_mensais'
        # (1 registro editavel por mes), aqui cada calculo vira uma linha
        # NOVA - e uma simulacao pontual, nao um cadastro que se atualiza.
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS precificacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at INTEGER,
                nome_produto TEXT,
                modo_usado TEXT,
                inputs_json TEXT,
                resultado_classico_json TEXT,
                resultado_premium_json TEXT
            )
            """
        )

        # Alerta diario de margem critica (item 5, 21/07/2026): guarda so a
        # data (YYYY-MM-DD, horario local) do ultimo resumo enviado, pra
        # nunca mandar 2 e-mails no mesmo dia mesmo se o processo reiniciar
        # varias vezes (--reload) - mesmo padrao de 'sync_state' (1 linha,
        # id=1, sobrescrita).
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alertas_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                ultimo_resumo_enviado_em TEXT,
                ultimo_resumo_ok INTEGER,
                ultimo_resumo_erro TEXT,
                ultimo_resumo_qtd_criticos INTEGER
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


def save_custo_fixo(
    mes_referencia: str, categorias: dict, extras: list, totais: dict, aliquota_imposto_pct=None
):
    """Salva (ou atualiza) os custos fixos de um mes de competencia.
    'aliquota_imposto_pct' (item 6, 21/07/2026): aliquota efetiva de
    imposto desse mes, em % (ex.: 4.92 = 4,92%) - opcional, None mantem
    o comportamento antigo (usa TAX_RATE fixo do .env, ver
    resolver_aliquota_imposto)."""
    cols = CATEGORIAS_IDS
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols)
    valores = [float(categorias.get(c) or 0) for c in cols]
    aliquota = float(aliquota_imposto_pct) if aliquota_imposto_pct not in (None, "") else None
    with get_conn() as conn:
        conn.execute(
            f"""
            INSERT INTO custos_fixos (
                mes_referencia, {", ".join(cols)}, extras_json,
                total_contabil, total_financeiro, aliquota_imposto_pct, updated_at
            ) VALUES (?, {placeholders}, ?, ?, ?, ?, ?)
            ON CONFLICT(mes_referencia) DO UPDATE SET
                {updates},
                extras_json=excluded.extras_json,
                total_contabil=excluded.total_contabil,
                total_financeiro=excluded.total_financeiro,
                aliquota_imposto_pct=excluded.aliquota_imposto_pct,
                updated_at=excluded.updated_at
            """,
            [
                mes_referencia,
                *valores,
                json.dumps(extras or [], ensure_ascii=False),
                totais.get("total_contabil"),
                totais.get("total_financeiro"),
                aliquota,
                int(time.time()),
            ],
        )


def resolver_aliquota_imposto_detalhado(mes_referencia: str) -> dict:
    """Mesma resolucao de `resolver_aliquota_imposto`, mas devolvendo
    tambem a ORIGEM do valor (pra exibir na tela sem duplicar a logica de
    resolucao nem comparar numeros de ponto flutuante pra adivinhar de
    onde veio)."""
    registro = get_custo_fixo(mes_referencia)
    if registro and registro.get("aliquota_imposto_pct") is not None:
        return {
            "aliquota_pct": float(registro["aliquota_imposto_pct"]),
            "origem": "salvo",
            "mes_fallback_usado": None,
        }

    with get_conn() as conn:
        row = conn.execute(
            "SELECT mes_referencia, aliquota_imposto_pct FROM custos_fixos "
            "WHERE aliquota_imposto_pct IS NOT NULL "
            "ORDER BY mes_referencia DESC LIMIT 1"
        ).fetchone()
    if row and row["aliquota_imposto_pct"] is not None:
        return {
            "aliquota_pct": float(row["aliquota_imposto_pct"]),
            "origem": "fallback",
            "mes_fallback_usado": row["mes_referencia"],
        }

    return {
        "aliquota_pct": round(settings.TAX_RATE * 100, 4),
        "origem": "padrao_env",
        "mes_fallback_usado": None,
    }


def resolver_aliquota_imposto(mes_referencia: str) -> float:
    """Aliquota efetiva de imposto (fracao decimal, ex.: 0.0492 = 4,92%)
    a usar no calculo do DRE de um pedido daquele mes de competencia
    (item 6 do modulo financeiro, 21/07/2026 - ver CONTEXT.md). Ordem de
    resolucao (mesmo espirito do fallback ja usado em custos_fixos):
    1. Aliquota cadastrada pro mes exato, se houver.
    2. Aliquota do ultimo mes cadastrado que tenha uma aliquota
       preenchida (nao necessariamente o mesmo mes usado como fallback
       de custo fixo - podem ter sido cadastrados em momentos diferentes).
    3. TAX_RATE fixo do .env (comportamento anterior a 21/07/2026,
       preservado como ultimo fallback pra nao quebrar quem nunca
       cadastrar nada)."""
    return resolver_aliquota_imposto_detalhado(mes_referencia)["aliquota_pct"] / 100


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


def save_meta_mensal(mes_referencia: str, meta_receita_bruta, meta_margem_liquida_pct):
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO metas_mensais (mes_referencia, meta_receita_bruta, meta_margem_liquida_pct, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(mes_referencia) DO UPDATE SET
                meta_receita_bruta=excluded.meta_receita_bruta,
                meta_margem_liquida_pct=excluded.meta_margem_liquida_pct,
                updated_at=excluded.updated_at
            """,
            (
                mes_referencia,
                float(meta_receita_bruta) if meta_receita_bruta not in (None, "") else None,
                float(meta_margem_liquida_pct) if meta_margem_liquida_pct not in (None, "") else None,
                int(time.time()),
            ),
        )


def get_meta_mensal(mes_referencia: str) -> dict:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM metas_mensais WHERE mes_referencia = ?", (mes_referencia,)
        ).fetchone()
        return dict(row) if row else None


def get_meta_mensal_mais_recente() -> dict:
    """Fallback pra pre-preencher o formulario de metas com o ultimo mes
    cadastrado, mesmo padrao ja usado em custos_fixos."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM metas_mensais ORDER BY mes_referencia DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None


def save_sync_state(ok: bool, error: str = None, count: int = 0, duration_ms: int = 0):
    """Registra o resultado da ultima sincronizacao em background (rotina
    periodica ou botao 'Atualizar agora') - usado so pra exibir 'atualizado
    ha X min' e um eventual aviso de erro na tela. Nao afeta nenhum calculo
    de DRE."""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO sync_state (id, last_sync_at, last_sync_ok, last_error, last_count, last_duration_ms)
            VALUES (1, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                last_sync_at=excluded.last_sync_at,
                last_sync_ok=excluded.last_sync_ok,
                last_error=excluded.last_error,
                last_count=excluded.last_count,
                last_duration_ms=excluded.last_duration_ms
            """,
            (int(time.time()), int(bool(ok)), error, count, duration_ms),
        )


def get_sync_state():
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM sync_state WHERE id = 1").fetchone()
        return dict(row) if row else None


def save_alerta_state(ok: bool, error: str = None, qtd_criticos: int = 0, data_local: str = None):
    """Registra o resultado do ultimo resumo diario de margem critica
    (item 5, 21/07/2026) - 'data_local' e a data (YYYY-MM-DD, horario
    local) do dia em que o resumo foi tentado, usada pra nunca mandar 2
    e-mails no mesmo dia."""
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO alertas_state (id, ultimo_resumo_enviado_em, ultimo_resumo_ok, ultimo_resumo_erro, ultimo_resumo_qtd_criticos)
            VALUES (1, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                ultimo_resumo_enviado_em=excluded.ultimo_resumo_enviado_em,
                ultimo_resumo_ok=excluded.ultimo_resumo_ok,
                ultimo_resumo_erro=excluded.ultimo_resumo_erro,
                ultimo_resumo_qtd_criticos=excluded.ultimo_resumo_qtd_criticos
            """,
            (data_local, int(bool(ok)), error, qtd_criticos),
        )


def get_alerta_state():
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM alertas_state WHERE id = 1").fetchone()
        return dict(row) if row else None


def list_orders_criticos_desde(timestamp_iso: str):
    """Pedidos pagos e validos, com margem_status = 'critica' e
    date_created a partir de 'timestamp_iso' (string ISO 8601, mesmo
    formato salvo pela API do ML) - base do resumo diario de alerta."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM orders_dre WHERE status = 'paid' AND venda_nula = 0 "
            "AND margem_status = 'critica' AND date_created >= ? "
            "ORDER BY date_created DESC",
            (timestamp_iso,),
        ).fetchall()
        return [dict(r) for r in rows]


def save_precificacao(inputs: dict, resultado: dict) -> int:
    """Salva uma simulacao calculada na Calculadora de Precificacao (22/07/2026)
    - guarda os inputs completos do formulario + os 2 resultados (Classico
    e Premium) como JSON, pra listar o historico sem precisar recalcular
    nada. Devolve o id da linha criada."""
    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT INTO precificacoes (
                created_at, nome_produto, modo_usado, inputs_json,
                resultado_classico_json, resultado_premium_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                int(time.time()),
                inputs.get("nome_produto") or "",
                resultado.get("modo_usado"),
                json.dumps(inputs, ensure_ascii=False),
                json.dumps(resultado.get("classico"), ensure_ascii=False),
                json.dumps(resultado.get("premium"), ensure_ascii=False),
            ),
        )
        return cursor.lastrowid


def list_precificacoes(limit: int = 50) -> list:
    """Historico de simulacoes ja calculadas, mais recente primeiro -
    usado na tela /precificacao abaixo do formulario."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM precificacoes ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["classico"] = json.loads(d.pop("resultado_classico_json") or "null")
            d["premium"] = json.loads(d.pop("resultado_premium_json") or "null")
            d["inputs"] = json.loads(d.pop("inputs_json") or "{}")
            out.append(d)
        return out


def delete_precificacao(precificacao_id: int) -> bool:
    """Apaga 1 simulacao do historico (botao de lixeira na tela
    /precificacao, 22/07/2026). Devolve True se algo foi apagado."""
    with get_conn() as conn:
        cursor = conn.execute("DELETE FROM precificacoes WHERE id = ?", (precificacao_id,))
        return cursor.rowcount > 0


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
