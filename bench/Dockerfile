# SPDX-License-Identifier: Apache-2.0
# Image used by bench/startup.py only: what a Docker container action would ship.
FROM python:3.13-slim
COPY dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl && rm /tmp/*.whl
WORKDIR /repo
ENTRYPOINT ["actionshelf"]
