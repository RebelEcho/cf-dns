FROM python:3.13-alpine3.22
LABEL maintainer="Your Name <9385966@gmail.com>"

RUN apk update && apk add --no-cache \
    curl \
    bash \
    tzdata \
    && rm -rf /var/cache/apk/*

# 设置工作目录和文件复制
WORKDIR /app
COPY IP.txt /app/IP.txt
COPY ip_updater.py /app/ip_updater.py

# 设置时区（可选，改成你需要的时区，比如 Asia/Shanghai）
ENV TZ=Asia/Shanghai

# 安装 Python requests 库
RUN pip install --no-cache-dir requests

# 添加 cron 任务：每天 0 点执行 ip_updater.py
RUN echo "0 0 * * * python3 /app/ip_updater.py >> /app/logs/cf-dns.log 2>&1" > /etc/crontabs/root && \
    chmod +x /app/ip_updater.py

CMD ["busybox", "crond", "-f", "-l", "2"]