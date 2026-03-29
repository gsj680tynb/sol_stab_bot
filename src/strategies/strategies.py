# src/strategies/stabilize.py

"""
Estrategia de estabilización de precio para pool de Raydium.

Objetivo:
Mantener el precio de un token (token_pc) en su par con un token base (token_coin, ej. SOL/USDC)
cerca de un precio objetivo (ej. $1). Realiza pequeñas compras/ventas para estabilizarlo.

Consideraciones:
- Baja liquidez: La liquidez es limitada (ej. $150 total), por lo que los trades deben ser muy pequeños
  para evitar slippage drástico.
- Token base: Asume que token_coin es el activo base (ej. SOL, USDC) con el que se compara el precio.
- Raydium AMM v4: Se asume el uso de la versión 4 del AMM de Raydium.

Dependencias:
- solana_client.py (SolanaClientReal, SolanaClientDryRun)
- dex/raydium.py (RaydiumClient)
- config.json (para config del pool, tokens y parámetros de estrategia)
"""

import asyncio
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, Any, Optional, List

from solana.keypair import Keypair
from solana.publickey import PublicKey
from solana.rpc.api import Client as SolanaRpcClient
from solana.rpc.types import TxOpts
from solana.transaction import Transaction

# Importa tus clientes y utilidades
# Asegúrate de que estos imports coincidan con la estructura de tu proyecto
try:
    from solana_client import SolanaClientReal, SolanaClientDryRun, SolanaClientError
    from dex.raydium import RaydiumClient, ensure_associated_token_account
except ImportError:
    print("Error: Asegúrate de que solana_client.py y dex/raydium.py estén en los directorios correctos.")
    # Mock para permitir la ejecución si los imports fallan pero la estructura es la esperada
    class MockClient:
        def __init__(self, *args, **kwargs): pass
        def __getattr__(self, name): return lambda *a, **kw: None
    SolanaClientReal = MockClient
    SolanaClientDryRun = MockClient
    SolanaClientError = Exception
    RaydiumClient = MockClient
    ensure_associated_token_account = lambda *a, **kw: PublicKey(0)


