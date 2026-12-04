import asyncio
import logging
import pytz
from datetime import datetime, timedelta

import config
from risk_manager import RiskManager
from telegram_bot import TelegramBot
from tinkoff_api import TinkoffAPI
from strategy import MovingAverageStrategy

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def is_trading_hours() -> bool:
    moscow_tz = pytz.timezone("Europe/Moscow")
    now = datetime.now(moscow_tz)
    if now.weekday() >= 5:
        return False
    start = now.replace(hour=config.TRADING_START_HOUR, minute=0, second=0, microsecond=0)
    end = now.replace(hour=config.TRADING_END_HOUR, minute=config.TRADING_END_MINUTE, second=0, microsecond=0)
    return start <= now <= end


def ensure_account(api_client) -> str:
    """Возвращает ID счёта. В песочнице — создаёт и пополняет, если счетов нет."""
    accounts = api_client.get_accounts()
    if accounts:
        return accounts[0]["id"]

    if api_client.use_sandbox:
        logger.info("📝 Счетов нет — создаём счёт песочницы...")
        account_id = api_client.open_sandbox_account()
        logger.info(f"✅ Создан счёт песочницы: {account_id}")
        logger.info("💰 Пополняем счёт на 1 000 000 ₽...")
        api_client.sandbox_pay_in(account_id, units=1000000)
        logger.info("✅ Счёт пополнен")
        return account_id

    raise RuntimeError("Нет счетов, а песочница выключена")


async def trading_loop(telegram_bot, risk_manager, api_client, strategy):
    logger.info("🚀 Торговый цикл запущен")
    try:
        account_id = ensure_account(api_client)
        logger.info(f"💼 Работаем со счётом: {account_id}")
    except Exception as e:
        logger.error(f"❌ Ошибка получения счёта: {e}")
        await telegram_bot.send_message(f"⚠️ Не удалось получить счёт: {e}")
        return

    while True:
        try:
            if is_trading_hours() and telegram_bot.is_trading:
                logger.info("📈 Анализ рынка...")
                for ticker, figi in config.TICKERS.items():
                    try:
                        now = datetime.utcnow()
                        candles = api_client.get_candles(
                            figi, now - timedelta(hours=2), now, "CANDLE_INTERVAL_1MIN"
                        )
                        if len(candles) < 30:
                            logger.warning(f"⚠️ Мало данных для {ticker}: {len(candles)}")
                            continue

                        signal = strategy.generate_signal(candles)
                        if signal == "BUY":
                            current_price = float(candles[-1]["close"]["units"]) + float(
                                candles[-1]["close"]["nano"]
                            ) / 10**9
                            stop_loss_price = current_price * 0.98

                            portfolio = api_client.get_portfolio(account_id)
                            total_value = float(portfolio.get("totalAmountShares", {}).get("units", 0))
                            position_value = total_value * (config.RISK_PER_TRADE_PERCENT / 100)
                            quantity = int(position_value / current_price)

                            if quantity > 0 and risk_manager.can_open_position(total_value, position_value):
                                order = api_client.post_order(account_id, figi, quantity, "BUY")
                                order_id = order.get("orderId", "unknown")
                                risk_manager.add_position(order_id)
                                logger.info(f"✅ BUY {ticker}: {quantity} лотов по {current_price:.2f}")
                                await telegram_bot.send_message(
                                    f"🎯 Открыта позиция {ticker}\n"
                                    f"Кол-во: {quantity} лотов\n"
                                    f"Цена: {current_price:.2f} ₽\n"
                                    f"Stop Loss: {stop_loss_price:.2f} ₽"
                                )
                        elif signal == "SELL":
                            logger.info(f"🎯 Сигнал SELL для {ticker}")
                            await telegram_bot.send_message(f"📉 Сигнал SELL для {ticker}")
                    except Exception as e:
                        logger.error(f"❌ Ошибка обработки {ticker}: {e}")
                await asyncio.sleep(300)
            else:
                await asyncio.sleep(60)
        except Exception as e:
            logger.error(f"❌ Ошибка в торговом цикле: {e}", exc_info=True)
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
        config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID, risk_manager, None
    )
    api_client = TinkoffAPI(config.TINKOFF_TOKEN, config.USE_SANDBOX)
    strategy = MovingAverageStrategy(fast_period=10, slow_period=30)

    await telegram_bot.send_message(
        f"🤖 Бот запущен\nРежим: {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛЬНЫЙ'}\n"
        f"Стратегия: Moving Average (10/30)\n"
        f"Инструменты: {', '.join(config.TICKERS.keys())}\n\n"
        "Напишите /start_trade чтобы включить торговлю, /status для отчёта."
    )

    await asyncio.gather(
        telegram_bot.dp.start_polling(telegram_bot.bot),
        trading_loop(telegram_bot, risk_manager, api_client, strategy),
    )


if __name__ == "__main__":
    asyncio.run(main())
