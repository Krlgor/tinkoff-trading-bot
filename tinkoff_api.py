import logging
import requests
import urllib3
from datetime import datetime, timezone
from typing import List, Dict, Optional

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)


class TinkoffAPI:
    """REST-клиент Т-Инвестиций API v2"""

    def __init__(self, token: str, use_sandbox: bool = True):
        self.token = token
        self.use_sandbox = use_sandbox
        base = "sandbox-invest-public-api.tinkoff.ru" if use_sandbox else "invest-public-api.tinkoff.ru"
        self.base_url = f"https://{base}/rest"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }
        self._uid_cache: Dict[str, str] = {}

    def _post(self, method: str, data: Optional[Dict] = None) -> Dict:
        url = f"{self.base_url}{method}"
        try:
            resp = requests.post(
                url, headers=self.headers, json=data or {},
                timeout=15, verify=False,
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.error(f"API ошибка {method}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Ответ API: {e.response.text}")
            raise

    def get_accounts(self) -> List[Dict]:
        r = self._post("/tinkoff.public.invest.api.contract.v1.UsersService/GetAccounts")
        return [{"id": a["id"], "name": a.get("name", "")} for a in r.get("accounts", [])]

    def get_portfolio(self, account_id: str) -> Dict:
        if self.use_sandbox:
            r = self._post(
                "/tinkoff.public.invest.api.contract.v1.SandboxService/GetSandboxPortfolio",
                {"accountId": account_id},
            )
        else:
            r = self._post(
                "/tinkoff.public.invest.api.contract.v1.OperationsService/GetPortfolio",
                {"accountId": account_id},
            )

        def to_float(mv):
            if not mv:
                return 0.0
            units = mv.get("units", 0)
            nano = mv.get("nano", 0)
            return float(units) + float(nano) / 10**9

        cash = to_float(r.get("totalAmountCurrencies", {}))
        shares = to_float(r.get("totalAmountShares", {}))
        return {"cash": cash, "totalAmountShares": shares, "total": cash + shares}

    def open_sandbox_account(self) -> str:
        r = self._post("/tinkoff.public.invest.api.contract.v1.SandboxService/OpenSandboxAccount")
        return r.get("accountId", "")

    def sandbox_pay_in(self, account_id: str, units: int = 1000) -> Dict:
        logger.info(f"📤 SandboxPayIn: account={account_id}, units={units}")
        r = self._post(
            "/tinkoff.public.invest.api.contract.v1.SandboxService/SandboxPayIn",
            {"accountId": account_id, "amount": {"currency": "rub", "units": str(units), "nano": 0}},
        )
        logger.info(f"📥 SandboxPayIn ответ: {r}")
        return r

    def get_uid_by_figi(self, figi: str) -> str:
        """Получает UID инструмента по FIGI"""
        if figi in self._uid_cache:
            return self._uid_cache[figi]

        r = self._post(
            "/tinkoff.public.invest.api.contract.v1.InstrumentsService/FindInstrument",
            {"query": figi},
        )
        instruments = r.get("instruments", [])
        if not instruments:
            raise ValueError(f"Инструмент не найден по FIGI: {figi}")

        uid = instruments[0].get("uid", "")
        if not uid:
            raise ValueError(f"UID не найден для FIGI: {figi}")

        self._uid_cache[figi] = uid
        logger.info(f"🔍 UID для {figi}: {uid}")
        return uid

    def get_candles(self, figi: str, from_time: datetime, to_time: datetime,
                    interval: str = "CANDLE_INTERVAL_1_MIN") -> List[Dict]:
        """Получает свечи по инструменту"""
        instrument_id = self.get_uid_by_figi(figi)

        # Формат RFC3339 с наносекундами (обязательно!)
        from_str = from_time.strftime("%Y-%m-%dT%H:%M:%S.") + f"{from_time.microsecond * 1000:09d}Z"
        to_str = to_time.strftime("%Y-%m-%dT%H:%M:%S.") + f"{to_time.microsecond * 1000:09d}Z"

        data = {
            "instrumentId": instrument_id,
            "from": from_str,
            "to": to_str,
            "interval": interval,
        }

        logger.info(f"📊 Запрос свечей: {data}")

        r = self._post(
            "/tinkoff.public.invest.api.contract.v1.MarketDataService/GetCandles",
            data,
        )
        return r.get("candles", [])

    def post_order(self, account_id: str, figi: str, quantity: int,
                   direction: str) -> Dict:
        """Выставляет заявку"""
        instrument_id = self.get_uid_by_figi(figi)
        return self._post(
            "/tinkoff.public.invest.api.contract.v1.OrdersService/PostOrder",
            {
                "accountId": account_id,
                "instrumentId": instrument_id,
                "quantity": quantity,
                "direction": direction,
                "orderType": "ORDER_TYPE_MARKET",
            },
        )
