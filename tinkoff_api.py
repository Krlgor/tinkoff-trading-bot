import logging
import requests
import urllib3
from datetime import datetime
from typing import List, Dict, Optional

# Отключаем предупреждения о небезопасном соединении (для песочницы)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)


class TinkoffAPI:
    """REST-клиент для Т-Инвестиций API v2"""
    
    def __init__(self, token: str, use_sandbox: bool = True):
        self.token = token
        self.use_sandbox = use_sandbox
        # ВАЖНО: /rest/ — обязательный префикс для JSON-запросов
        base = "sandbox-invest-public-api.tinkoff.ru" if use_sandbox else "invest-public-api.tinkoff.ru"
        self.base_url = f"https://{base}/rest"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
    
    def _post(self, method: str, data: Optional[Dict] = None) -> Dict:
        """POST-запрос к REST API"""
        url = f"{self.base_url}{method}"
        try:
            resp = requests.post(
                url,
                headers=self.headers,
                json=data or {},
                timeout=10,
                verify=False  # для песочницы; на реальном счёте → True
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.error(f"API ошибка ({method}): {e}")
            raise
    
    def get_accounts(self) -> List[Dict]:
        """Получает список счетов"""
        result = self._post("/tinkoff.public.invest.api.contract.v1.UsersService/GetAccounts")
        return [{"id": acc["id"], "name": acc.get("name", ""), "type": acc.get("type", "")} 
                for acc in result.get("accounts", [])]
    
    def get_portfolio(self, account_id: str) -> Dict:
        """Получает портфель"""
        result = self._post(
            "/tinkoff.public.invest.api.contract.v1.OperationsService/GetPortfolio",
            {"accountId": account_id}
        )
        total = result.get("totalAmountShares", {})
        return {"totalAmountShares": {"units": total.get("units", 0), "nano": total.get("nano", 0)}}
    
    def get_candles(self, figi: str, from_time: datetime, to_time: datetime, 
                    interval: str = "CANDLE_INTERVAL_1MIN") -> List[Dict]:
        """Получает свечи"""
        result = self._post(
            "/tinkoff.public.invest.api.contract.v1.MarketDataService/GetCandles",
            {
                "figi": figi,
                "from": from_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "to": to_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "interval": interval
            }
        )
        return result.get("candles", [])
    
    def post_order(self, account_id: str, figi: str, quantity: int, 
                   direction: str, price: Optional[float] = None) -> Dict:
        """Выставляет заявку"""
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
        return self._post("/tinkoff.public.invest.api.contract.v1.OrdersService/PostOrder", data)
    
    def open_sandbox_account(self) -> str:
        """Создаёт счёт в песочнице"""
        result = self._post("/tinkoff.public.invest.api.contract.v1.SandboxService/OpenSandboxAccount")
        return result.get("accountId", "")
    
    def sandbox_pay_in(self, account_id: str, units: int = 1000) -> Dict:
        """Пополняет счёт в песочнице"""
        result = self._post(
            "/tinkoff.public.invest.api.contract.v1.SandboxService/SandboxPayIn",
            {
                "accountId": account_id,
                "amount": {"currency": "rub", "units": str(units), "nano": 0}
            }
        )
        return {"balance": result.get("balance", {})}
