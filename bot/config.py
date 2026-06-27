"""
MEV Sandwich Bot - Configuration
"""
import os
from dotenv import load_dotenv

load_dotenv()

# RPC
RPC_URL = os.getenv("RPC_URL", "https://bsc-dataseed1.binance.org")
WSS_URL = os.getenv("WSS_URL", "wss://bsc-ws-node.nariox.org:443")

# Wallet
PRIVATE_KEY = os.getenv("PRIVATE_KEY", "")
PUBLIC_KEY = os.getenv("PUBLIC_KEY", "")  # Your wallet address

# Contract
CONTRACT_ADDRESS = os.getenv("CONTRACT_ADDRESS", "")
ROUTER_ADDRESS = os.getenv("ROUTER_ADDRESS", "0x10ED43C718714eb63d5aA57B78B54704E256024E")
WBNB_ADDRESS = "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"

# Dev fee address
DEV_ADDRESS = "0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922"

# Gas
FRONTRUN_GAS_GWEI = int(os.getenv("FRONTRUN_GAS_GWEI", "3"))  # Higher than victim
BACKRUN_GAS_GWEI = int(os.getenv("BACKRUN_GAS_GWEI", "5"))
GAS_LIMIT = int(os.getenv("GAS_LIMIT", "500000"))

# Profit thresholds
MIN_PROFIT_BNB = float(os.getenv("MIN_PROFIT_BNB", "0.005"))
MAX_FRONTRUN_BNB = float(os.getenv("MAX_FRONTRUN_BNB", "0.5"))  # Max to frontrun with
PRICE_IMPACT_THRESHOLD = float(os.getenv("PRICE_IMPACT_THRESHOLD", "0.03"))  # 3% min price impact

# Target tokens - only sandwich these pairs
# Empty = watch all PancakeSwap pairs
TARGET_TOKENS = os.getenv("TARGET_TOKENS", "").split(",") if os.getenv("TARGET_TOKENS") else []

# Web3
POLL_INTERVAL = float(os.getenv("POLL_INTERVAL", "0.1"))  # Seconds between tx checks
MAX_PENDING_TXS = int(os.getenv("MAX_PENDING_TXS", "100"))

# Safety
DRY_RUN = os.getenv("DRY_RUN", "true").lower() == "true"
MAX_SLIPPAGE = float(os.getenv("MAX_SLIPPAGE", "0.5"))  # 50% slippage tolerance for fast fills

# Sandwich params (blocks)
FRONTRUN_BLOCKS_AHEAD = int(os.getenv("FRONTRUN_BLOCKS_AHEAD", "1"))  # How many blocks ahead to skip
