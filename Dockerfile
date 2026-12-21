FROM python:3.13-slim
WORKDIR /app
COPY scheduling.py agent.py server.py model.json index.html chat.html ./
ENV DB=/data/relay.db
RUN mkdir /data
CMD ["python","-u","server.py"]
