# Setup Guide

## Prerequisites

- Python 3.10+
- BNB for:
  - Gas fees (~0.01 BNB for deploy + operations)
  - Frontrun capital (at least 0.1-0.5 BNB recommended)
- A BSC wallet (MetaMask or exported private key)

## Step 1: Install Dependencies

```bash
cd bsc-mev-bot
pip install -r requirements.txt
```

## Step 2: Configure

```bash
cp .env.example .env
```

Edit `.env`:
- `PRIVATE_KEY` — Your BSC wallet private key (with 0x prefix)
- `PUBLIC_KEY` — Your wallet address
- `RPC_URL` — BSC RPC (public ones work but are rate-limited)
- `WSS_URL` — WebSocket for mempool (recommended: private node for production)

## Step 3: Deploy Contract

```bash
cd deploy
set TRADER_PRIVATE_KEY=0x...
python deploy.py
```

This will:
1. Compile SandwichBot.sol
2. Deploy to BSC mainnet
3. Save address to `deployed_sandwich.json`

Copy the contract address to `.env` as `CONTRACT_ADDRESS`.

## Step 4: Fund the Contract

Send some BNB to the deployed contract address for frontrun capital.

## Step 5: Run the Bot

```bash
cd bot
python main.py
```

## Production Tips

1. **Use a private RPC** — Public ones are rate-limited and slower
2. **Start with DRY_RUN=true** — Monitor without executing
3. **Fund gradually** — Start with 0.1 BNB, scale up
4. **Watch the logs** — Check for competitors
5. **Gas bidding** — In competitive times, increase FRONTRUN_GAS_GWEI

## Monitoring

Check bot logs for:
- `🍔 Sandwich opportunity found!` — Potential target detected
- `🍔 Executing sandwich!` — Bot is executing
- `✅ Sandwich successful!` — Profit made
- `⏭️ Skipping` — Below profit threshold

Withdraw profits periodically using the bot's withdraw function or by calling the contract directly on BscScan.