class PriceStabilizerStrategy:
    """
    Estrategia para mantener un token cerca de un precio objetivo mediante pequeños trades.
    """
    def __init__(self, client: SolanaClientReal | SolanaClientDryRun, config_path: str = "config.json"):
        self.client = client
        self.config_path = Path(config_path)
        self.config: Dict[str, Any] = {}
        self.raydium_client: Optional[RaydiumClient] = None
        self.amount_to_trade: Decimal = Decimal("0")
        self.target_price: Decimal = Decimal("1.0")
        self.price_tolerance_bps: int = 100  # 1% (100 bps)
        self.trading_enabled: bool = True
        self.pool_info: Dict[str, Any] = {}
        self.token_coin_info: Dict[str, Any] = {}
        self.token_pc_info: Dict[str, Any] = {}
        self.user_owner: Optional[PublicKey] = None
        self.user_token_coin_ata: Optional[PublicKey] = None
        self.user_token_pc_ata: Optional[PublicKey] = None

    def load_config(self) -> None:
        """Carga la configuración general y para esta estrategia."""
        try:
            with open(self.config_path, "r") as f:
                self.config = json.load(f)
        except FileNotFoundError:
            raise FileNotFoundError(f"Config file not found at {self.config_path}")
        except json.JSONDecodeError:
            raise ValueError(f"Could not decode JSON from {self.config_path}")

        # Cargar parámetros específicos de la estrategia
        strategy_config = self.config.get("price_stabilizer", {})
        self.amount_to_trade = Decimal(strategy_config.get("amount_to_trade_units", "0.001")) # Unidades del token a tradear
        self.target_price = Decimal(strategy_config.get("target_price", "1.0"))
        self.price_tolerance_bps = int(strategy_config.get("price_tolerance_bps", 100))
        self.trading_enabled = bool(strategy_config.get("trading_enabled", True))

        # Cargar información del pool y tokens
        self.pool_info = self.config.get("pool", {})
        self.token_coin_info = self.config.get("tokens", {}).get("coin", {}) # Token base (ej. SOL, USDC)
        self.token_pc_info = self.config.get("tokens", {}).get("pc", {}) # Token a estabilizar (ej. MYTOKEN)

        if not self.pool_info or not self.token_coin_info or not self.token_pc_info:
            raise ValueError("Configuración de pool o tokens incompleta para la estrategia.")

    def initialize(self, client: SolanaClientReal | SolanaClientDryRun) -> None:
        """Inicializa el cliente y prepara las variables necesarias."""
        self.client = client
        self.load_config()
        if isinstance(self.client, SolanaClientReal):
            self.raydium_client = RaydiumClient(rpc_client=self.client.rpc_client)
        else: # DryRun client
            self.raydium_client = RaydiumClient() # Pass None or mock client if needed

        # Obtener información del usuario y ATAs
        self.user_owner = self.client.fee_payer
        if not self.user_owner:
            raise SolanaClientError("Fee payer no está configurado.")
        
        self.user_token_coin_ata = self.client.get_associated_token_account(self.user_owner, PublicKey(self.token_coin_info["mint"]))
        self.user_token_pc_ata = self.client.get_associated_token_account(self.user_owner, PublicKey(self.token_pc_info["mint"]))

        print(f"Estrategia Price Stabilizer inicializada:")
        print(f"  Token a estabilizar: {self.token_pc_info['symbol']} ({self.token_pc_info['mint']})")
        print(f"  Token base: {self.token_coin_info['symbol']} ({self.token_coin_info['mint']})")
        print(f"  Precio objetivo: {self.target_price}")
        print(f"  Límite de slippage (bps): {self.price_tolerance_bps}")
        print(f"  Monto a tradear (units): {self.amount_to_trade}")
        print(f"  Owner, ATAs: {self.user_owner}, {self.user_token_coin_ata}, {self.user_token_pc_ata}")

    async def get_current_price(self) -> Optional[Decimal]:
        """
        Calcula el precio actual del token PC en términos del token Coin.
        (Token PC Price = Reserve Coin / Reserve PC)
        Retorna: Precio en Decimal o None si falla.
        """
        if not isinstance(self.client, (SolanaClientReal, SolanaClientDryRun)):
            print("Estrategia: Cliente Solana no inicializado correctamente.")
            return None

        try:
            # Necesitamos obtener las reservas del pool. Esto debe ser soportado por RaydiumClient.
            # Si RaydiumClient no lo soporta, tendríamos que fetch directamente las account data
            # para las token accounts del pool.

            # --- Placeholder para obtener reservas ---
            # Implementa esto en RaydiumClient (o similar)
            # Si usas DryRun, estas calls deben retornar valores simulados.
            # Ejemplo conceptual:
            # reserves = await self.raydium_client.get_pool_reserves(
            #    PublicKey(self.pool_info["amm_id"]), # O pool_coin_token_account, etc.
            #    PublicKey(self.token_coin_info["mint"]), # O pool_pc_token_account
            # )
            # reserve_coin = Decimal(reserves["token_coin"]["amount"])
            # reserve_pc = Decimal(reserves["token_pc"]["amount"])

            # Por ahora, simulamos para que el código sea ejecutable
            if isinstance(self.client, SolanaClientDryRun):
                print("Simulando get_current_price (DryRun)")
                reserve_coin = Decimal("1000000") # 1 SOL equiv.
                reserve_pc = Decimal("1000000") # ~1 MYTOKEN equiv.
            else: # SolanaClientReal
                print("Fetching pool reserves (Real simulation needed)")
                # Aquí necesitarías obtener las reservas reales.
                # Ejemplo de cómo obtendrías balances si tuvieras las cuentas:
                reserve_coin_str = self.client.get_token_balance(PublicKey(self.pool_info["pool_coin_token_account"]))
                reserve_pc_str = self.client.get_token_balance(PublicKey(self.pool_info["pool_pc_token_account"]))
                reserve_coin = Decimal(reserve_coin_str)
                reserve_pc = Decimal(reserve_pc_str)
            # --- Fin Placeholder ---

            # Calcular precio: PC_Price = Reserve_Coin / Reserve_PC
            # Asegurarse de que las reservas no sean cero
            if reserve_pc <= 0:
                print("Advertencia: Reserva del token PC en el pool es cero o menor.")
                return None
            
            # Aplicar decimales para obtener el precio real
            decimals_coin = self.token_coin_info.get("decimals", 9)
            decimals_pc = self.token_pc_info.get("decimals", 6)
            
            price_coin_in_pc = (reserve_coin / Decimal(10**decimals_coin)) / (reserve_pc / Decimal(10**decimals_pc))
            
            # El precio que nos interesa es el de PC en términos de COIN
            # Si Token PC es MYTOKEN y Token Coin es SOL, y Pool tiene 100 SOL y 100 MYTOKEN:
            # Price MYTOKEN in SOL = (100 SOL) / (100 MYTOKEN) = 1 SOL/MYTOKEN
            current_price = price_coin_in_pc
            
            print(f"Reservas: Coin={reserve_coin} ({self.token_coin_info['symbol']}), PC={reserve_pc} ({self.token_pc_info['symbol']})")
            print(f"Precio actual: {current_price:.12f} {self.token_coin_info['symbol']} / {self.token_pc_info['symbol']}")
            return current_price

        except Exception as e:
            print(f"Error al obtener el precio actual: {e}")
            return None

    def calculate_trade_amount(self, is_buy: bool) -> Decimal:
        """
        Calcula la cantidad a tradear, ajustada por los decimales y la liquidez.
        Retorna la cantidad en unidades del token a tradear.
        """
        if not self.trading_enabled:
            return Decimal("0")

        token_to_trade_info = self.token_pc_info if is_buy else self.token_pc_info # we trade token_pc
        token_base_info = self.token_coin_info # we pay in token_coin

        amount_in_units = self.amount_to_trade # base amount
        
        # Ajustar por decimales si es necesario al construir la instrucción, pero la cantidad base la definimos en unidades.
        # Para este cálculo simple, devolvemos la cantidad en unidades bases (ej. 0.001 tokens).
        return amount_in_units

    def determine_trade_action(self, current_price: Decimal) -> Optional[str]:
        """
        Decide si comprar, vender o no hacer nada.
        Retorna: "buy", "sell", o None.
        """
        if not self.trading_enabled or current_price is None:
            return None
