#!/bin/sh
# Disposable local development database. No public listener.
set -eu
: "${ORACLE_PASSWORD:?Set an app password}"
: "${ORACLE_ADMIN_PASSWORD:?Set a separate administrator password}"
export APP_USER=nila APP_USER_PASSWORD="$ORACLE_PASSWORD" ORACLE_PASSWORD="$ORACLE_ADMIN_PASSWORD"
docker run -d --name nila-oracle -p 127.0.0.1:1521:1521 \
  -e ORACLE_PASSWORD -e APP_USER -e APP_USER_PASSWORD \
  -v nila-data:/opt/oracle/oradata gvenzl/oracle-free:23-slim-faststart
