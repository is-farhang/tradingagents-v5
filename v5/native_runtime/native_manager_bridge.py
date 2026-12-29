from tradingagents.graph.trading_graph import TradingAgentsGraph
from config import CONFIG
class NativeManager:
    def __init__(self): self.graph=TradingAgentsGraph(config=CONFIG,debug=False)
    def analyze(self,ticker,date,portfolio,asset_type='stock'):
        state,signal=self.graph.propagate(ticker,date,asset_type=asset_type,portfolio=portfolio)
        return {'ticker':ticker,'signal':str(signal),'decision':state.get('final_trade_decision'),'execution_enabled':False}
