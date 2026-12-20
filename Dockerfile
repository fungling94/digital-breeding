# 數位育種預測流程：Google Cloud Run Job 容器
# 從 Supabase 讀資料 → s2–s7 → PDF 報告 → 寫回 Supabase（進入點 src/cloud/run_pipeline.py）
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends fonts-wqy-zenhei libgomp1 curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements-cloud.txt .
RUN pip install --no-cache-dir -r requirements-cloud.txt

# 已知基因 B73 v5 座標表（第三方整理自 MaizeGDB），GWAS 候選區段標註鄰近基因用
RUN mkdir -p /app/ref && curl -fsSL -o /app/ref/key_gene_B73v5.csv \
    https://raw.githubusercontent.com/ntducphd/vnua_stochastic_equations_crop_breeding/main/genome/results/tables/key_gene_B73v5.csv \
 || echo "known-gene table not downloaded; GWAS will run without gene labels"

COPY src/ /app/src/
ENV PYTHONUNBUFFERED=1 MPLCONFIGDIR=/tmp/mpl KNOWN_GENES=/app/ref/key_gene_B73v5.csv
CMD ["python3", "/app/src/cloud/run_pipeline.py"]
