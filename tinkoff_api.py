import logging
import requests
import urllib3
from datetime import datetime
from typing import List, Dict, Optional

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = logging.getLogger(__name__)


class TinkoffAPI:
    """REST-клиент Т-Инвестиций API v2 (gRPC-gateway через /rest/)"""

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
        """POST-запрос к REST API"""
        url = f"{self.base_url}{method}"
        try:
            resp = requests.post(
                url,
                headers=self.headers,
                json=data or {},
                timeout=15,
                verify=False,  # для песочницы; на реальном счёте → True
            )
            resp.raise_for_status()
            return resp.json()
        except requests.RequestException as e:
            logger.error(f"API ошибка {method}: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Ответ API: {e.response.text}")
            raise

    @staticmethod
    def _to_float(mv) -> float:
        """Конвертирует Quotation (units+nano) в float"""
        if not mv:
            return 0.0
        units = mv.get("units", 0)
        nano = mv.get("nano", 0)
        return float(units) + float(nano) / 10**9

    # ---------- Счета ----------
    def get_accounts(self) -> List[Dict]:
        """Получает список счетов"""
        r = self._post("/tinkoff.public.invest.api.contract.v1.UsersService/GetAccounts")
        return [{"id": a["id"], "name": a.get("name", "")} for a in r.get("accounts", [])]

    # ---------- Портфель ----------
    def get_portfolio(self, account_id: str) -> Dict:
        """Возвращает портфель в формате: {"cash": float, "totalAmountShares": float, "total": float}"""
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

        cash = self._to_float(r.get("totalAmountCurrencies", {}))
        shares = self._to_float(r.get("totalAmountShares", {}))
        return {"cash": cash, "totalAmountShares": shares, "total": cash + shares}

    # ---------- Открытые позиции (АКЦИИ) ----------
    def get_positions(self, account_id: str) -> List[Dict]:
        """
        Получает список открытых позиций по акциям.
        ВАЖНО: API возвращает quantity и averagePositionPrice как Quotation (объекты),
        а не числа. Нужно парсить через _to_float.
        """
        if self.use_sandbox:
            r = self._post(
                "/tinkoff.public.invest.api.contract.v1.SandboxService/GetSandboxPositions",
                {"accountId": account_id},
            )
        else:
            r = self._post(
                "/tinkoff.public.invest.api.contract.v1.OperationsService/GetPositions",
                {"accountId": account_id},
            )

        logger.info(f"📥 Сырой ответ GetPositions: {r}")

        positions = []
        securities = r.get("securities", [])
        logger.info(f"📥 securities в ответе: {len(securities)} шт.")

        for pos in securities:
            # ВАЖНО: quantity — это Quotation, а не число!
            quantity = self._to_float(pos.get("quantity", {}))
            if quantity > 0:
                avg_price = self._to_float(pos.get("averagePositionPrice", {}))
                figi = pos.get("figi", "")
                uid = pos.get("instrumentUid", "")
                positions.append({
                    "figi": figi,
                    "instrumentUid": uid,
                    "quantity": int(quantity),
                    "averagePrice": avg_price,
                })
                logger.info(f"  📦 Найдена позиция: {figi} (UID={uid}) qty={quantity} avg={avg_price:.2f}")

        logger.info(f"📋 Всего позиций для проверки: {len(positions)}")
        return positions

    # ---------- Песочница: создание и пополнение ----------
    def open_sandbox_account(self) -> str:
        """Создаёт счёт в песочнице"""
        r = self._post("/tinkoff.public.invest.api.contract.v1.SandboxService/OpenSandboxAccount")
        return r.get("accountId", "")

    def sandbox_pay_in(self, account_id: str, units: int = 1000) -> Dict:
        """Пополняет счёт в песочнице"""
        logger.info(f"📤 SandboxPayIn: account={account_id}, units={units}")
        r = self._post(
            "/tinkoff.public.invest.api.contract.v1.SandboxService/SandboxPayIn",
            {"accountId": account_id, "amount": {"currency": "rub", "units": str(units), "nano": 0}},
        )
        logger.info(f"📥 SandboxPayIn ответ: {r}")
        return r

    # ---------- Получение UID инструмента ----------
    def get_uid_by_figi(self, figi: str) -> str:
        """Получает UID по FIGI через FindInstrument"""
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

    # ---------- Свечи ----------
    def get_candles(self, figi: str, from_time: datetime, to_time: datetime,
                    interval: str = "CANDLE_INTERVAL_1_MIN") -> List[Dict]:
        """
        Получает свечи по инструменту.
        interval: CANDLE_INTERVAL_1_MIN, CANDLE_INTERVAL_5_MIN, и т.д.
        """
        instrument_id = self.get_uid_by_figi(figi)

        # Формат RFC3339 с наносекундами (обязательно для API v2)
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

    # ---------- Заявки ----------
    def post_order(self, account_id: str, figi: str, quantity: int,
                   direction: str, price: float = 0.0) -> Dict:
        """
        Выставляет заявку.
        
        ВАЖНО: API требует числовые значения enum и поле price даже для MARKET!
        direction: "BUY" -> 1, "SELL" -> 2
        orderType: MARKET -> 1
        """
        instrument_id = self.get_uid_by_figi(figi)

        # Конвертируем строку в числовой enum protobuf
        direction_map = {"BUY": 1, "SELL": 2}

        price_dict = {
            "units": str(int(price)),
            "nano": int((price % 1) * 10**9)
        } if price > 0 else {"units": "0", "nano": 0}

        data = {
            "accountId": account_id,
            "instrumentId": instrument_id,
            "quantity": quantity,
            "direction": direction_map.get(direction, 1),  # ЧИСЛО, не строка!
            "orderType": 1,  # ORDER_TYPE_MARKET = 1
            "price": price_dict,
        }

        logger.info(f"📤 Заявка {direction}: {data}")

        return self._post(
            "/tinkoff.public.invest.api.contract.v1.OrdersService/PostOrder",
            data,
        )
