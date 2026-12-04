import logging
from datetime import datetime
import pytz

logger = logging.getLogger(__name__)


class RiskManager:
    def __init__(self, config):
        self.max_daily_loss_percent = config.MAX_DAILY_LOSS_PERCENT
        self.max_position_size_percent = config.MAX_POSITION_SIZE_PERCENT
        self.max_open_positions = config.MAX_OPEN_POSITIONS
        self.risk_per_trade_percent = config.RISK_PER_TRADE_PERCENT

        self.initial_balance = None
        self.daily_pnl = 0.0
        self.open_positions = []
        self.last_reset_date = None

    def _reset_if_new_day(self):
        """Сброс дневной статистики"""
        moscow_tz = pytz.timezone("Europe/Moscow")
        today = datetime.now(moscow_tz).date()

        if self.last_reset_date != today:
            logger.info(f"📅 Новый торговый день: {today}")
            self.daily_pnl = 0.0
            self.initial_balance = None
            self.last_reset_date = today
            self.open_positions = []

    def can_open_position(self, current_balance: float, position_value: float) -> bool:
        """Проверяет, можно ли открыть позицию"""
        self._reset_if_new_day()

        # Обновляем начальный баланс
        if self.initial_balance is None:
            self.initial_balance = current_balance

        # Проверка дневного лимита убытков
        if self.initial_balance > 0:
            daily_loss_percent = abs(self.daily_pnl) / self.initial_balance * 100
            if self.daily_pnl < 0 and daily_loss_percent >= self.max_daily_loss_percent:
                logger.warning(
                    f"🛑 Дневной лимит убытков достигнут: "
                    f"{daily_loss_percent:.2f}% >= {self.max_daily_loss_percent}%"
                )
                return False

        # Проверка лимита открытых позиций
        if len(self.open_positions) >= self.max_open_positions:
            logger.warning(
                f"🛑 Достигнут лимит открытых позиций: "
                f"{len(self.open_positions)} >= {self.max_open_positions}"
            )
            return False

        # Проверка размера позиции
        max_position_value = current_balance * (self.max_position_size_percent / 100)
        if position_value > max_position_value:
            logger.warning(
                f"🛑 Позиция слишком большая: {position_value:.2f} > {max_position_value:.2f}"
            )
            return False

        return True

    def calculate_position_size(
        self, balance: float, entry_price: float, stop_loss_price: float
    ) -> float:
        """Рассчитывает размер позиции на основе риска"""
        risk_amount = balance * (self.risk_per_trade_percent / 100)
        price_risk = abs(entry_price - stop_loss_price)

        if price_risk == 0:
            return 0.0

        return risk_amount / price_risk

    def add_position(self, position_id: str):
        self.open_positions.append(position_id)
        logger.info(f"➕ Добавлена позиция: {position_id}")

    def remove_position(self, position_id: str):
        if position_id in self.open_positions:
            self.open_positions.remove(position_id)
            logger.info(f"➖ Удалена позиция: {position_id}")

    def update_pnl(self, pnl: float):
        self.daily_pnl += pnl
        logger.info(f"💰 P&L обновлен: {pnl:+.2f}, дневной: {self.daily_pnl:+.2f}")

    def get_status(self) -> dict:
        self._reset_if_new_day()
        return {
            "daily_pnl": self.daily_pnl,
            "open_positions": len(self.open_positions),
            "initial_balance": self.initial_balance,
        }
