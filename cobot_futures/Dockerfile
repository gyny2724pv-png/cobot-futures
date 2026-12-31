FROM python:3.13-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 COBOT_HA=1
WORKDIR /app
RUN pip install --no-cache-dir websocket-client==1.8.0
COPY market_context.py quality.py tct.py comparison.py research.py wyckoff.py exits.py context15.py paper.py experiment.py bot.py chart.py scanner.py review.py taps.py live.py index.html ./
CMD ["python", "bot.py"]
