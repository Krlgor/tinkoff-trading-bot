FROM python:3.10-slim

# SSL-сертификаты + git для клонирования SDK
RUN apt-get update && apt-get install -y ca-certificates git && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .

# Устанавливаем SDK Т-Банка без зависимостей, затем вручную нужные пакеты
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir --no-deps git+https://github.com/Tinkoff/invest-python.git && \
    pip install --no-cache-dir grpcio protobuf cachetools deprecation python-dateutil aiogram pytz python-dotenv requests

COPY . .

CMD ["python", "main.py"]
