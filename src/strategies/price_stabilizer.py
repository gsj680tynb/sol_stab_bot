# New strategy module: Price Stabilizer
from __future__ import annotations
from typing import Optional, Dict, Any
from decimal import Decimal
from pathlib import Path
import json
import logging

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

try:
    from solana_client import SolanaClientReal, SolanaClientDryRun
    from dex.raydium import RaydiumClientReal
    from solana.publickey import PublicKey
except Exception:
    class MockSolanaClient:
        def __init__(self, *a, **k):
            self.dry_run = True
            self.fee_payer = None
            self.rpc_client = None
    SolanaClientReal = MockSolanaClient
    SolanaClientDryRun = MockSolanaClient
    class MockRaydiumClient:
        pass
    RaydiumClientReal = MockRaydiumClient
    PublicKey = lambda x: x

class PriceStabilizer:
    def __init__(self, client: SolanaClientReal | SolanaClientDryRun, config_path: str = "config.json"):
        self.client = client
        self.config_path = Path(config_path)
        self.config: Dict[str, Any] = {}
        self.raydium_client: Optional[RaydiumClientReal] = None
        self.amount_to_trade: Decimal = Decimal("0.001")
        self.target_price: Decimal = Decimal("1.0")
        self.price_tolerance_bps: int = 100
        self.trading_enabled: bool = True
        self.pool_info: Dict[str, Any] = {}
        self.token_coin_info: Dict[str, Any] = {}
        self.token_pc_info: Dict[str, Any] = {}
        self.user_owner = None
        self.user_token_coin_ata = None
        self.user_token_pc_ata = None

    def load_config(self) -> None:
        try:
            with open(self.config_path, "r") as f:
                self.config = json.load(f)
        except FileNotFoundError:
            raise FileNotFoundError(f"Config file not found at {self.config_path}")
        except json.JSONDecodeError:
            raise ValueError(f"Could not decode JSON from {self.config_path}")

        strategy_config = self.config.get("price_stabilizer", {})
        self.amount_to_trade = Decimal(strategy_config.get("amount_to_trade_units", "0.001"))
        self.target_price = Decimal(strategy_config.get("target_price", "1.0"))
        self.price_tolerance_bps = int(strategy_config.get("price_tolerance_bps", 100))
        self.trading_enabled = bool(strategy_config.get("trading_enabled", True))

        self.pool_info = self.config.get("pool", {})
        self.token_coin_info = self.config.get("tokens", {}).get("coin", {})
        self.token_pc_info = self.config.get("tokens", {}).get("pc", {})

        if not self.pool_info or not self.token_coin_info or not self.token_pc_info:
            raise ValueError("Configuración de pool o tokens incompleta para la estrategia.")

    def initialize(self, client: SolanaClientReal | SolanaClientDryRun) -> None:
        self.client = client
        self.load_config()
        if hasattr(self.client, 'rpc_client') and self.client.rpc_client:
            try:
                self.raydium_client = RaydiumClientReal(rpc_client=self.client.rpc_client)
                logger.info("RaydiumClientReal initialized.")
            except Exception:
                self.raydium_client = None
                logger.warning("RaydiumClientReal not available; using dry-run path.")
        else:
            self.raydium_client = None

        self.user_owner = getattr(self.client, 'fee_payer', None)
        if not self.user_owner:
            raise Exception("Fee payer no está configurado.")
        self.user_token_coin_ata = None
        self.user_token_pc_ata = None
        logger.info("PriceStabilizer initialized with pool %s coins %s pc %s", self.pool_info, self.token_coin_info, self.token_pc_info)

    async def get_current_price(self) -> Optional[Decimal]:
        if self.raydium_client:
            reserves = self.raydium_client.get_pool_reserves(self.pool_info.get("amm_id"))
            reserve_coin = Decimal(reserves.get("token_coin", {}).get("amount", "0"))
            reserve_pc = Decimal(reserves.get("token_pc", {}).get("amount", "0"))
        else:
            reserve_coin = Decimal("1000000")
            reserve_pc = Decimal("1000000")
        decimals_coin = self.token_coin_info.get("decimals", 9)
        decimals_pc = self.token_pc_info.get("decimals", 6)
        price = (reserve_coin / Decimal(10) ** decimals_coin) / (reserve_pc / Decimal(10) ** decimals_pc)
        return price

    def calculate_trade_amount(self, is_buy: bool) -> Decimal:
        return self.amount_to_trade

    def determine_trade_action(self, current_price: Decimal) -> Optional[str]:
        if not self.trading_enabled or current_price is None:
            return None
        lower = self.target_price * (Decimal(1) - Decimal(self.price_tolerance_bps) / Decimal(10000))
        upper = self.target_price * (Decimal(1) + Decimal(self.price_tolerance_bps) / Decimal(10000))
        if current_price < lower:
            return "buy"
        if current_price > upper:
            return "sell"
        return None

__all__ = ["PriceStabilizer"]
