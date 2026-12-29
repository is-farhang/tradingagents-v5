from tradingagents.portfolio import Position, PortfolioContext
from math import isfinite
SYMBOL_MAP={'XAUUSD':'GC=F','EURUSD':'EURUSD=X','GBPUSD':'GBPUSD=X','BTCUSD':'BTC-USD','ETHUSD':'ETH-USD','Wall Street 30':'^DJI','XAGUSD':'SI=F','USDJPY':'JPY=X','GBPJPY':'GBPJPY=X','EURJPY':'EURJPY=X','AUDUSD':'AUDUSD=X','USDCAD':'CAD=X','SOLUSD':'SOL-USD','NVDA':'NVDA','TSLA':'TSLA','AAPL':'AAPL'}
def build_portfolio(positions, contract_sizes):
    result=[]
    for p in positions:
        if p.get('magic')!=260529: continue
        symbol=p['symbol']
        volume=float(p['volume']); size=float(contract_sizes[symbol]); price=float(p['price_open'])
        if not all(isfinite(x) and x>0 for x in (volume,size,price)): raise ValueError('Invalid position data')
        if p['type'] not in (0,1): raise ValueError('Unknown position side')
        result.append(Position(ticker=SYMBOL_MAP[symbol],quantity=volume*size*(1 if p['type']==0 else -1),average_price=price))
    return PortfolioContext(positions=result)
