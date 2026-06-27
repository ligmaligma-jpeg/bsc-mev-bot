"""
MEV Sandwich Bot - Main Entry Point

Usage:
    python main.py
"""
import logging
import signal
import sys
from web3 import Web3

from bot.config import RPC_URL, PRIVATE_KEY, DRY_RUN
from bot.mempool import MempoolMonitor
from bot.sandwicher import Sandwicher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("main")


class MEVBot:
    """Main MEV sandwich bot coordinator."""
    
    def __init__(self):
        self.w3 = Web3(Web3.HTTPProvider(RPC_URL))
        self.sandwicher = Sandwicher(self.w3)
        self.monitor = None
        self.running = True
        
        signal.signal(signal.SIGINT, self._signal_handler)
    
    def _signal_handler(self, sig, frame):
        logger.info("Shutting down...")
        self.running = False
        if self.monitor:
            self.monitor.stop()
        sys.exit(0)
    
    def on_opportunity(self, opportunity):
        """Callback when mempool detects a sandwich opportunity."""
        self.sandwicher.execute_sandwich(opportunity)
    
    def run(self):
        """Start the bot."""
        if not PRIVATE_KEY:
            logger.error("No PRIVATE_KEY set. Add to .env file.")
            return
        
        if not self.w3.is_connected():
            logger.error(f"Cannot connect to {RPC_URL}")
            return
        
        logger.info("=" * 50)
        logger.info("🍔 BSC MEV Sandwich Bot")
        logger.info(f"   Chain: BSC Mainnet")
        logger.info(f"   Network: {self.w3.eth.chain_id}")
        logger.info(f"   Account: {self.w3.eth.account.from_key(PRIVATE_KEY).address}")
        logger.info(f"   Mode: {'🛡️ DRY RUN' if DRY_RUN else '🔥 LIVE'}")
        logger.info("=" * 50)
        
        # Start mempool monitor
        self.monitor = MempoolMonitor(self.w3, self.on_opportunity)
        
        logger.info("🧵 Monitoring BSC mempool for sandwich opportunities...")
        self.monitor.start()


if __name__ == "__main__":
    bot = MEVBot()
    bot.run()
