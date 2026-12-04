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
    """Торговая сессия: будни 10:00-18:45 МСК"""
    moscow_tz = pytz.timezone("Europe/Moscow")
    now = datetime.now(moscow_tz)
    if now.weekday() >= 5:
        return False
    start = now.replace(hour=config.TRADING_START_HOUR, minute=0, second=0, microsecond=0)
    end = now.replace(hour=config.TRADING_END_HOUR, minute=config.TRADING_END_MINUTE, second=0, microsecond=0)
    return start <= now <= end


async def trading_loop(telegram_bot, risk_manager, api_client, strategy):
    """Основной торговый цикл"""
    logger.info("🚀 Торговый цикл запущен")
    
    # Получаем ID счёта
    try:
        accounts = api_client.get_accounts()
        if not accounts:
            logger.error("❌ Не найдено счетов")
            return
        account_id = accounts[0]["id"]
        logger.info(f"💼 Используется счёт: {account_id}")
    except Exception as e:
        logger.error(f"❌ Ошибка получения счетов: {e}")
        return
    
    while True:
        try:
            if is_trading_hours() and telegram_bot.is_trading:
                logger.info("📈 Анализ рынка...")
                
                # Для каждого инструмента из конфигурации
                for ticker, figi in config.TICKERS.items():
                    try:
                        # Получаем свечи за последние 2 часа (120 свечей по 1 минуте)
                        now = datetime.utcnow()
                        from_time = now - timedelta(hours=2)
                        
                        candles = api_client.get_candles(figi, from_time, now, "CANDLE_INTERVAL_1MIN")
                        
                        if len(candles) < 30:
                            logger.warning(f"⚠️ Недостаточно данных для {ticker}: {len(candles)} свечей")
                            continue
                        
                        # Генерируем сигнал
                        signal = strategy.generate_signal(candles)
                        
                        if signal == "BUY":
                            logger.info(f"🎯 Сигнал BUY для {ticker}")
                            
                            # Проверяем риск-менеджмент
                            current_price = float(candles[-1]["close"]["units"]) + float(candles[-1]["close"]["nano"]) / 10**9
                            stop_loss_price = current_price * 0.98  # 2% стоп-лосс
                            
                            # Получаем баланс
                            portfolio = api_client.get_portfolio(account_id)
                            total_portfolio_value = float(portfolio.get("totalAmountShares", {}).get("units", 0))
                            
                            position_value = total_portfolio_value * (config.RISK_PER_TRADE_PERCENT / 100)
                            quantity = int(position_value / current_price)
                            
                            if quantity > 0 and risk_manager.can_open_position(total_portfolio_value, position_value):
                                # Выставляем заявку
                                order = api_client.post_order(account_id, figi, quantity, "BUY")
                                order_id = order.get("orderId", "unknown")
                                
                                risk_manager.add_position(order_id)
                                logger.info(f"✅ Заявка BUY отправлена: {quantity} лотов {ticker} по {current_price:.2f}")
                                
                                await telegram_bot.send_message(
                                    f"🎯 Открыта позиция {ticker}\n"
                                    f"Количество: {quantity} лотов\n"
                                    f"Цена: {current_price:.2f} ₽\n"
                                    f"Stop Loss: {stop_loss_price:.2f} ₽"
                                )
                        
                        elif signal == "SELL":
                            logger.info(f"🎯 Сигнал SELL для {ticker}")
                            # Здесь можно добавить логику закрытия позиций
                            await telegram_bot.send_message(f"📉 Сигнал SELL для {ticker}")
                        
                    except Exception as e:
                        logger.error(f"❌ Ошибка обработки {ticker}: {e}")
                
                # Ждём 5 минут до следующего анализа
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
        config.TELEGRAM_BOT_TOKEN,
        config.TELEGRAM_CHAT_ID,
        risk_manager,
        None,
    )

    # Инициализация API клиента
    api_client = TinkoffAPI(config.TINKOFF_TOKEN, config.USE_SANDBOX)
    
    # Инициализация стратегии
    strategy = MovingAverageStrategy(fast_period=10, slow_period=30)

    await telegram_bot.send_message(
        f"🤖 Бот запущен\nРежим: {'ПЕСОЧНИЦА' if config.USE_SANDBOX else 'РЕАЛЬНЫЙ'}\n"
        f"Стратегия: Moving Average (10/30)\n"
        f"Инструменты: {', '.join(config.TICKERS.keys())}\n\n"
        "Напишите /start_trade чтобы включить торговлю, /status для отчёта."
    )

    # Параллельно: слушаем Telegram + торговый цикл
    await asyncio.gather(
        telegram_bot.dp.start_polling(telegram_bot.bot),
        trading_loop(telegram_bot, risk_manager, api_client, strategy),
    )


if __name__ == "__main__":
    asyncio.run(main())
