import asyncio
import logging
import pytz
from datetime import datetime

import config
from risk_manager import RiskManager
from telegram_bot import TelegramBot

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def is_trading_hours() -> bool:
    """Торговая сессия: будни 10:00-18:45 МСК"""
    moscow_tz = pytz.timezone("Europe/Moscow")
    now = datetime.now(moscow_tz)
    if now.weekday() >= 5:
        return False
    start = now.replace(hour=config.TRADING_START_HOUR, minute=0, second=0, microsecond=0)
    end = now.replace(hour=config.TRADING_END_HOUR, minute=config.TRADING_END_MINUTE, second=0, microsecond=0)
    return start <= now <= end


async def trading_loop(telegram_bot, risk_manager):
    """Фоновый цикл. Логика сделок пока заглушка."""
    while True:
        try:
            if is_trading_hours() and telegram_bot.is_trading:
                logger.info("📈 Торговая сессия активна (стратегия-заглушка, реальные сделки не открываются)")
            await asyncio.sleep(60)
        except Exception as e:
            logger.error(f"Ошибка в торговом цикле: {e}", exc_info=True)
            await telegram_bot.send_message(f"⚠️ Ошибка: {e}")
            await asyncio.sleep(30)


async def main():
    logger.info("=" * 50)
    logger.info("🚀 Запуск торгового бота")
    logger.info(f"Режим: {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛЬНЫЙ'}")
    logger.info("=" * 50)

    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        logger.error("❌ Не указаны TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID")
        return

    risk_manager = RiskManager(config)
    telegram_bot = TelegramBot(
        config.TELEGRAM_BOT_TOKEN,
        config.TELEGRAM_CHAT_ID,
        risk_manager,
        None,
    )

    await telegram_bot.send_message(
        f"🤖 Бот запущен\nРежим: {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛЬНЫЙ'}\n"
        f"Инструменты: {', '.join(config.TICKERS.keys())}\n\n"
        "Напишите /start_trade чтобы включить торговлю, /status для отчёта."
    )

    # Параллельно: слушаем Telegram + торговый цикл
    await asyncio.gather(
        telegram_bot.dp.start_polling(telegram_bot.bot),
        trading_loop(telegram_bot, risk_manager),
    )


if __name__ == "__main__":
    asyncio.run(main())
