FROM python:3.11-slim

WORKDIR /app

# 必要なパッケージのインストール（nsenter, iptables）
RUN apt-get update && apt-get install -y \
    util-linux \
    iptables \
    && rm -rf /var/lib/apt/lists/*

# Pythonパッケージのインストール
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# アプリケーションファイルのコピー
COPY . .

# ポート公開
EXPOSE 8080

# アプリケーション起動
CMD ["python", "app.py"]
