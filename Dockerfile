FROM python:3.13-slim
WORKDIR /app
COPY semantic.py attempts.py queue_store.py addressing.py signals.py tms.py policies.py brands.json scheduling.py agent.py server.py model.json desk.css desk.js index.html chat.html ./
ENV DB=/data/relay.db
RUN mkdir /data && chown 10001:10001 /data
EXPOSE 8080
USER 10001:10001
CMD ["python","-u","server.py"]
