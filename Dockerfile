FROM python:3.13-slim AS runtime
WORKDIR /app
ENV DB=/data/relay.db PYTHONDONTWRITEBYTECODE=1
RUN mkdir /data && chown 10001:10001 /data
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=4s --start-period=90s --retries=3 CMD ["python","-c","import os,urllib.request as u; u.urlopen('http://127.0.0.1:'+os.getenv('PORT','8080')+'/healthz',timeout=3).close()"]
CMD ["python","-u","server.py"]

FROM runtime AS encoder
COPY requirements-semantic.txt ./
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.16.0 && python -m pip install --no-cache-dir -r requirements-semantic.txt
ENV RELAY_ENCODER_PATH=/model HF_HUB_OFFLINE=1 HF_HOME=/tmp/hf TOKENIZERS_PARALLELISM=false
COPY semantic.py attempts.py queue_store.py addressing.py signals.py tms.py policies.py brands.json scheduling.py agent.py voice.py server.py model.json desk.css desk.js index.html chat.html ./
USER 10001:10001

FROM runtime AS lightweight
COPY semantic.py attempts.py queue_store.py addressing.py signals.py tms.py policies.py brands.json scheduling.py agent.py voice.py server.py model.json desk.css desk.js index.html chat.html ./
USER 10001:10001
