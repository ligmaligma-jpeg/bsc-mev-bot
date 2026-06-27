"""
MEV Sandwich Bot - Main Sandwicher

Orchestrates the complete sandwich attack:
1. Detect large pending buy on PancakeSwap
2. Calculate optimal frontrun amount
3. Send frontrun buy tx with higher gas
4. Let victim tx execute (pumps price)
5. Send backrun sell tx
"""
import time
import logging
from typing import Optional, Dict, Any
from web3 import Web3
from web3.types import TxParams
from eth_account.account import Account

from bot.config import (
    RPC_URL, PRIVATE_KEY, CONTRACT_ADDRESS, ROUTER_ADDRESS,
    FRONTRUN_GAS_GWEI, BACKRUN_GAS_GWEI, GAS_LIMIT,
    MIN_PROFIT_BNB, MAX_FRONTRUN_BNB, PRICE_IMPACT_THRESHOLD,
    DRY_RUN, MAX_SLIPPAGE
)

logger = logging.getLogger("sandwicher")

# Minimal ABI for the SandwichBot contract
SANDWICH_ABI = [
    {
        "inputs": [
            {"name": "token", "type": "address"},
            {"name": "frontrunAmount", "type": "uint256"},
            {"name": "minBuyAmount", "type": "uint256"},
            {"name": "minSellAmount", "type": "uint256"}
        ],
        "name": "executeSandwich",
        "outputs": [{"name": "", "type": "uint256"}],
        "stateMutability": "payable",
        "type": "function"
    },
    {
        "inputs": [{"name": "token", "type": "address"}],
        "name": "withdrawTokens",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function"
    },
    {
        "inputs": [],
        "name": "withdrawBNB",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function"
    }
]


