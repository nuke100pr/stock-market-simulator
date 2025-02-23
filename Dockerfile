FROM python:3.12-slim AS native
RUN apt-get update && apt-get install -y --no-install-recommends g++ make
WORKDIR /src
COPY native native
COPY Makefile .
RUN make all

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home nila && mkdir /store && chown nila /store
COPY --from=native /src/build build
COPY *.py .
COPY db db
COPY data data
COPY web web
ENV MARKET_DB=/store/market.db PYTHONDONTWRITEBYTECODE=1
USER nila
EXPOSE 8000
CMD ["python3","-m","uvicorn","app:app","--host","0.0.0.0","--port","8000","--no-proxy-headers"]
