import logging
from typing import List, Dict, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class MovingAverageStrategy:
    """Стратегия на основе пересечения скользящих средних"""
    
    def __init__(self, fast_period: int = 10, slow_period: int = 30):
        self.fast_period = fast_period
        self.slow_period = slow_period
    
    def calculate_ma(self, prices: List[float], period: int) -> Optional[float]:
        """Рассчитывает скользящую среднюю"""
        if len(prices) < period:
            return None
        return sum(prices[-period:]) / period
    
    def generate_signal(self, candles: List[Dict]) -> Optional[str]:
        """Генерирует торговый сигнал на основе свечей
        
        Возвращает: "BUY", "SELL" или None
        """
        if len(candles) < self.slow_period:
            return None
        
        # Извлекаем цены закрытия
        closes = [float(candle["close"]["units"]) + float(candle["close"]["nano"]) / 10**9 
                  for candle in candles]
        
        # Рассчитываем MA
        fast_ma = self.calculate_ma(closes, self.fast_period)
        slow_ma = self.calculate_ma(closes, self.slow_period)
        
        if fast_ma is None or slow_ma is None:
            return None
        
        # Сигнал на покупку: быстрая MA пересекает медленную снизу вверх
        if fast_ma > slow_ma:
            # Проверяем предыдущее значение
            prev_closes = closes[:-1]
            if len(prev_closes) >= self.slow_period:
                prev_fast_ma = self.calculate_ma(prev_closes, self.fast_period)
                prev_slow_ma = self.calculate_ma(prev_closes, self.slow_period)
                
                if prev_fast_ma and prev_slow_ma and prev_fast_ma <= prev_slow_ma:
                    logger.info(f"📈 Сигнал BUY: Fast MA {fast_ma:.2f} > Slow MA {slow_ma:.2f}")
                    return "BUY"
        
        # Сигнал на продажу: быстрая MA пересекает медленную сверху вниз
        elif fast_ma < slow_ma:
            prev_closes = closes[:-1]
            if len(prev_closes) >= self.slow_period:
                prev_fast_ma = self.calculate_ma(prev_closes, self.fast_period)
                prev_slow_ma = self.calculate_ma(prev_closes, self.slow_period)
                
                if prev_fast_ma and prev_slow_ma and prev_fast_ma >= prev_slow_ma:
                    logger.info(f"📉 Сигнал SELL: Fast MA {fast_ma:.2f} < Slow MA {slow_ma:.2f}")
                    return "SELL"
        
        return None


class RSIStrategy:
    """Стратегия на основе RSI (Relative Strength Index)"""
    
    def __init__(self, period: int = 14, oversold: float = 30.0, overbought: float = 70.0):
        self.period = period
        self.oversold = oversold
        self.overbought = overbought
    
    def calculate_rsi(self, prices: List[float]) -> Optional[float]:
        """Рассчитывает RSI"""
        if len(prices) < self.period + 1:
            return None
        
        # Вычисляем изменения цен
        deltas = [prices[i] - prices[i-1] for i in range(1, len(prices))]
        
        # Разделяем на gains и losses
        gains = [delta if delta > 0 else 0 for delta in deltas]
        losses = [-delta if delta < 0 else 0 for delta in deltas]
        
        # Средние значения за период
        avg_gain = sum(gains[-self.period:]) / self.period
        avg_loss = sum(losses[-self.period:]) / self.period
        
        if avg_loss == 0:
            return 100.0
        
        rs = avg_gain / avg_loss
        rsi = 100 - (100 / (1 + rs))
        
        return rsi
    
    def generate_signal(self, candles: List[Dict]) -> Optional[str]:
        """Генерирует торговый сигнал на основе RSI"""
        if len(candles) < self.period + 1:
            return None
        
        # Извлекаем цены закрытия
        closes = [float(candle["close"]["units"]) + float(candle["close"]["nano"]) / 10**9 
                  for candle in candles]
        
        rsi = self.calculate_rsi(closes)
        
        if rsi is None:
            return None
        
        # Сигнал на покупку: RSI ниже уровня перепроданности
        if rsi < self.oversold:
            logger.info(f"📈 Сигнал BUY: RSI {rsi:.2f} < {self.oversold}")
            return "BUY"
        
        # Сигнал на продажу: RSI выше уровня перекупленности
        elif rsi > self.overbought:
            logger.info(f"📉 Сигнал SELL: RSI {rsi:.2f} > {self.overbought}")
            return "SELL"
        
        return None
