import logging
from datetime import datetime
from typing import List, Dict, Optional

from tinkoff.invest import Client, MoneyValue, OrderDirection, OrderType, CandleInterval
from tinkoff.invest.constants import INVEST_GRPC_API_SANDBOX

logger = logging.getLogger(__name__)


class TinkoffAPI:
    """Клиент для работы с API Т-Инвестиций через gRPC SDK"""
    
    def __init__(self, token: str, use_sandbox: bool = True):
        self.token = token
        self.use_sandbox = use_sandbox
        self._client = None
    
    def _get_client(self):
        if self._client is None:
            target = INVEST_GRPC_API_SANDBOX if self.use_sandbox else None
            self._client = Client(self.token, target=target)
        return self._client
    
    def get_accounts(self) -> List[Dict]:
        """Получает список счетов"""
        client = self._get_client()
        if self.use_sandbox:
            response = client.sandbox.get_sandbox_accounts()
        else:
            response = client.users.get_accounts()
        return [{"id": acc.id, "name": acc.name, "type": acc.type} for acc in response.accounts]
    
    def get_balance(self, account_id: str) -> float:
        """Получает баланс счёта в рублях"""
        client = self._get_client()
        if self.use_sandbox:
            portfolio = client.sandbox.get_sandbox_portfolio(account_id=account_id)
        else:
            portfolio = client.operations.get_portfolio(account_id=account_id)
        
        # Суммируем все активы
        shares = portfolio.total_amount_shares
        bonds = portfolio.total_amount_bonds
        currency = portfolio.total_amount_currencies
        
        total_units = shares.units + bonds.units + currency.units
        total_nano = shares.nano + bonds.nano + currency.nano
        
        return float(total_units) + float(total_nano) / 10**9
    
    def get_portfolio(self, account_id: str) -> Dict:
        """Получает портфель"""
        client = self._get_client()
        if self.use_sandbox:
            response = client.sandbox.get_sandbox_portfolio(account_id=account_id)
        else:
            response = client.operations.get_portfolio(account_id=account_id)
        total = response.total_amount_shares
        return {
            "totalAmountShares": {"units": total.units, "nano": total.nano}
        }
    
    def get_candles(self, figi: str, from_time: datetime, to_time: datetime, interval: str = "1min") -> List[Dict]:
        """Получает свечи"""
        client = self._get_client()
        interval_map = {
            "1min": CandleInterval.CANDLE_INTERVAL_1_MIN,
            "5min": CandleInterval.CANDLE_INTERVAL_5_MIN,
            "15min": CandleInterval.CANDLE_INTERVAL_15_MIN,
            "hour": CandleInterval.CANDLE_INTERVAL_HOUR,
        }
        candles = client.market_data.get_candles(
            figi=figi,
            from_=from_time,
            to=to_time,
            interval=interval_map.get(interval, CandleInterval.CANDLE_INTERVAL_1_MIN)
        )
        result = []
        for candle in candles.candles:
            result.append({
                "open": {"units": candle.open.units, "nano": candle.open.nano},
                "high": {"units": candle.high.units, "nano": candle.high.nano},
                "low": {"units": candle.low.units, "nano": candle.low.nano},
                "close": {"units": candle.close.units, "nano": candle.close.nano},
                "volume": candle.volume,
                "time": candle.time.isoformat()
            })
        return result
    
    def post_order(self, account_id: str, figi: str, quantity: int, direction: str, price: Optional[float] = None) -> Dict:
        """Выставляет заявку"""
        client = self._get_client()
        dir_map = {"BUY": OrderDirection.ORDER_DIRECTION_BUY, "SELL": OrderDirection.ORDER_DIRECTION_SELL}
        order = client.orders.post_order(
            figi=figi,
            quantity=quantity,
            direction=dir_map[direction],
            account_id=account_id,
            order_type=OrderType.ORDER_TYPE_MARKET if price is None else OrderType.ORDER_TYPE_LIMIT,
        )
        return {"orderId": order.order_id, "status": order.execution_report_status}
    
    def open_sandbox_account(self) -> str:
        """Создаёт счёт в песочнице"""
        client = self._get_client()
        response = client.sandbox.open_sandbox_account()
        return response.account_id
    
    def sandbox_pay_in(self, account_id: str, units: int = 1000) -> Dict:
        """Пополняет счёт в песочнице"""
        client = self._get_client()
        response = client.sandbox.sandbox_pay_in(
            account_id=account_id,
            amount=MoneyValue(currency="rub", units=units, nano=0)
        )
        logger.info(f"✅ Пополнение на {units} ₽ выполнено")
        return {"balance": response.balance}
    
    def close(self):
        if self._client:
            self._client.close()
            self._client = None
