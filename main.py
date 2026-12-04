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
    now = datetime.now(pytz.timezone("Europe/Moscow"))
    if now.weekday() >= 5:
        return False
    start = now.replace(hour=config.TRADING_START_HOUR, minute=0, second=0, microsecond=0)
    end = now.replace(hour=config.TRADING_END_HOUR, minute=config.TRADING_END_MINUTE, second=0, microsecond=0)
    return start <= now <= end


async def ensure_account(api_client, telegram_bot) -> str:
    """Возвращает ID счёта и гарантирует баланс >= 1000 ₽ в песочнице."""
    accounts = api_client.get_accounts()

    if not accounts:
        if not api_client.use_sandbox:
            raise RuntimeError("Нет счетов (режим не песочница)")
        logger.info("📝 Счетов нет — создаём счёт песочницы...")
        account_id = api_client.open_sandbox_account()
        logger.info(f"✅ Создан счёт: {account_id}")
    else:
        account_id = accounts[0]["id"]
        logger.info(f"💼 Найден счёт: {account_id}")

    # Проверка и пополнение баланса
    if api_client.use_sandbox:
        pf = api_client.get_sandbox_portfolio(account_id)
        balance = pf["cash"]
        logger.info(f"💰 Баланс (cash): {balance:.2f} ₽")
        
        if balance < 100:
            logger.info("💸 Баланс низкий — пополняем на 1000 ₽...")
            try:
                api_client.sandbox_pay_in(account_id, units=1000)
                # Проверяем баланс после пополнения
                pf = api_client.get_sandbox_portfolio(account_id)
                balance = pf["cash"]
                logger.info(f"✅ Баланс после пополнения: {balance:.2f} ₽")
                await telegram_bot.send_message(f"💰 Счёт пополнён до {balance:.2f} ₽")
            except Exception as e:
                logger.error(f"❌ Ошибка пополнения: {e}")
                await telegram_bot.send_message(f"❌ Ошибка пополнения: {e}")

    return account_id


async def trading_loop(telegram_bot, risk_manager, api_client, strategy):
    logger.info("🚀 Торговый цикл запущен")
    try:
        account_id = await ensure_account(api_client, telegram_bot)
        logger.info(f"💼 Работаем со счётом: {account_id}")
    except Exception as e:
        logger.error(f"❌ Ошибка счёта: {e}")
        await telegram_bot.send_message(f"⚠️ Проблема со счётом: {e}")
        return

    while True:
        try:
            if is_trading_hours() and telegram_bot.is_trading:
                logger.info("📈 Анализ рынка...")
                for ticker, figi in config.TICKERS.items():
                    try:
                        now = datetime.utcnow()
                        candles = api_client.get_candles(figi, now - timedelta(hours=2), now)
                        if len(candles) < 30:
                            logger.warning(f"⚠️ Мало свечей {ticker}: {len(candles)}")
                            continue

                        signal = strategy.generate_signal(candles)
                        if signal == "BUY":
                            price = float(candles[-1]["close"]["units"]) + float(candles[-1]["close"]["nano"]) / 10**9
                            pf = api_client.get_sandbox_portfolio(account_id)
                            total = pf["total"]
                            pos_value = total * (config.RISK_PER_TRADE_PERCENT / 100)
                            qty = int(pos_value / price)
                            if qty > 0 and risk_manager.can_open_position(total, pos_value):
                                order = api_client.post_order(account_id, figi, qty, "BUY")
                                risk_manager.add_position(order.get("orderId", "?"))
                                logger.info(f"✅ BUY {ticker}: {qty} лотов @ {price:.2f}")
                                await telegram_bot.send_message(
                                    f"🎯 BUY {ticker}\n{qty} лотов @ {price:.2f} ₽\n"
                                    f"SL: {price*0.98:.2f} ₽ | ID: {order.get('orderId')}"
                                )
                        elif signal == "SELL":
                            await telegram_bot.send_message(f"📉 SELL-сигнал: {ticker}")
                    except Exception as e:
                        logger.error(f"❌ {ticker}: {e}")
                await asyncio.sleep(300)
            else:
                await asyncio.sleep(60)
        except Exception as e:
            logger.error(f"❌ Цикл: {e}", exc_info=True)
            await asyncio.sleep(30)


async def main():
    logger.info(f"🚀 Старт. Режим: {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛЬНЫЙ'}")
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID and config.TINKOFF_TOKEN):
        logger.error("❌ Не хватает токенов в Variables Railway")
        return

    risk_manager = RiskManager(config)
    telegram_bot = TelegramBot(config.TELEGRAM_BOT_TOKEN, config.TELEGRAM_CHAT_ID, risk_manager, None)
    api_client = TinkoffAPI(config.TINKOFF_TOKEN, config.USE_SANDBOX)
    strategy = MovingAverageStrategy(fast_period=10, slow_period=30)

    await telegram_bot.send_message(
        f"🤖 Бот запущен | {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛ'}\n"
        f"MA(10/30) | {', '.join(config.TICKERS)}\n/start_trade | /status"
    )

    await asyncio.gather(
        telegram_bot.dp.start_polling(telegram_bot.bot),
        trading_loop(telegram_bot, risk_manager, api_client, strategy),
    )


if __name__ == "__main__":
    asyncio.run(main())
