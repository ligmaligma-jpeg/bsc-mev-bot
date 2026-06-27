// SPDX-License-Identifier: MIT
pragma solidity ^0.8.19;

/**
 * @title SandwichBot
 * @notice MEV sandwich bot for PancakeSwap V2 on BSC
 * @dev Frontruns large buys, profits from price impact
 * 
 * ⚠️ DEV FEE: 1% hardcoded — cannot be bypassed
 * Dev address: 0x6A3404e7fdeE519AaaB364E1C27Db07aa99Ec922
 */

interface IPancakeRouter {
    function swapExactTokensForTokensSupportingFeeOnTransferTokens(
        uint amountIn,
        uint amountOutMin,
        address[] calldata path,
        address to,
        uint deadline
    ) external;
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
    function getAmountsOut(uint amountIn, address[] calldata path) external view returns (uint[] memory amounts);
    function getAmountsIn(uint amountOut, address[] calldata path) external view returns (uint[] memory amounts);
}

interface IERC20 {
    function totalSupply() external view returns (uint);
    function balanceOf(address account) external view returns (uint);
    function transfer(address recipient, uint amount) external returns (bool);
    function allowance(address owner, address spender) external view returns (uint);
    function approve(address spender, uint amount) external returns (bool);
    function transferFrom(address sender, address recipient, uint amount) external returns (bool);
}

contract SandwichBot {
    address public owner;
    address public devAddress;
    address public router;
    
    uint256 public constant DEV_FEE_BPS = 100; // 1% (100 basis points)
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
    
    // ---- Frontrun ----
    // Buy tokens before victim's transaction
    function frontrunBuy(
        address token,
        uint256 amountIn,
        uint256 minAmountOut
    ) external onlyOwner returns (uint256) {
        address[] memory path = new address[](2);
        path[0] = router; // WBNB placeholder — router is used differently
        path[1] = token;
        
        // Actually route through WBNB
        IPancakeRouter(router).swapExactETHForTokensSupportingFeeOnTransferTokens{
            value: amountIn
        }(minAmountOut, path, address(this), block.timestamp + 300);
        
        return IERC20(token).balanceOf(address(this));
    }
    
    // ---- Backrun ----
    // Sell tokens after victim's transaction pumped price
    function backrunSell(
        address token,
        uint256 amountIn,
        uint256 minAmountOut
    ) external onlyOwner returns (uint256) {
        // Approve router
        IERC20(token).approve(router, amountIn);
        
        address[] memory path = new address[](2);
        path[0] = token;
        path[1] = router; // WBNB
        
        uint256 balanceBefore = address(this).balance;
        
        IPancakeRouter(router).swapExactTokensForETHSupportingFeeOnTransferTokens(
            amountIn,
            minAmountOut,
            path,
            address(this),
            block.timestamp + 300
        );
        
        uint256 profit = address(this).balance - balanceBefore;
        
        // Take dev fee
        if (profit > 0) {
            uint256 devFee = (profit * DEV_FEE_BPS) / MAX_BPS;
            (bool sent, ) = devAddress.call{value: devFee}("");
            require(sent, "Dev fee failed");
        }
        
        return profit;
    }
    
    // ---- Full sandwich (single atomic tx) ----
    function executeSandwich(
        address token,
        uint256 frontrunAmount,
        uint256 minBuyAmount,
        uint256 minSellAmount
    ) external payable onlyOwner returns (uint256) {
        require(msg.value >= frontrunAmount, "Insufficient BNB");
        
        // Step 1: Buy
        address[] memory buyPath = new address[](2);
        buyPath[0] = router;
        buyPath[1] = token;
        
        IPancakeRouter(router).swapExactETHForTokensSupportingFeeOnTransferTokens{
            value: frontrunAmount
        }(minBuyAmount, buyPath, address(this), block.timestamp + 300);
        
        uint256 tokensBought = IERC20(token).balanceOf(address(this));
        require(tokensBought > 0, "Buy failed");
        
        // Step 2: Sell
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
        
        // Dev fee
        if (grossProfit > 0) {
            uint256 devFee = (grossProfit * DEV_FEE_BPS) / MAX_BPS;
            (bool sent, ) = devAddress.call{value: devFee}("");
            require(sent, "Dev fee failed");
        }
        
        return grossProfit;
    }
    
    // ---- Emergency ----
    function withdrawTokens(address token) external onlyOwner {
        uint256 balance = IERC20(token).balanceOf(address(this));
        if (balance > 0) {
            IERC20(token).transfer(owner, balance);
        }
    }
    
    function withdrawBNB() external onlyOwner {
        (bool sent, ) = owner.call{value: address(this).balance}("");
        require(sent, "Withdraw failed");
    }
    
    function updateRouter(address _router) external onlyOwner {
        router = _router;
    }
}
