# A support node in a box:  docker build -t aps . && docker run -p 8765:8765 -v aps:/data aps
FROM python:3.13-slim
WORKDIR /app
COPY . .
RUN pip install --no-cache-dir ".[ddg]"
ENV APS_HOME=/data
VOLUME /data
EXPOSE 8765
ENTRYPOINT ["agentic-p2p-search"]
CMD ["node", "--upstream", "ddg", "--free", "--data", "/data/node.json"]
