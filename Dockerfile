FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HENG_HOME=/data PORT=7341
WORKDIR /opt/hengpilot
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && useradd --create-home --uid 10001 pilot \
    && mkdir -p /data && chown pilot:pilot /data
COPY abilities.py app.py desk.py pilot.py index.html style.css ui.js LICENSE NANOBOT-LICENSE THIRD_PARTY_NOTICES.txt ./
USER pilot
EXPOSE 7341
CMD ["python","app.py"]
