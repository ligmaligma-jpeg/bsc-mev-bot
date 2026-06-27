"""
MEV Sandwich Bot - Mempool Monitor

Listens to BSC pending transaction pool via WebSocket.
Identifies potential sandwich targets by decoding PancakeSwap swap transactions.
"""
import time
import json
import logging
from typing import Optional, Callable, List, Dict, Any
from web3 import Web3
from web3.exceptions import TransactionNotFound
from hexbytes import HexBytes

from bot.config import (
    WSS_URL, RPC_URL, ROUTER_ADDRESS, WBNB_ADDRESS,
    TARGET_TOKENS, POLL_INTERVAL, MAX_PENDING_TXS
)

logger = logging.getLogger("mempool")

# PancakeSwap router function selectors
SELECTOR_SWAP_EXACT_ETH_FOR_TOKENS = "0x7ff36ab5"  # swapExactETHForTokens
SELECTOR_SWAP_EXACT_ETH_FOR_TOKENS_SUPPORTING = "0xb6f9de95"  # swapExactETHForTokensSupportingFeeOnTransferTokens
SELECTOR_SWAP_EXACT_TOKENS_FOR_TOKENS = "0x38ed1739"  # swapExactTokensForTokens
SELECTOR_SWAP_EXACT_TOKENS_FOR_TOKENS_SUPPORTING = "0x5c11d795"  # swapExactTokensForTokensSupportingFeeOnTransferTokens

# Router ABI for decoding
ROUTER_ABI_SWAP_EXACT_ETH_FOR_TOKENS = {
    "inputs": [
        {"name": "amountOutMin", "type": "uint256"},
        {"name": "path", "type": "address[]"},
        {"name": "to", "type": "address"},
        {"name": "deadline", "type": "uint256"}
    ],
    "name": "swapExactETHForTokens",
    "type": "function"
}

ROUTER_ABI_SWAP_EXACT_ETH_FOR_TOKENS_SUPPORTING = {
    "inputs": [
        {"name": "amountOutMin", "type": "uint256"},
        {"name": "path", "type": "address[]"},
        {"name": "to", "type": "address"},
        {"name": "deadline", "type": "uint256"}
    ],
    "name": "swapExactETHForTokensSupportingFeeOnTransferTokens",
    "type": "function"
}

ROUTER_ABI_SWAP_EXACT_TOKENS_FOR_TOKENS = {
    "inputs": [
        {"name": "amountIn", "type": "uint256"},
        {"name": "amountOutMin", "type": "uint256"},
        {"name": "path", "type": "address[]"},
        {"name": "to", "type": "address"},
        {"name": "deadline", "type": "uint256"}
    ],
    "name": "swapExactTokensForTokens",
    "type": "function"
}