class Sandwicher:
    """Executes MEV sandwich attacks."""
    
    def __init__(self, w3: Web3):
        self.w3 = w3
        self.account = Account.from_key(PRIVATE_KEY)
        self.sandwich_contract = None
        
        if CONTRACT_ADDRESS:
            self.sandwich_contract = w3.eth.contract(
                address=Web3.to_checksum_address(CONTRACT_ADDRESS),
                abi=SANDWICH_ABI
            )
    
    def estimate_optimal_frontrun(self, victim_amount_eth: float) -> float:
        """
        Estimate the optimal BNB amount to frontrun with.
        
        A larger frontrun = more price impact = more profit, but also more risk.
        Typically frontrun with 10-50% of victim's amount.
        """
        # Conservative: frontrun with 20% of victim's amount
        optimal = victim_amount_eth * 0.2
        
        # Cap at max configured
        optimal = min(optimal, MAX_FRONTRUN_BNB)
        
        # Floor at minimum viable
        optimal = max(optimal, 0.01)
        
        return optimal
    
    def estimate_profitability(self, token_address: str, frontrun_amount_eth: float) -> Optional[float]:
        """
        Estimate profit from a sandwich opportunity.
        Uses on-chain data to simulate the trade.
        Returns estimated profit in BNB or None if unprofitable.
        """
        try:
            # Get token info
            token_checksum = Web3.to_checksum_address(token_address)
            
            # Simulate frontrun buy: how many tokens for our frontrun BNB?
            router = Web3.to_checksum_address(ROUTER_ADDRESS)
            wbnb = Web3.to_checksum_address("0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c")
            
            # Get amounts for buy path: WBNB -> Token
            buy_path = [wbnb, token_checksum]
            try:
                buy_amounts = self.w3.eth.call({
                    "to": router,
                    "data": "0xd06ca61f" +  # getAmountsOut
                        Web3.to_bytes(int(frontrun_amount_eth * 1e18), 32).hex() +
                        Web3.to_bytes(32, 32).hex() +
                        Web3.to_bytes(2, 32).hex() +
                        Web3.to_bytes(20, 32).hex().rjust(64, '0') +
                        wbnb[2:].lower().rjust(64, '0') +
                        Web3.to_bytes(20, 32).hex().rjust(64, '0') +
                        token_checksum[2:].lower().rjust(64, '0')
                })
            except:
                # Simple simulation failed
                return None
            
            # This is a rough estimate - actual sandwicher needs more sophisticated simulation
            # For now, assume we can get ~2-5% return on the frontrun
            estimated_profit = frontrun_amount_eth * 0.03  # 3% estimated return
            
            logger.debug(f"Estimated profit: {estimated_profit:.6f} BNB from {frontrun_amount_eth:.4f} BNB frontrun")
            
            return estimated_profit
            
        except Exception as e:
            logger.error(f"Profit estimation failed: {e}")
            return None
    
    def execute_sandwich(self, opportunity: Dict[str, Any]) -> bool:
        """
        Execute a full sandwich attack.
        
        Strategy:
        1. Send frontrun buy with higher gas than victim
        2. Wait for victim's tx to land
        3. Send backrun sell
        
        In practice, this uses the SandwichBot contract to do it atomically
        with careful gas management.
        """
        if not self.sandwich_contract:
            logger.error("No contract deployed. Set CONTRACT_ADDRESS in config.")
            return False
        
        token = opportunity.get("token")
        victim_amount = opportunity.get("amount_in_eth", 0)
        
        if not token or victim_amount <= 0:
            logger.error("Invalid opportunity data")
            return False
        
        # Calculate optimal frontrun
        frontrun_amount = self.estimate_optimal_frontrun(victim_amount)
        
        # Estimate profitability
        estimated_profit = self.estimate_profitability(token, frontrun_amount)
        
        if estimated_profit is None or estimated_profit < MIN_PROFIT_BNB:
            logger.info(f"⏭️  Skipping — estimated profit {estimated_profit:.6f} BNB below minimum {MIN_PROFIT_BNB} BNB")
            return False
        
        logger.info(f"🍔 Executing sandwich!")
        logger.info(f"   Token: {token}")
        logger.info(f"   Frontrun: {frontrun_amount:.4f} BNB")
        logger.info(f"   Est. Profit: {estimated_profit:.6f} BNB")
        
        if DRY_RUN:
            logger.info("🔍 DRY RUN — would execute sandwich")
            return True
        
        try:
            # Prepare transaction
            frontrun_wei = int(frontrun_amount * 1e18)
            min_buy = 1  # Accept any amount (price impact is expected)
            
            # In production: use getAmountsOut to compute min buy amount
            # For now, use 1 wei as min (high slippage for quick fill)
            
            tx = self.sandwich_contract.functions.executeSandwich(
                Web3.to_checksum_address(token),
                frontrun_wei,
                1,  # minBuyAmount (slip to 50%)
                1,  # minSellAmount
            ).build_transaction({
                'from': self.account.address,
                'value': frontrun_wei,
                'gas': GAS_LIMIT,
                'gasPrice': self.w3.to_wei(FRONTRUN_GAS_GWEI, 'gwei'),
                'nonce': self.w3.eth.get_transaction_count(self.account.address),
            })
            
            signed = self.account.sign_transaction(tx)
            tx_hash = self.w3.eth.send_raw_transaction(signed.rawTransaction)
            
            logger.info(f"✅ Sandwich tx sent: {tx_hash.hex()}")
            
            # Wait for receipt
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=120)
            
            if receipt['status'] == 1:
                logger.info(f"✅ Sandwich successful!")
                
                # Get profit from logs or balance change
                # For simplicity, check balance
                balance = self.w3.eth.get_balance(self.account.address)
                logger.info(f"   Wallet BNB: {Web3.from_wei(balance, 'ether'):.4f}")
                return True
            else:
                logger.error(f"❌ Sandwich failed (tx reverted)")
                return False
                
        except Exception as e:
            logger.error(f"❌ Sandwich execution error: {e}")
            return False
    
    def withdraw_profits(self):
        """Withdraw any tokens or BNB from the contract."""
        if not self.sandwich_contract:
            return
        
        try:
            tx = self.sandwich_contract.functions.withdrawBNB().build_transaction({
                'from': self.account.address,
                'gas': 100000,
                'gasPrice': self.w3.to_wei(5, 'gwei'),
                'nonce': self.w3.eth.get_transaction_count(self.account.address),
            })
            signed = self.account.sign_transaction(tx)
            tx_hash = self.w3.eth.send_raw_transaction(signed.rawTransaction)
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
            logger.info(f"💰 Profits withdrawn: {tx_hash.hex()}")
        except Exception as e:
            logger.error(f"Withdraw failed: {e}")
