#!/bin/sh
# 數位育種預測流程原型：一鍵重跑
# 需要：python3、numpy、pandas、scipy、scikit-learn、lightgbm、matplotlib
# RAW：公開資料目錄（見 README.md 的下載說明）
set -e
RAW=${RAW:-/home/user/data/raw}
VCF=${VCF:-/home/user/data/cyverse/inbreds_437k.vcf}
KEY=${KEY:-/home/user/data/cyverse/key_inbreds_G2F_2014-2023.txt}
KG=${KG:-/home/user/data/ref/key_gene_B73v5.csv}
mkdir -p out/figs out_hd/figs
python3 -I src/s1_ingest.py "$RAW" out            # 1 入庫
python3 -I src/s2_qc.py out                        # 2 品管 + BLUE
python3 -I src/s1b_vcf_ingest.py "$VCF" "$KEY" out # 1b 高密度基因型
for f in breeding.db blue.csv env_means.csv env_covariates.csv pheno_clean.csv qc_report.json env_h2.csv \
         hd_hybrids_full_X.npy hd_hybrids_full_ids.csv hd_markers_full.csv hd_parents.npz parent_to_vcf_sample.csv; do
  ln -sf ../out/$f out_hd/$f; done
ln -sf ../out/hd_hybrids_pruned.npz out_hd/genotypes.npz
KNOWN_GENES="$KG" python3 -I src/s3_gwas.py out_hd # 3 GWAS
python3 -I src/s4_gp.py out_hd                     # 4 基因組預測 + CV
python3 -I src/s5_gxe.py out_hd                    # 5 G×E + 輔助性狀
python3 -I src/s6_rank.py out_hd                   # 6 候選排名
python3 -I src/s7_figs.py out_hd                   # 7 報告圖
