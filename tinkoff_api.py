import logging
import requests
import urllib3
from typing import Optional, List, Dict
from datetime import datetime

# Глушим предупреждение о небезопасном соединении (для песочницы это ок)
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)


class TinkoffAPI:
    """Клиент для REST-эндпоинтов Т-Инвестиций (через gRPC-gateway)."""

    def __init__(self, token: str, use_sandbox: bool = True):
        self.token = token
        self.base_url = (
            "https://sandbox-invest-public-api.tinkoff.ru"
            if use_sandbox
            else "https://invest-public-api.tinkoff.ru"
        )
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        self.use_sandbox = use_sandbox

    def _request(self, method: str, endpoint: str, data: Optional[Dict] = None) -> Dict:
        url = f"{self.base_url}{endpoint}"
        try:
            response = requests.request(
                method,
                url,
                headers=self.headers,
                json=data if data is not None else {},
                timeout=10,
                verify=False,  # для песочницы; на реальном счёте заменить на True
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            logger.error(f"Ошибка API запроса: {e}")
            raise

    # --- Пользователь / счета ---
    def get_accounts(self) -> List[Dict]:
        result = self._request(
            "POST", "/tinkoff.public.invest.api.contract.v1.UsersService/GetAccounts"
        )
        return result.get("accounts", [])

    def get_portfolio(self, account_id: str) -> Dict:
        return self._request(
            "POST",
            "/tinkoff.public.invest.api.contract.v1.OperationsService/GetPortfolio",
            {"accountId": account_id},
        )

    # --- Песочница: создание и пополнение счёта ---
    def open_sandbox_account(self) -> str:
        result = self._request(
            "POST",
            "/tinkoff.public.invest.api.contract.v1.SandboxService/OpenSandboxAccount",
        )
        return result.get("accountId", "")

    def sandbox_pay_in(self, account_id: str, units: int = 1000000) -> Dict:
        return self._request(
            "POST",
            "/tinkoff.public.invest.api.contract.v1.SandboxService/SandboxPayIn",
            {
                "accountId": account_id,
                "amount": {"currency": "rub", "units": str(units), "nano": 0},
            },
        )

    # --- Данные рынка ---
    def get_candles(
        self, figi: str, from_time: datetime, to_time: datetime,
        interval: str = "CANDLE_INTERVAL_1MIN",
    ) -> List[Dict]:
        result = self._request(
            "POST",
            "/tinkoff.public.invest.api.contract.v1.MarketDataService/GetCandles",
            {
                "figi": figi,
                "from": from_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "to": to_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "interval": interval,
            },
        )
        return result.get("candles", [])

    # --- Заявки ---
    def post_order(
        self, account_id: str, figi: str, quantity: int, direction: str,
        price: Optional[float] = None,
    ) -> Dict:
        order_type = "ORDER_TYPE_MARKET" if price is None else "ORDER_TYPE_LIMIT"
        data = {
            "accountId": account_id,
            "figi": figi,
            "quantity": str(quantity),
            "direction": direction,
            "orderType": order_type,
        }
        if price is not None:
            data["price"] = {"units": str(int(price)), "nano": int((price % 1) * 10**9)}
        return self._request(
            "POST",
            "/tinkoff.public.invest.api.contract.v1.OrdersService/PostOrder",
            data,
        )
