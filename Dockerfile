FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data
WORKDIR /app
# Reads the words in screenshots here, so that personal ones can be painted over before a picture goes online.
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
# The small model that finds memories by meaning, from its official page. Pinned, and refused if a single byte is different. Apache 2.0.
ADD --checksum=sha256:759c3cd2b7fe7e93933ad23c4c9181b7396442a2ed746ec7c1d46192c469c46e https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/onnx/model.onnx /opt/meaning/model.onnx
ADD --checksum=sha256:da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0 https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/751bff37182d3f1213fa05d7196b954e230abad9/tokenizer.json /opt/meaning/tokenizer.json
# Which language something is in: a table cut down from py3langid (BSD 3-Clause), pinned the same way. The package itself isn't kept, only the table.
COPY captain/languages.py requirements-language.txt /tmp/language/
RUN pip install --no-cache-dir --quiet numpy && pip install --no-cache-dir --quiet --no-deps --require-hashes --target /tmp/language/from -r /tmp/language/requirements-language.txt \
 && PYTHONPATH=/tmp/language/from python /tmp/language/languages.py /opt/language && rm -rf /tmp/language
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY captain/ ./captain/
VOLUME /data
CMD ["python", "-m", "captain"]
