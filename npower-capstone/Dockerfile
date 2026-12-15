FROM public.ecr.aws/docker/library/python:3.12-slim

ARG SERVICE
WORKDIR /app

COPY ${SERVICE}/requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt gunicorn

COPY ${SERVICE}/ ./

RUN useradd --system --uid 10001 --no-create-home app
USER 10001

EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "app:app"]
