import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logger = logging.getLogger(__name__)


class TelegramBot:
    def __init__(self, token: str, chat_id: str, risk_manager, api_client=None, account_id_getter=None):
        self.bot = Bot(token=token)
        self.dp = Dispatcher()
        self.chat_id = chat_id
        self.risk_manager = risk_manager
        self.api_client = api_client
        self.account_id_getter = account_id_getter  # функция, возвращающая account_id
        self._is_trading = False

        self._register_handlers()

    def _register_handlers(self):
        @self.dp.message(Command("start"))
        async def cmd_start(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                await message.answer("⛔ Доступ запрещен")
                return
            await message.answer(
                "🤖 Торговый бот запущен\n"
                "Команды:\n"
                "/status - статус бота\n"
                "/start_trade - начать торговлю\n"
                "/stop_trade - остановить торговлю\n"
                "/stop_all - экстренная остановка"
            )

        @self.dp.message(Command("status"))
        async def cmd_status(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return
            
            # Получаем актуальный баланс из API (если доступен)
            balance_text = "неизвестно"
            if self.api_client and self.account_id_getter:
                try:
                    account_id = self.account_id_getter()
                    if account_id:
                        pf = self.api_client.get_portfolio(account_id)
                        cash = pf.get("cash", 0)
                        shares = pf.get("totalAmountShares", 0)
                        total = cash + shares
                        balance_text = f"{total:,.2f} ₽ (cash: {cash:,.2f} ₽, акции: {shares:,.2f} ₽)"
                except Exception as e:
                    logger.error(f"Ошибка получения баланса: {e}")
                    balance_text = f"ошибка API: {e}"
            
            status = self.risk_manager.get_status()
            text = (
                f"📊 СТАТУС БОТА\n\n"
                f"💰 Дневной P&L: {status['daily_pnl']:+,.2f} ₽\n"
                f"📦 Открытых позиций: {status['open_positions']}\n"
                f"🤖 Торговля: {'✅ Активна' if self._is_trading else '⏸️ Остановлена'}\n"
                f"💵 Баланс счёта: {balance_text}"
            )
            await message.answer(text)

        @self.dp.message(Command("start_trade"))
        async def cmd_start_trade(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return
            self._is_trading = True
            await message.answer("✅ Торговля запущена")
            logger.info("Торговля запущена через Telegram")

        @self.dp.message(Command("stop_trade"))
        async def cmd_stop_trade(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return
            self._is_trading = False
            await message.answer("⏸️ Торговля остановлена")
            logger.info("Торговля остановлена через Telegram")

        @self.dp.message(Command("stop_all"))
        async def cmd_stop_all(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return
            self._is_trading = False
            await message.answer(
                "🛑 ЭКСТРЕННАЯ ОСТАНОВКА\n"
                "Торговля остановлена. Позиции требуют ручного закрытия."
            )
            logger.warning("ЭКСТРЕННАЯ ОСТАНОВКА через Telegram")

    async def send_message(self, text: str):
        """Отправка сообщения в Telegram"""
        try:
            await self.bot.send_message(chat_id=self.chat_id, text=text)
        except Exception as e:
            logger.error(f"Ошибка отправки в Telegram: {e}")

    async def start(self):
        """Запуск бота"""
        logger.info("🤖 Telegram бот запущен")
        await self.dp.start_polling(self.bot)

    @property
    def is_trading(self) -> bool:
        return self._is_trading
