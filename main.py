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

_current_account_id = None
_api_client = None


def get_account_id():
    return _current_account_id


def is_trading_hours() -> bool:
    now = datetime.now(pytz.timezone("Europe/Moscow"))
    if now.weekday() >= 5:
        return False
    start = now.replace(hour=config.TRADING_START_HOUR, minute=0, second=0, microsecond=0)
    end = now.replace(hour=config.TRADING_END_HOUR, minute=config.TRADING_END_MINUTE, second=0, microsecond=0)
    return start <= now <= end


async def ensure_account(api_client, telegram_bot) -> str:
    global _current_account_id, _api_client

    accounts = api_client.get_accounts()

    if not accounts:
        if not api_client.use_sandbox:
            raise RuntimeError("Нет счетов, а песочница выключена")
        logger.info("📝 Счетов нет — создаём счёт песочницы...")
        account_id = api_client.open_sandbox_account()
        logger.info(f"✅ Счёт создан: {account_id}")
        api_client.sandbox_pay_in(account_id, units=1000)
        logger.info("✅ Счёт пополнен")
    else:
        account_id = accounts[0]["id"]
        logger.info(f"💼 Найден счёт: {account_id}")

        if api_client.use_sandbox:
            try:
                pf = api_client.get_portfolio(account_id)
                cash = pf.get("cash", 0)
                logger.info(f"💰 Баланс (cash): {cash:.2f} ₽")
                if cash < 100:
                    logger.info(f"💸 Баланс низкий ({cash:.2f} ₽), пополняем...")
                    api_client.sandbox_pay_in(account_id, units=1000)
            except Exception as e:
                logger.warning(f"⚠️ Не удалось проверить баланс: {e}")

    _current_account_id = account_id
    _api_client = api_client
    return account_id


async def check_and_close_positions(api_client, account_id, telegram_bot, risk_manager, strategy):
    """Проверяет открытые позиции и закрывает по SELL-сигналу или stop-loss"""
    try:
        positions = api_client.get_positions(account_id)
        logger.info(f"📋 Проверка позиций: найдено {len(positions)}")

        if not positions:
            return

        for pos in positions:
            pos_uid = pos.get("instrumentUid", "")
            pos_quantity = int(pos.get("quantity", 0))
            avg_price = pos.get("averagePrice", 0.0)
            pos_figi = pos.get("figi", "")

            logger.info(f"  📦 Позиция: UID={pos_uid}, FIGI={pos_figi}, qty={pos_quantity}, avg={avg_price:.2f}")

            if pos_quantity <= 0:
                continue

            # Находим тикер по FIGI
            ticker = None
            for t, f in config.TICKERS.items():
                if f == pos_figi:
                    ticker = t
                    break
            
            if not ticker:
                logger.warning(f"  ⚠️ Не найден тикер для FIGI: {pos_figi}")
                continue

            # Получаем текущую цену
            now = datetime.utcnow()
            candles = api_client.get_candles(pos_figi, now - timedelta(hours=2), now, "CANDLE_INTERVAL_1_MIN")

            if not candles:
                logger.warning(f"  ⚠️ Нет свечей для {ticker}")
                continue

            current_price = float(candles[-1]["close"]["units"]) + float(candles[-1]["close"]["nano"]) / 10**9

            # Stop-loss: 2% от цены покупки
            stop_loss_price = avg_price * 0.98

            if current_price <= stop_loss_price:
                logger.info(f"  🛑 Stop-loss для {ticker}: текущая {current_price:.2f} <= {stop_loss_price:.2f}")
                
                api_client.post_order(account_id, pos_figi, pos_quantity, "SELL", price=current_price)
                risk_manager.remove_position(pos_uid)

                pnl = (current_price - avg_price) * pos_quantity
                risk_manager.update_daily_pnl(pnl)

                logger.info(f"  ✅ Закрыта позиция {ticker}: {pos_quantity} лотов @ {current_price:.2f} ₽, P&L: {pnl:+.2f} ₽")

                await telegram_bot.send_message(
                    f"🛑 Stop-loss {ticker}\n"
                    f"Продано {pos_quantity} лотов @ {current_price:.2f} ₽\n"
                    f"P&L: {pnl:+.2f} ₽"
                )
                continue

            # SELL-сигнал от стратегии
            signal = strategy.generate_signal(candles)
            if signal == "SELL":
                logger.info(f"  📉 SELL-сигнал для {ticker}")
                
                api_client.post_order(account_id, pos_figi, pos_quantity, "SELL", price=current_price)
                risk_manager.remove_position(pos_uid)

                pnl = (current_price - avg_price) * pos_quantity
                risk_manager.update_daily_pnl(pnl)

                logger.info(f"  ✅ Закрыта позиция {ticker}: {pos_quantity} лотов @ {current_price:.2f} ₽, P&L: {pnl:+.2f} ₽")

                await telegram_bot.send_message(
                    f"📉 SELL {ticker}\n"
                    f"Продано {pos_quantity} лотов @ {current_price:.2f} ₽\n"
                    f"P&L: {pnl:+.2f} ₽"
                )

    except Exception as e:
        logger.error(f"❌ Ошибка проверки позиций: {e}", exc_info=True)


