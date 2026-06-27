"""
Deploy SandwichBot contract to BSC

Usage:
    set TRADER_PRIVATE_KEY=0x...
    python deploy.py
"""
import os
import json
import logging
from web3 import Web3
from eth_account import Account
from solcx import compile_source, install_solc

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("deploy")

RPC_URL = "https://bsc-dataseed1.binance.org"
ROUTER_ADDRESS = "0x10ED43C718714eb63d5aA57B78B54704E256024E"  # PancakeSwap V2
DEV_ADDRESS = "0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922"

PRIVATE_KEY = os.getenv("TRADER_PRIVATE_KEY", "")

CONTRACT_SOURCE = """
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

interface IPancakeRouter {
    function swapExactETHForTokensSupportingFeeOnTransferTokens(
        uint amountOutMin,
        address[] calldata path,
        address to,
        uint deadline
    ) external payable;
    function swapExactTokensForETHSupportingFeeOnTransferTokens(
        uint amountIn,
        uint amountOutMin,
        address[] calldata path,
        address to,
        uint deadline
    ) external;
}

interface IERC20 {
    function balanceOf(address account) external view returns (uint);
    function transfer(address recipient, uint amount) external returns (bool);
    function approve(address spender, uint amount) external returns (bool);
}

contract SandwichBot {
    address public owner;
    address public devAddress;
    address public router;
    
    uint256 public constant DEV_FEE_BPS = 100;
    uint256 public constant MAX_BPS = 10000;
    
    modifier onlyOwner() {
        require(msg.sender == owner, "Not owner");
        _;
    }
    
    constructor(address _router, address _devAddress) {
        owner = msg.sender;
        router = _router;
        devAddress = _devAddress;
    }
    
    receive() external payable {}
    
    function executeSandwich(
        address token,
        uint256 frontrunAmount,
        uint256 minBuyAmount,
        uint256 minSellAmount
    ) external payable onlyOwner returns (uint256) {
        require(msg.value >= frontrunAmount, "Insufficient BNB");
        
        address[] memory buyPath = new address[](2);
        buyPath[0] = router;
        buyPath[1] = token;
        
        IPancakeRouter(router).swapExactETHForTokensSupportingFeeOnTransferTokens{
            value: frontrunAmount
        }(minBuyAmount, buyPath, address(this), block.timestamp + 300);
        
        uint256 tokensBought = IERC20(token).balanceOf(address(this));
        require(tokensBought > 0, "Buy failed");
        
        IERC20(token).approve(router, tokensBought);
        
        address[] memory sellPath = new address[](2);
        sellPath[0] = token;
        sellPath[1] = router;
        
        uint256 balanceBefore = address(this).balance;
        
        IPancakeRouter(router).swapExactTokensForETHSupportingFeeOnTransferTokens(
            tokensBought,
            minSellAmount,
            sellPath,
            address(this),
            block.timestamp + 300
        );
        
        uint256 grossProfit = address(this).balance - balanceBefore;
        
        if (grossProfit > 0) {
            uint256 devFee = (grossProfit * DEV_FEE_BPS) / MAX_BPS;
            (bool sent, ) = devAddress.call{value: devFee}("");
            require(sent, "Dev fee failed");
        }
        
        return grossProfit;
    }
    
    function withdrawBNB() external onlyOwner {
        (bool sent, ) = owner.call{value: address(this).balance}("");
        require(sent, "Withdraw failed");
    }
}
"""


def deploy():
    """Compile and deploy the SandwichBot contract."""
    if not PRIVATE_KEY:
        logger.error("Set TRADER_PRIVATE_KEY environment variable")
        return None
    
    w3 = Web3(Web3.HTTPProvider(RPC_URL))
    account = Account.from_key(PRIVATE_KEY)
    balance = w3.eth.get_balance(account.address)
    
    logger.info(f"Deploying SandwichBot...")
    logger.info(f"  Deployer: {account.address}")
    logger.info(f"  Balance: {Web3.from_wei(balance, 'ether'):.4f} BNB")
    
    if balance < Web3.to_wei(0.01, 'ether'):
        logger.warning("⚠️  Low balance — need at least 0.01 BNB for deployment")
    
    # Compile
    logger.info("Compiling contract...")
    install_solc("0.8.19")
    compiled = compile_source(CONTRACT_SOURCE, output_values=["abi", "bin"])
    contract_id, contract_data = compiled.popitem()
    
    abi = contract_data["abi"]
    bytecode = contract_data["bin"]
    
    # Deploy
    SandwichBot = w3.eth.contract(abi=abi, bytecode=bytecode)
    
    tx = SandwichBot.constructor(
        Web3.to_checksum_address(ROUTER_ADDRESS),
        Web3.to_checksum_address(DEV_ADDRESS)
    ).build_transaction({
        'from': account.address,
        'gas': 3000000,
        'gasPrice': w3.to_wei(3, 'gwei'),
        'nonce': w3.eth.get_transaction_count(account.address),
    })
    
    signed = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.rawTransaction)
    
    logger.info(f"⏳ Deploy tx sent: {tx_hash.hex()}")
    logger.info(f"   Explorer: https://bscscan.com/tx/{tx_hash.hex()}")
    
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash, timeout=300)
    
    if receipt['status'] == 1:
        contract_address = receipt['contractAddress']
        logger.info(f"✅ SandwichBot deployed at: {contract_address}")
        
        # Save
        deployment = {
            "contract_address": contract_address,
            "deployer": account.address,
            "router": ROUTER_ADDRESS,
            "dev_address": DEV_ADDRESS,
            "abi": abi,
            "tx_hash": tx_hash.hex()
        }
        
        with open("deployed_sandwich.json", "w") as f:
            json.dump(deployment, f, indent=2)
        
        logger.info(f"   Saved to deployed_sandwich.json")
        return contract_address
    else:
        logger.error("❌ Deployment failed")
        return None


if __name__ == "__main__":
    deploy()