class MempoolMonitor:
    """Monitors BSC mempool for pending PancakeSwap transactions."""
    
    def __init__(self, w3: Web3, on_sandwich_opportunity: Optional[Callable] = None):
        self.w3 = w3
        self.on_sandwich_opportunity = on_sandwich_opportunity
        self.running = False
        self.seen_txs = set()
        self.pending_txs: List[Dict[str, Any]] = []
        self.target_tokens = [t.lower() for t in TARGET_TOKENS] if TARGET_TOKENS else []
    
    def _is_router_tx(self, tx_input: str) -> bool:
        """Check if transaction targets the PancakeSwap router."""
        if not tx_input or len(tx_input) < 10:
            return False
        selector = tx_input[:10]
        return selector in [
            SELECTOR_SWAP_EXACT_ETH_FOR_TOKENS,
            SELECTOR_SWAP_EXACT_ETH_FOR_TOKENS_SUPPORTING,
            SELECTOR_SWAP_EXACT_TOKENS_FOR_TOKENS,
            SELECTOR_SWAP_EXACT_TOKENS_FOR_TOKENS_SUPPORTING,
        ]
    
    def _decode_swap(self, tx: Dict) -> Optional[Dict]:
        """Decode a swap transaction to extract token path and amounts."""
        try:
            tx_input = tx.get("input", "")
            if not tx_input or not self._is_router_tx(tx_input):
                return None
            
            to_addr = tx.get("to", "").lower()
            if to_addr != ROUTER_ADDRESS.lower():
                return None
            
            selector = tx_input[:10]
            data = tx_input[10:]
            
            if selector == SELECTOR_SWAP_EXACT_ETH_FOR_TOKENS or \
               selector == SELECTOR_SWAP_EXACT_ETH_FOR_TOKENS_SUPPORTING:
                # Decode: amountOutMin(uint256), path(address[]), to(address), deadline(uint256)
                amount_out_min = int(data[:64], 16)
                
                # Dynamic path array
                offset = int(data[64:128], 16) * 2
                path_len = int(data[128 + offset:128 + offset + 64], 16)
                path = []
                for i in range(path_len):
                    addr_start = 128 + offset + 64 + i * 64
                    addr_hex = data[addr_start + 24:addr_start + 64]
                    path.append("0x" + addr_hex)
                
                value = int(tx.get("value", "0"), 16) if isinstance(tx.get("value"), str) else tx.get("value", 0)
                
                return {
                    "type": "buy",  # Buying tokens with ETH
                    "amount_in": value,
                    "amount_out_min": amount_out_min,
                    "path": path,
                    "from": tx.get("from", ""),
                    "hash": tx.get("hash", ""),
                    "gas_price": tx.get("gasPrice", 0),
                }
            
            elif selector == SELECTOR_SWAP_EXACT_TOKENS_FOR_TOKENS or \
                 selector == SELECTOR_SWAP_EXACT_TOKENS_FOR_TOKENS_SUPPORTING:
                # Decode: amountIn(uint256), amountOutMin(uint256), path(address[]), to(address), deadline(uint256)
                amount_in = int(data[:64], 16)
                amount_out_min = int(data[64:128], 16)
                
                offset = int(data[128:192], 16) * 2
                path_len = int(data[192 + offset:192 + offset + 64], 16)
                path = []
                for i in range(path_len):
                    addr_start = 192 + offset + 64 + i * 64
                    addr_hex = data[addr_start + 24:addr_start + 64]
                    path.append("0x" + addr_hex)
                
                return {
                    "type": "swap_tokens",
                    "amount_in": amount_in,
                    "amount_out_min": amount_out_min,
                    "path": path,
                    "from": tx.get("from", ""),
                    "hash": tx.get("hash", ""),
                    "gas_price": tx.get("gasPrice", 0),
                }
            
            return None
            
        except Exception as e:
            logger.debug(f"Failed to decode tx: {e}")
            return None
    
    def _is_sandwichable(self, decoded: Dict) -> Optional[Dict]:
        """Check if a swap is a good sandwich target."""
        if not decoded:
            return None
        
        path = decoded.get("path", [])
        if len(path) < 2:
            return None
        
        # First token in path should be WBNB (for ETH buys) or the token (for token->token swaps)
        if decoded["type"] == "buy":
            input_token = path[0].lower()
            output_token = path[-1].lower()
            
            # Must be buying with BNB/WBNB
            if input_token != WBNB_ADDRESS.lower():
                return None
            
            # Skip if it's just swapping WBNB (no sandwichable token)
            if output_token == WBNB_ADDRESS.lower():
                return None
            
            # If target tokens specified, filter
            if self.target_tokens and output_token not in self.target_tokens:
                return None
            
            amount_in_ether = decoded["amount_in"] / 1e18
            if amount_in_ether < 0.1:  # Skip tiny buys (not worth it)
                return None
            
            return {
                "token": output_token,
                "type": "sandwichable_buy",
                "amount_in_eth": amount_in_ether,
                "amount_out_min": decoded["amount_out_min"],
                "gas_price": decoded["gas_price"],
                "tx_hash": decoded["hash"],
                "victim": decoded["from"],
                "path": path,
            }
        
        return None
    
    def on_pending_tx(self, tx_hash: str):
        """Handle a new pending transaction."""
        tx_hash_str = tx_hash.hex() if isinstance(tx_hash, HexBytes) else str(tx_hash)
        
        if tx_hash_str in self.seen_txs:
            return
        
        self.seen_txs.add(tx_hash_str)
        
        try:
            tx = self.w3.eth.get_transaction(tx_hash)
            if not tx or not tx.get("to"):
                return
            
            # Only look at router transactions
            if tx["to"].lower() != ROUTER_ADDRESS.lower():
                return
            
            decoded = self._decode_swap(tx)
            opportunity = self._is_sandwichable(decoded)
            
            if opportunity:
                logger.info(f"🍔 Sandwich opportunity found!")
                logger.info(f"   Token: {opportunity['token']}")
                logger.info(f"   Victim buying: {opportunity['amount_in_eth']:.4f} BNB")
                logger.info(f"   TX: {tx_hash_str[:66]}...")
                
                if self.on_sandwich_opportunity:
                    self.on_sandwich_opportunity(opportunity)
        
        except TransactionNotFound:
            pass
        except Exception as e:
            logger.debug(f"Error processing tx: {e}")
    
    def _subscribe_websocket(self):
        """Subscribe to pending transactions via WebSocket."""
        try:
            # Use eth_subscribe for pending transactions
            self.w3.provider.make_request("eth_subscribe", ["newPendingTransactions"])
            
            while self.running:
                try:
                    result = self.w3.provider.make_request("eth_subscription", [])
                    if result and isinstance(result, dict):
                        params = result.get("params", {})
                        tx_hash = params.get("result")
                        if tx_hash:
                            self.on_pending_tx(tx_hash)
                except Exception as e:
                    logger.warning(f"WS subscription error: {e}")
                    time.sleep(1)
        except Exception as e:
            logger.error(f"WebSocket subscribe failed: {e}")
            logger.info("Falling back to polling mode...")
            self._poll_pending_transactions()
    
    def _poll_pending_transactions(self):
        """Fallback: poll for pending transactions."""
        while self.running:
            try:
                pending = self.w3.eth.get_block("pending", full_transactions=True)
                if pending and pending.get("transactions"):
                    for tx in pending["transactions"]:
                        tx_hash = tx.get("hash")
                        if tx_hash:
                            self.on_pending_tx(tx_hash)
            except Exception as e:
                logger.warning(f"Poll error: {e}")
            
            time.sleep(POLL_INTERVAL)
    
    def start(self):
        """Start monitoring."""
        self.running = True
        logger.info("🧵 Starting mempool monitor...")
        
        if "wss" in WSS_URL.lower() or "ws://" in WSS_URL.lower():
            logger.info(f"Using WebSocket: {WSS_URL}")
            self._subscribe_websocket()
        else:
            logger.info("Using polling mode (no WebSocket configured)")
            self._poll_pending_transactions()
    
    def stop(self):
        self.running = False
