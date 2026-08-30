FROM python:3.12-slim

WORKDIR /service

# pymysql is a pure-Python MySQL driver, so no build toolchain / libmysqlclient
# is needed here -- keeps this image small and the build fast.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

EXPOSE 9000
CMD ["python", "-m", "app.server"]
