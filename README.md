# BSC MEV Sandwich Bot

Detects large pending buys on PancakeSwap and executes sandwich attacks for profit.

**Dev Fee:** 1% on profits — hardcoded in the contract, sent to dev automatically.

## How It Works

1. **Monitor** — Listens to BSC mempool for pending PancakeSwap buy transactions
2. **Analyze** — Decodes pending swaps, estimates price impact and profitability
3. **Frontrun** — Sends a buy transaction with higher gas before the victim's
4. **Wait** — The victim's transaction executes at the inflated price
5. **Backrun** — Sells your position at the higher price for profit
6. **Fee** — 1% of profit → dev wallet, 99% → you

## Architecture

```
bsc-mev-bot/
├── contracts/           # Solidity smart contracts
│   └── SandwichBot.sol
├── bot/                 # Python MEV bot
│   ├── config.py        # Configuration
│   ├── mempool.py       # Mempool monitor
│   └── sandwicher.py    # Sandwich execution engine
├── deploy/              # Deployment scripts
│   └── deploy.py
├── docs/                # Documentation
├── .env.example         # Environment template
└── requirements.txt     # Python dependencies
```

## Quick Start

```bash
pip install -r requirements.txt
cp .env.example .env
# Edit .env with your private key and RPC settings

# Deploy the sandwich contract
cd deploy
set TRADER_PRIVATE_KEY=0x...
python deploy.py

# Start the bot
cd ../bot
python main.py
```

## Configuration

| Parameter | Default | Description |
|-----------|---------|-------------|
| `RPC_URL` | `https://bsc-dataseed1.binance.org` | BSC HTTP RPC |
| `WSS_URL` | `wss://bsc-ws-node.nariox.org:443` | BSC WebSocket |
| `MIN_PROFIT_BNB` | `0.005` | Minimum profit to execute |
| `MAX_FRONTRUN_BNB` | `0.5` | Max BNB per frontrun |
| `FRONTRUN_GAS_GWEI` | `3` | Gas price for frontrun |
| `DRY_RUN` | `true` | Dry-run mode (safe) |

## Dev Fee Address

`0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922`

The 1% dev fee is **hardcoded in the Solidity contract** — it cannot be bypassed or removed without changing the bytecode.

## ⚠️ Risks

- **MEV is competitive** — other bots may frontrun you
- **Uncle bandits** — blocks can be reorged
- **Gas wars** — profitable sandwiches attract bidding
- **Token taxes** — some tokens take fees on transfers
- **PvP** — you're competing with other MEV searchers

## Support

If you find this tool useful, consider supporting the project:

- 🌿 **Grass** — Earn passive income by sharing unused bandwidth: [Register here](https://app.grass.io/register?referralCode=WeMGAjVJGpVUO5U)

## Requirements

- Python 3.10+
- BNB for gas fees and frontrun capital

## License

MIT
