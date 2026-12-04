import asyncio
import logging
import pytz
from datetime import datetime

from config import (
    TINKOFF_TOKEN,
    USE_SANDBOX,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    TICKERS,
    TRADING_START_HOUR,
    TRADING_END_HOUR,
    TRADING_END_MINUTE,
)
from risk_manager import RiskManager
from telegram_bot import TelegramBot

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def is_trading_hours() -> bool:
    """Проверяет, идет ли сейчас торговая сессия"""
    moscow_tz = pytz.timezone("Europe/Moscow")
    now = datetime.now(moscow_tz)

    # Только будни
    if now.weekday() >= 5:
        return False

    start = now.replace(
        hour=TRADING_START_HOUR, minute=0, second=0, microsecond=0
    )
    end = now.replace(
        hour=TRADING_END_HOUR, minute=TRADING_END_MINUTE, second=0, microsecond=0
    )

    return start <= now <= end


async def main():
    logger.info("=" * 50)
    logger.info("🚀 Запуск торгового бота")
    logger.info(f"Режим: {'ПЕСОЧНИЦА' if USE_SANDBOX else 'РЕАЛЬНЫЙ'}")
    logger.info("=" * 50)

    # Проверка конфигурации
    if not TINKOFF_TOKEN:
        logger.error("❌ Не указан TINKOFF_TOKEN")
        return
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        logger.error("❌ Не указаны Telegram настройки")
        return

    # Инициализация компонентов
    config = __import__("config")
    risk_manager = RiskManager(config)
    telegram_bot = TelegramBot(
        TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, risk_manager, None
    )

    # Отправка стартового сообщения
    await telegram_bot.send_message(
        f"🤖 Бот запущен\n"
        f"Режим: {'ПЕСОЧНИЦА' if USE_SANDBOX else 'РЕАЛЬНЫЙ'}\n"
        f"Инструменты: {', '.join(TICKERS.keys())}"
    )

    # Основной цикл
    logger.info("⏳ Запуск основного цикла...")

    while True:
        try:
            if is_trading_hours():
                if telegram_bot.is_trading:
                    # Здесь будет основная логика торговли
                    # Пока просто логируем
                    logger.info("📈 Торговая сессия активна")
                else:
                    logger.info("⏸️ Торговля остановлена пользователем")
            else:
                logger.info("🌙 Вне торговой сессии, ожидание...")

            # Проверка каждые 60 секунд
            await asyncio.sleep(60)

        except Exception as e:
            logger.error(f"Ошибка в основном цикле: {e}", exc_info=True)
            await telegram_bot.send_message(f"⚠️ Ошибка: {e}")
            await asyncio.sleep(30)


if __name__ == "__main__":
    asyncio.run(main())
