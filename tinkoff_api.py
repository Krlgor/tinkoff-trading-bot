import logging
import requests
from typing import Optional, List, Dict
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class TinkoffAPI:
    """Клиент для работы с REST API Т-Инвестиций"""
    
    def __init__(self, token: str, use_sandbox: bool = True):
        self.token = token
        self.base_url = "https://sandbox-invest-public-api.tinkoff.ru" if use_sandbox else "https://invest-public-api.tinkoff.ru"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        self.use_sandbox = use_sandbox
        
    def _request(self, method: str, endpoint: str, data: Optional[Dict] = None) -> Dict:
        """Выполняет HTTP-запрос к API"""
        url = f"{self.base_url}{endpoint}"
        try:
            response = requests.request(method, url, headers=self.headers, json=data, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка API запроса: {e}")
            raise
    
    def get_accounts(self) -> List[Dict]:
        """Получает список счетов"""
        result = self._request("GET", "/tinkoff.public.invest.api.contract.v1.UsersService/GetAccounts")
        return result.get("accounts", [])
    
    def get_portfolio(self, account_id: str) -> Dict:
        """Получает портфель по счёту"""
        result = self._request("POST", "/tinkoff.public.invest.api.contract.v1.OperationsService/GetPortfolio", 
                              {"accountId": account_id})
        return result
    
    def get_candles(self, figi: str, from_time: datetime, to_time: datetime, interval: str = "CANDLE_INTERVAL_1MIN") -> List[Dict]:
        """Получает свечи по инструменту"""
        from_str = from_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        to_str = to_time.strftime("%Y-%m-%dT%H:%M:%SZ")
        
        result = self._request("POST", "/tinkoff.public.invest.api.contract.v1.MarketDataService/GetCandles",
                              {
                                  "figi": figi,
                                  "from": from_str,
                                  "to": to_str,
                                  "interval": interval
                              })
        return result.get("candles", [])
    
    def post_order(self, account_id: str, figi: str, quantity: int, direction: str, price: Optional[float] = None) -> Dict:
        """Выставляет заявку
        
        direction: "BUY" или "SELL"
        price: если None, то рыночная заявка
        """
        order_type = "ORDER_TYPE_MARKET" if price is None else "ORDER_TYPE_LIMIT"
        
        data = {
            "accountId": account_id,
            "figi": figi,
            "quantity": str(quantity),
            "direction": direction,
            "orderType": order_type
        }
        
        if price is not None:
            data["price"] = {"units": str(int(price)), "nano": int((price % 1) * 10**9)}
        
        result = self._request("POST", "/tinkoff.public.invest.api.contract.v1.OrdersService/PostOrder", data)
        return result
    
    def get_order_state(self, account_id: str, order_id: str) -> Dict:
        """Получает статус заявки"""
        result = self._request("POST", "/tinkoff.public.invest.api.contract.v1.OrdersService/GetOrderState",
                              {"accountId": account_id, "orderId": order_id})
        return result
    
    def cancel_order(self, account_id: str, order_id: str) -> Dict:
        """Отменяет заявку"""
        result = self._request("POST", "/tinkoff.public.invest.api.contract.v1.OrdersService/CancelOrder",
                              {"accountId": account_id, "orderId": order_id})
        return result