async def trading_loop(telegram_bot, risk_manager, api_client, strategy):
    logger.info("🚀 Торговый цикл запущен")

    try:
        account_id = await ensure_account(api_client, telegram_bot)
        logger.info(f"💼 Работаем со счётом: {account_id}")
    except Exception as e:
        logger.error(f"❌ Ошибка получения счёта: {e}")
        await telegram_bot.send_message(f"⚠️ Не удалось получить счёт: {e}")
        return

    while True:
        try:
            if is_trading_hours() and telegram_bot.is_trading:
                logger.info("📈 Анализ рынка...")

                # СНАЧАЛА проверяем и закрываем позиции
                await check_and_close_positions(api_client, account_id, telegram_bot, risk_manager, strategy)

                # ЗАТЕМ анализируем рынок для новых покупок
                for ticker, figi in config.TICKERS.items():
                    try:
                        now = datetime.utcnow()
                        from_time = now - timedelta(hours=2)

                        candles = api_client.get_candles(figi, from_time, now, "CANDLE_INTERVAL_1_MIN")

                        if len(candles) < 30:
                            logger.warning(f"⚠️ Недостаточно данных для {ticker}: {len(candles)} свечей")
                            continue

                        signal = strategy.generate_signal(candles)

                        if signal == "BUY":
                            logger.info(f"🎯 Сигнал BUY для {ticker}")

                            last_candle = candles[-1]
                            current_price = float(last_candle["close"]["units"]) + float(last_candle["close"]["nano"]) / 10**9
                            stop_loss_price = current_price * 0.98

                            portfolio = api_client.get_portfolio(account_id)
                            total_value = portfolio.get("total", 0)

                            position_value = total_value * (config.RISK_PER_TRADE_PERCENT / 100)
                            quantity = int(position_value / current_price)

                            if quantity > 0 and risk_manager.can_open_position(total_value, position_value):
                                order = api_client.post_order(account_id, figi, quantity, "BUY", price=current_price)
                                order_id = order.get("orderId", "unknown")

                                risk_manager.add_position(order_id)
                                logger.info(f"✅ Заявка BUY отправлена: {quantity} лотов {ticker} по {current_price:.2f} ₽")

                                await telegram_bot.send_message(
                                    f"🎯 Открыта позиция {ticker}\n"
                                    f"Количество: {quantity} лотов\n"
                                    f"Цена: {current_price:.2f} ₽\n"
                                    f"Stop Loss: {stop_loss_price:.2f} ₽\n"
                                    f"Order ID: {order_id}"
                                )

                    except Exception as e:
                        logger.error(f"❌ Ошибка обработки {ticker}: {e}")

                await asyncio.sleep(300)
            else:
                if not is_trading_hours():
                    logger.debug("🌙 Вне торговой сессии, ожидание...")
                await asyncio.sleep(60)

        except Exception as e:
            logger.error(f"❌ Ошибка в торговом цикле: {e}", exc_info=True)
            await telegram_bot.send_message(f"⚠️ Ошибка в торговом цикле: {e}")
            await asyncio.sleep(30)


async def main():
    logger.info("=" * 50)
    logger.info("🚀 Запуск торгового бота")
    logger.info(f"Режим: {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛЬНЫЙ'}")
    logger.info("=" * 50)

    if not config.TELEGRAM_BOT_TOKEN or not config.TELEGRAM_CHAT_ID:
        logger.error("❌ Не указаны TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID")
        return

    if not config.TINKOFF_TOKEN:
        logger.error("❌ Не указан TINKOFF_TOKEN")
        return

    risk_manager = RiskManager(config)
    api_client = TinkoffAPI(config.TINKOFF_TOKEN, config.USE_SANDBOX)

    telegram_bot = TelegramBot(
        config.TELEGRAM_BOT_TOKEN,
        config.TELEGRAM_CHAT_ID,
        risk_manager,
        api_client=api_client,
        account_id_getter=get_account_id,
    )

    strategy = MovingAverageStrategy(fast_period=10, slow_period=30)

    await telegram_bot.send_message(
        f"🤖 Бот запущен\n"
        f"Режим: {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛЬНЫЙ'}\n"
        f"Стратегия: Moving Average (10/30)\n"
        f"Инструменты: {', '.join(config.TICKERS.keys())}\n\n"
        "Напишите /start_trade чтобы включить торговлю, /status для отчёта."
    )

    try:
        await asyncio.gather(
            telegram_bot.dp.start_polling(telegram_bot.bot),
            trading_loop(telegram_bot, risk_manager, api_client, strategy),
        )
    except Exception as e:
        logger.error(f"❌ Критическая ошибка: {e}", exc_info=True)
    finally:
        logger.info("🛑 Бот остановлен")


if __name__ == "__main__":
    asyncio.run(main())
