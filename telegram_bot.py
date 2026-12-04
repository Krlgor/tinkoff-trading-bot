import logging
from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command

logger = logging.getLogger(__name__)


class TelegramBot:
    def __init__(self, token: str, chat_id: str, risk_manager, trading_bot):
        self.bot = Bot(token=token)
        self.dp = Dispatcher()
        self.chat_id = chat_id
        self.risk_manager = risk_manager
        self.trading_bot = trading_bot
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
            status = self.risk_manager.get_status()
            text = (
                f"📊 СТАТУС БОТА\n\n"
                f"💰 Дневной P&L: {status['daily_pnl']:+.2f} ₽\n"
                f"📦 Открытых позиций: {status['open_positions']}\n"
                f"🤖 Торговля: {'✅ Активна' if self._is_trading else '⏸️ Остановлена'}\n"
                f"💵 Начальный баланс: {status['initial_balance'] or 0:.2f} ₽"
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
            # Здесь будет логика закрытия всех позиций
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
