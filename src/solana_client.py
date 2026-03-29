from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Optional

from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solana.rpc.api import Client

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


class SolanaClientError(Exception):
    """Error genérico del cliente Solana."""
    pass


# ---------------------------------------------------------------------------
# DRY-RUN client  –  no toca la red, devuelve valores simulados
# ---------------------------------------------------------------------------
class SolanaClientDryRun:
    """Cliente mock para dry-run. Misma interfaz que SolanaClientReal."""

    def __init__(self, rpc_url: str = "", keypair_path: str = ""):
        self.rpc_url = rpc_url
        self.keypair_path = keypair_path
        self.dry_run = True
        self.rpc_client: Optional[Client] = None
        self.keypair: Optional[Keypair] = None
        self.fee_payer = Pubkey.from_string("11111111111111111111111111111111")
        logger.info("SolanaClientDryRun inicializado.")

    # -- helpers de cuenta --------------------------------------------------
    def get_associated_token_account(self, owner: Pubkey, mint: Pubkey) -> Pubkey:
        return Pubkey.from_string("11111111111111111111111111111111")

    def get_token_balance(self, token_account: Pubkey) -> str:
        return "1000000"  # balance simulado

    def get_account(self, address: str) -> Dict[str, Any]:
        return {}

    # -- builders de instrucciones (stubs) ----------------------------------
    def build_swap_instruction(self, pair: str, amount_in: int,
                               min_out: int, direction: str = "in") -> Dict[str, Any]:
        logger.info("[DRY-RUN] build_swap_instruction pair=%s in=%s", pair, amount_in)
        return {"instruction_type": "swap", "pair": pair,
                "amount_in": amount_in, "min_out": min_out,
                "direction": direction, "_stub": True}

    def build_deposit_liquidity_instruction(
        self, pool_lp: str, token_a_account: str,
        token_b_account: str, amount_a: int, amount_b: int,
    ) -> Dict[str, Any]:
        logger.info("[DRY-RUN] build_deposit_liquidity_instruction")
        return {"instruction_type": "deposit_liquidity", "pool_lp": pool_lp,
                "token_a_account": token_a_account,
                "token_b_account": token_b_account,
                "amount_a": amount_a, "amount_b": amount_b, "_stub": True}

    def estimate_compute_units(self, *_a, **_kw) -> int:
        return 20_000

    def send_transaction(self, instruction: Any) -> str:
        logger.info("[DRY-RUN] send_transaction (no-op)")
        return "DRY-RUN-TX"


# ---------------------------------------------------------------------------
# REAL client  –  conecta a un RPC, carga keypair
# ---------------------------------------------------------------------------
class SolanaClientReal:
    """Cliente Solana real usando solana-py / solders."""

    def __init__(self, rpc_url: str, keypair_path: str, dry_run: bool = False):
        self.rpc_url = rpc_url
        self.keypair_path = keypair_path
        self.dry_run = dry_run
        self.client = Client(rpc_url)
        self.rpc_client = self.client          # alias usado por RaydiumClient
        self.keypair = self._load_keypair(keypair_path)
        self.fee_payer: Pubkey = self.keypair.pubkey()

    # -- carga de keypair ---------------------------------------------------
    def _load_keypair(self, path: str) -> Keypair:
        if path and os.path.exists(path):
            try:
                with open(path, "r") as f:
                    secret = json.load(f)        # formato CLI: lista de 64 ints
                return Keypair.from_bytes(bytes(secret))
            except Exception as exc:
                logger.error("Error cargando keypair de %s: %s", path, exc)
        logger.warning("Keypair no encontrado en %s – generando uno efímero.", path)
        return Keypair()

    # -- helpers de cuenta --------------------------------------------------
    def get_associated_token_account(self, owner: Pubkey, mint: Pubkey) -> Pubkey:
        # STUB – reemplazar con spl.token.get_associated_token_address
        logger.debug("get_associated_token_account (stub) owner=%s mint=%s", owner, mint)
        return Pubkey.from_string("11111111111111111111111111111111")

    def get_token_balance(self, token_account: Pubkey) -> str:
        # STUB – reemplazar con self.client.get_token_account_balance()
        logger.debug("get_token_balance (stub) account=%s", token_account)
        return "0"

    def get_account(self, address: str) -> Dict[str, Any]:
        resp = self.client.get_account_info(Pubkey.from_string(address))
        return resp.value or {}

    # -- builders de instrucciones (stubs) ----------------------------------
    def build_swap_instruction(self, pair: str, amount_in: int,
                               min_out: int, direction: str = "in") -> Dict[str, Any]:
        # STUB – reemplazar con instrucción real de Raydium AMM v4
        logger.info("[REAL-STUB] build_swap_instruction pair=%s in=%s", pair, amount_in)
        return {"instruction_type": "swap", "pair": pair,
                "amount_in": amount_in, "min_out": min_out,
                "direction": direction, "_stub": True}

    def build_deposit_liquidity_instruction(
        self, pool_lp: str, token_a_account: str,
        token_b_account: str, amount_a: int, amount_b: int,
    ) -> Dict[str, Any]:
        # STUB – reemplazar con instrucción real de Raydium
        logger.info("[REAL-STUB] build_deposit_liquidity_instruction")
        return {"instruction_type": "deposit_liquidity", "pool_lp": pool_lp,
                "token_a_account": token_a_account,
                "token_b_account": token_b_account,
                "amount_a": amount_a, "amount_b": amount_b, "_stub": True}

    def estimate_compute_units(self, *_a, **_kw) -> int:
        return 20_000

    def send_transaction(self, instruction: Any) -> str:
        if self.dry_run:
            logger.info("[DRY-RUN] Would send transaction: %s", instruction)
            return "DRY-RUN-TX"
        # STUB – en producción: construir Transaction, añadir instruction, firmar, enviar
        logger.warning("[REAL-STUB] send_transaction no implementado aún.")
        return "REAL-STUB-TX"


__all__ = ["SolanaClientReal", "SolanaClientDryRun", "SolanaClientError"]
