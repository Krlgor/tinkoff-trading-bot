import logging
from datetime import datetime, date
from typing import Set

logger = logging.getLogger(__name__)


class RiskManager:
    """Управление рисками торгового бота"""

    def __init__(self, config):
        self.max_daily_loss_percent = config.MAX_DAILY_LOSS_PERCENT
        self.max_position_size_percent = config.MAX_POSITION_SIZE_PERCENT
        self.max_open_positions = config.MAX_OPEN_POSITIONS
        self.risk_per_trade_percent = config.RISK_PER_TRADE_PERCENT

        self.initial_balance: float = 0.0
        self.daily_pnl: float = 0.0
        self.open_positions: Set[str] = set()
        self.last_trade_date: date = date.today()

    def _reset_if_new_day(self):
        today = date.today()
        if today != self.last_trade_date:
            logger.info(f"📅 Новый торговый день: {today}")
            self.daily_pnl = 0.0
            self.open_positions.clear()
            self.last_trade_date = today

    def can_open_position(self, total_balance: float, position_value: float) -> bool:
        self._reset_if_new_day()

        if self.initial_balance == 0.0 and total_balance > 0:
            self.initial_balance = total_balance
            logger.info(f"💵 Начальный баланс установлен: {self.initial_balance:,.2f} ₽")

        if len(self.open_positions) >= self.max_open_positions:
            logger.warning(f"⚠️ Лимит позиций: {len(self.open_positions)}/{self.max_open_positions}")
            return False

        max_position_value = total_balance * (self.max_position_size_percent / 100)
        if position_value > max_position_value:
            logger.warning(f"⚠️ Позиция слишком большая: {position_value:,.2f} > {max_position_value:,.2f}")
            return False

        if self.initial_balance > 0:
            daily_loss_percent = abs(min(self.daily_pnl, 0)) / self.initial_balance * 100
            if daily_loss_percent >= self.max_daily_loss_percent:
                logger.warning(f"⚠️ Дневной убыток достиг лимита: {daily_loss_percent:.2f}% >= {self.max_daily_loss_percent}%")
                return False

        return True

    def add_position(self, order_id: str):
        self.open_positions.add(order_id)
        logger.info(f"📦 Позиция добавлена: {order_id} (всего: {len(self.open_positions)})")

    def remove_position(self, order_id: str):
        if order_id in self.open_positions:
            self.open_positions.remove(order_id)
            logger.info(f"📦 Позиция удалена: {order_id} (осталось: {len(self.open_positions)})")

    def update_daily_pnl(self, pnl: float):
        self.daily_pnl += pnl
        logger.info(f"💰 Дневной P&L обновлён: {self.daily_pnl:+,.2f} ₽")

    def get_status(self) -> dict:
        self._reset_if_new_day()
        return {
            "daily_pnl": self.daily_pnl or 0.0,
            "open_positions": len(self.open_positions),
            "initial_balance": self.initial_balance or 0.0,
        }
