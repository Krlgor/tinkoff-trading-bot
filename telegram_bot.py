import logging
from datetime import datetime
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
        self.account_id_getter = account_id_getter
        self._is_trading = False

        self._register_handlers()

    def _register_handlers(self):
        @self.dp.message(Command("start"))
        async def cmd_start(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                await message.answer("⛔ Доступ запрещен")
                return

            text = (
                "🤖 <b>Торговый бот Gorinvest</b>\n\n"
                "📊 <b>Стратегия:</b> Moving Average (10/30)\n"
                "💼 <b>Инструменты:</b> SBER, GAZP, LKOH\n"
                "⚙️ <b>Режим:</b> Песочница (виртуальные деньги)\n\n"
                "📋 <b>Доступные команды:</b>\n"
                "• /status — статус бота и портфеля\n"
                "• /start_trade — запустить торговлю\n"
                "• /stop_trade — остановить торговлю\n"
                "• /stop_all — экстренная остановка\n"
                "• /help — подробная справка\n\n"
                "💡 <b>Как это работает:</b>\n"
                "Бот анализирует рынок каждые 5 минут и открывает позиции при пересечении скользящих средних.\n\n"
                "⚠️ <b>Важно:</b> Это тестовый режим. Реальные деньги не используются."
            )
            await message.answer(text, parse_mode="HTML")

        @self.dp.message(Command("status"))
        async def cmd_status(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return

            # Получаем актуальный баланс из API
            balance_text = "⏳ Загрузка..."
            if self.api_client and self.account_id_getter:
                try:
                    account_id = self.account_id_getter()
                    if account_id:
                        pf = self.api_client.get_portfolio(account_id)
                        cash = pf.get("cash", 0) or 0
                        shares = pf.get("totalAmountShares", 0) or 0
                        total = cash + shares
                        balance_text = (
                            f"💵 <b>Общий баланс:</b> {total:,.2f} ₽\n"
                            f"  ├─ 💰 Свободные средства: {cash:,.2f} ₽\n"
                            f"  └─ 📈 Акции: {shares:,.2f} ₽"
                        )
                except Exception as e:
                    logger.error(f"Ошибка получения баланса: {e}")
                    balance_text = f"❌ Ошибка API: {e}"

            status = self.risk_manager.get_status()
            trading_status = "✅ Активна" if self._is_trading else "⏸️ Остановлена"

            # ВАЖНО: защищаемся от None
            initial_balance = status.get("initial_balance") or 0.0
            daily_pnl = status.get("daily_pnl") or 0.0
            open_positions = status.get("open_positions") or 0

            text = (
                "📊 <b>СТАТУС БОТА</b>\n\n"
                f"{balance_text}\n\n"
                f"📈 <b>Торговля:</b> {trading_status}\n"
                f"📦 <b>Открытых позиций:</b> {open_positions}\n"
                f"💰 <b>Дневной P&L:</b> {daily_pnl:+,.2f} ₽\n"
                f"💵 <b>Начальный баланс:</b> {initial_balance:,.2f} ₽\n\n"
                "🕐 <b>Торговая сессия:</b> Пн-Пт 10:00-18:45 МСК"
            )
            await message.answer(text, parse_mode="HTML")

        @self.dp.message(Command("start_trade"))
        async def cmd_start_trade(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return

            if self._is_trading:
                await message.answer("⚠️ Торговля уже активна")
                return

            self._is_trading = True
            text = (
                "✅ <b>Торговля запущена</b>\n\n"
                "🤖 Бот начал анализ рынка\n"
                "📊 Стратегия: Moving Average (10/30)\n"
                "⏱️ Анализ каждые 5 минут\n\n"
                "💡 Используйте /stop_trade для остановки"
            )
            await message.answer(text, parse_mode="HTML")
            logger.info("Торговля запущена через Telegram")

        @self.dp.message(Command("stop_trade"))
        async def cmd_stop_trade(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return

            if not self._is_trading:
                await message.answer("⚠️ Торговля уже остановлена")
                return

            self._is_trading = False
            text = (
                "⏸️ <b>Торговля остановлена</b>\n\n"
                "🤖 Бот перестал открывать новые позиции\n"
                "📦 Открытые позиции остаются активными\n\n"
                "💡 Используйте /start_trade для возобновления"
            )
            await message.answer(text, parse_mode="HTML")
            logger.info("Торговля остановлена через Telegram")

        @self.dp.message(Command("stop_all"))
        async def cmd_stop_all(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return

            self._is_trading = False
            text = (
                "🛑 <b>ЭКСТРЕННАЯ ОСТАНОВКА</b>\n\n"
                "⚠️ Торговля немедленно остановлена\n"
                "📦 Все открытые позиции требуют ручного закрытия\n"
                "🔧 Требуется вмешательство оператора\n\n"
                "⚠️ <b>Внимание:</b> Проверьте портфель в приложении Т-Инвестиций"
            )
            await message.answer(text, parse_mode="HTML")
            logger.warning("ЭКСТРЕННАЯ ОСТАНОВКА через Telegram")

        @self.dp.message(Command("help"))
        async def cmd_help(message: types.Message):
            if str(message.chat.id) != self.chat_id:
                return

            text = (
                "❓ <b>СПРАВКА</b>\n\n"
                "<b>Основные команды:</b>\n"
                "• /start — приветствие и описание бота\n"
                "• /status — текущий статус и баланс\n"
                "• /start_trade — запустить торговлю\n"
                "• /stop_trade — остановить торговлю\n"
                "• /stop_all — экстренная остановка\n"
                "• /help — эта справка\n\n"
                "<b>Как работает бот:</b>\n"
                "📊 Анализирует SBER, GAZP, LKOH\n"
                "⏱️ Каждые 5 минут проверяет рынок\n"
                "🎯 Открывает позиции при сигнале MA(10/30)\n"
                "🛡️ Риск-менеджмент: макс. 2% на сделку\n\n"
                "<b>Торговая сессия:</b>\n"
                "🕐 Пн-Пт 10:00-18:45 МСК\n"
                "🌙 В выходные и ночью бот отдыхает"
            )
            await message.answer(text, parse_mode="HTML")

    async def send_message(self, text: str):
        """Отправка сообщения в Telegram"""
        try:
            await self.bot.send_message(chat_id=self.chat_id, text=text, parse_mode="HTML")
        except Exception as e:
            logger.error(f"Ошибка отправки в Telegram: {e}")

    async def send_trade_notification(self, ticker: str, quantity: int, price: float,
                                       order_id: str, direction: str = "BUY"):
        """Отправка уведомления о сделке"""
        emoji = "🟢" if direction == "BUY" else "🔴"
        direction_text = "ПОКУПКА" if direction == "BUY" else "ПРОДАЖА"

        text = (
            f"{emoji} <b>НОВАЯ СДЕЛКА</b>\n\n"
            f"📈 <b>{direction_text}</b> {ticker}\n"
            f"📦 Количество: {quantity} лотов\n"
            f"💰 Цена: {price:.2f} ₽\n"
            f"🆔 Order ID: {order_id}\n\n"
            f"⏰ {datetime.now().strftime('%d.%m.%Y %H:%M')}"
        )
        await self.send_message(text)

    async def send_error_notification(self, error: str):
        """Отправка уведомления об ошибке"""
        text = (
            "⚠️ <b>ОШИБКА В РАБОТЕ БОТА</b>\n\n"
            f"❌ {error}\n\n"
            f"⏰ {datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
            "🔧 Требуется проверка"
        )
        await self.send_message(text)

    @property
    def is_trading(self) -> bool:
        return self._is_trading
