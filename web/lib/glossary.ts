// 名詞解釋：介面用正式科學用語，這裡提供白話對照
export const GLOSSARY: Record<string, { term: string; plain: string }> = {
  genotype: { term: "基因型（genotype）", plain: "每個品系在數萬個 DNA 位點（SNP 標記）上的鹼基組成，以 0／1／2 編碼；是預測的「先天」資訊。" },
  phenotype: { term: "表型（phenotype）", plain: "田間實際量測到的性狀，例如籽粒產量、散粉期、株高、收穫含水量。" },
  phenomics: { term: "表型體學（phenomics）", plain: "以無人機、感測器等高通量方式在生長季中重複量測的性狀，可作為預測的輔助性狀。" },
  envcov: { term: "環境共變量（environmental covariates）", plain: "描述每個試驗環境的氣象與土壤指標，例如各生育期的積溫、降雨、日射量；用來解釋同一基因型在不同地點表現不同的原因。" },
  blue: { term: "BLUE（最佳線性無偏估計）", plain: "把地點、年份、重複區集等環境效應扣除後，估計出的各基因型（品系或雜交種）「真實」表現，讓不同試驗的資料可以公平比較。" },
  h2: { term: "廣義遺傳力（H²）", plain: "性狀差異中可由遺傳解釋的比例（0–1）。數值越高，試驗越可信、越值得用來選拔。" },
  gwas: { term: "全基因組關聯分析（GWAS）", plain: "逐一檢查每個 DNA 位點是否與性狀有關，用來找出影響性狀的關鍵染色體區段與候選基因。" },
  gblup: { term: "基因組預測（GBLUP）", plain: "用全部 DNA 標記計算品系間的親緣相似度，再以已試驗品系的表現推估未試驗品系的育種值。" },
  rkhs: { term: "RKHS", plain: "GBLUP 的非線性版本，可捕捉位點之間的交互作用；準確度通常相近或略高。" },
  bayes: { term: "貝氏模型（BayesA／BayesB／BayesCπ）", plain: "GBLUP 假設所有標記都只有很小的效應；貝氏模型允許少數標記有大效應。適合由少數主效基因控制的性狀，例如某些抗病性或果實品質。BayesA：每個標記的效應大小各自不同；BayesB：只有一部分標記有效應，且大小各自不同；BayesCπ：只有一部分標記有效應，比例由資料估計。" },
  gxe: { term: "基因型 × 環境交互作用（G×E）", plain: "同一基因型在不同環境的排名會改變的現象；模型同時考慮基因型與環境共變量，才能預測各基因型在特定地點的表現。" },
  cv: { term: "交叉驗證（cross-validation）", plain: "把部分資料藏起來當作「未知」，用其餘資料建模後預測，再與實測值比較，以評估模型在新材料上的準確度。" },
  pearson: { term: "預測準確度（Pearson r）", plain: "預測值與實測值的相關係數（−1 至 1）。育種上，新品系產量 r≈0.4–0.5 已足以大幅減少需要田間試驗的組合。" },
  reliability: { term: "信賴度（reliability）", plain: "育種值估計的可靠程度（0–1），越接近 1 表示資料越充分。" },
  si: { term: "選拔指數（selection index）", plain: "依育種目標把多個性狀加權合成的單一分數，例如「產量越高越好、收穫含水量越低越好」。" },
  tester: { term: "測交種（tester）", plain: "與待測自交系雜交、用來評估其配合力的固定親本。" },
};

export const TRAIT_LABEL: Record<string, string> = {
  YLD: "籽粒產量（Mg/ha）",
  DTA: "散粉期 DTA（天）",
  PH: "株高（cm）",
  MOI: "收穫籽粒含水量（%）",
  DTS: "吐絲期（天）",
  EH: "穗位高（cm）",
};
