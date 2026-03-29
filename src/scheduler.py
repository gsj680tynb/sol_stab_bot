from __future__ import annotations
from typing import List
import asyncio
import json
import logging

from trading_scenarios import load_scenarios_from_file
from solana_client import SolanaClientDryRun

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

class Scheduler:
    def __init__(self, config_path: str, mode: str = "DRY_RUN"):
        """
        Initializes the scheduler.
        mode can be "DRY_RUN" or "REAL".
        """
        self.config_path = config_path
        self.scenarios: List = []
        self.mode = mode.upper() # Ensure mode is uppercase for comparison
        # Select client based on mode
        if self.mode == "REAL":
            # TODO: Configure SolanaClientReal with actual RPC URL and keypair path from config.json
            logger.info("Scheduler initialized in REAL mode. Ensure config.json has RPC URL and keypair path.")
            from solana_client import SolanaClientReal
            self.client = SolanaClientReal(rpc_url="https://api.devnet.solana.com", keypair_path=None, dry_run=False)
        else:
            logger.info("Scheduler initialized in DRY_RUN mode.")
            self.client = SolanaClientDryRun()

        self.scenarios: List = []

    def load(self):
        self.scenarios = load_scenarios_from_file(self.config_path)
        logger.info("Loaded scenarios", count=len(self.scenarios))

    async def _run_one(self, scenario: Scenario):
        context = {"client": self.client}
        from trading_scenarios import run_scenario
        run_scenario(scenario, context)
        await asyncio.sleep(0)

    async def start(self):
        self.load()
        tasks = []
        for sc in self.scenarios:
            tasks.append(asyncio.create_task(self._run_one(sc)))
        await asyncio.gather(*tasks)


def main():
    sched = Scheduler("/home/ubuntu/my_bot_solana/botbyClaw/config/scenarios.json")
    asyncio.run(sched.start())


if __name__ == "__main__":
    main()
