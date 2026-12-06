import os
from dotenv import load_dotenv

load_dotenv()

# Т-Инвестиции
TINKOFF_TOKEN = os.getenv("TINKOFF_TOKEN", "")
USE_SANDBOX = os.getenv("USE_SANDBOX", "True").lower() == "true"

# Telegram
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Риск-менеджмент
MAX_DAILY_LOSS_PERCENT = float(os.getenv("MAX_DAILY_LOSS_PERCENT", "3.0"))
MAX_POSITION_SIZE_PERCENT = float(os.getenv("MAX_POSITION_SIZE_PERCENT", "10.0"))
MAX_OPEN_POSITIONS = int(os.getenv("MAX_OPEN_POSITIONS", "2"))
RISK_PER_TRADE_PERCENT = float(os.getenv("RISK_PER_TRADE_PERCENT", "2.0"))

# Торговые инструменты (FIGI) - начнем с ликвидных
TICKERS = {
    "SBER": "BBG004730N88",
    "GAZP": "BBG004730RP0",
    "LKOH": "BBG004731032",
    "VTBR": "BBG004730J55",
    "ROSN": "BBG004730L18",
    "MGNT": "BBG004730N29",
    "NVTK": "BBG004730T29",
    "YNDX": "BBG004730W88",
}

# Торговая сессия (МСК)
TRADING_START_HOUR = 10
TRADING_END_HOUR = 18
TRADING_END_MINUTE = 45
