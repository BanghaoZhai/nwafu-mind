FROM python@sha256:7032841967d07aa3353905945dc186901c89b6b319c61425f4439f677a4a8a34

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -i https://pypi.tuna.tsinghua.edu.cn/simple -r /app/requirements.txt \
    && groupadd -g 1000 appuser \
    && useradd -u 1000 -g 1000 -s /usr/sbin/nologin -M appuser

COPY --chown=1000:1000 app.py /app/app.py
COPY --chown=1000:1000 static /app/static

USER 1000:1000
EXPOSE 8002

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8002", "--proxy-headers", "--forwarded-allow-ips=172.16.0.0/12"]
