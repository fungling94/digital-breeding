// 輸入資料集規格（與 input_template/ 及平台原型一致）
// cols: [欄名, 必要(1/0), 型別, 定義, 別名[]]；型別：id、text、int、int:min-max、num、num:min-max、date、enum:a,b、012
export type Col = [string, 0 | 1, string, string, string[]];
export type DatasetSpec = {
  id: string; file: string; name: string; need: 0 | 1; auto?: 1; use: string[]; gain?: string; what: string;
  cols: Col[]; rows?: string[][]; hdr?: string[];
};

export const DATASETS: DatasetSpec[] = [
{id:'germplasm',file:'germplasm.csv',name:'品系名錄（Germplasm）',need:1,use:['模型訓練','基因型篩選'],what:'每一自交系或雜交種一列；雜交種須註明母本與父本（測交種），系統據以由親本基因型推算雜交種基因型。範例為 G2F 2021 實際參試雜交種 W10004_0014/PHP02 及其兩親本；G2F 未提供雜種優勢群，故該欄留空。',
  cols:[['germplasm_id',1,'id','品系或組合代號，全平台唯一',['germplasm','品系','品系代號','genotype','hybrid','entry','name','品種']],['type',1,'enum:inbred,hybrid','inbred 自交系／hybrid 雜交種',['類型','種類']],['parent1',0,'text','母本（雜交種必填）',['female','母本','p1']],['parent2',0,'text','父本或測交種（雜交種必填）',['male','tester','父本','p2']],['heterotic_group',0,'text','雜種優勢群',['group','優勢群']],['pedigree',0,'text','系譜',['系譜']]],
  rows:[['W10004_0014/PHP02','hybrid','W10004_0014','PHP02','','W10004_0014/PHP02'],['W10004_0014','inbred','','','',''],['PHP02','inbred','','','','']]},
 {id:'genotype',file:'genotypes.vcf 或 genotype_matrix.csv',name:'基因型（Genotype）',need:1,use:['GWAS','基因組預測'],what:'自交系之單核苷酸多型性（SNP）標記資料。建議使用 VCF 格式；亦可提供 0/1/2 編碼矩陣（列為品系、欄為標記）。範例數值取自 G2F 2014–2023 自交系基因型檔（437k SNP）第 1 號染色體之實際標記。',
  cols:[['germplasm_id',1,'id','品系代號，要對得上品系名錄',['sample','品系','taxa','id']],['標記欄…',1,'012','每個標記一欄，值 0、1、2（缺值留空）',[]]],
  rows:[['W10004_0014','2','0','2','0'],['PHP02','2','0','0','2']],hdr:['germplasm_id','S1_122279','S1_258301','S1_1527005','S1_1636259']},
 {id:'marker_map',file:'marker_map.csv',name:'標記物理圖譜',need:1,use:['GWAS'],what:'採矩陣格式時必要：各標記之染色體編號與物理位置（bp）。VCF 已內含此資訊。',
  cols:[['marker_id',1,'id','標記代號，對應矩陣欄名',['snp','marker','標記']],['chrom',1,'int','染色體',['chr','chromosome','染色體']],['pos',1,'int','物理位置（bp）',['position','bp','位置']],['ref_genome',0,'text','參考基因組版本',['genome','assembly']]],
  rows:[['S1_122279','1','122279','B73 v5'],['S1_1527005','1','1527005','B73 v5']]},
 {id:'trials',file:'trials.csv',name:'試驗場次（Environment）',need:1,use:['環境共變量','目標環境'],what:'每一地點×年份組合為一列。經緯度與播種、收穫日期用於界定環境資料擷取之空間與時間範圍。',
  cols:[['study_id',1,'id','試驗代號（地點＋年份）',['study','env','environment','trial','試驗','試驗代號']],['year',1,'int:1980-2100','年份',['年份','season']],['location',1,'text','地點名稱',['site','地點','field']],['lat',1,'num:-90-90','緯度',['latitude','緯度']],['lon',1,'num:-180-180','經度',['longitude','lng','long','經度']],['planting_date',1,'date','播種日',['date_planted','sowing','播種日','播種日期']],['harvest_date',1,'date','收穫日',['date_harvested','harvest','收穫日','收穫日期']],['management',0,'text','灌溉、施肥等管理',['管理','irrigation']]],
  rows:[['MIH1_2021','2021','"East Lansing, MI"','42.707408','-84.469519','2021-05-13','2021-10-19','previous crop soybean']]},
 {id:'plots',file:'plot_observations.csv',name:'小區觀測（Phenotype）',need:1,use:['模型訓練','準確度驗證'],what:'每一試驗小區一列，各性狀一欄，欄名須對應性狀定義表；提供排、列座標時可進行田間空間變異校正。',
  cols:[['study_id',1,'id','試驗代號',['study','env','environment','trial','試驗']],['plot_id',1,'id','小區代號，不可重複',['plot','小區']],['germplasm_id',1,'id','品系或組合代號',['germplasm','hybrid','genotype','entry','品系','品種']],['rep',1,'int','重複',['replicate','重複']],['block',0,'int','區集',['區集']],['row',0,'int','排',['range','排']],['col',0,'int','列',['pass','column','列']],['性狀欄…',1,'num','至少一個性狀，例如 YLD_t_ha、DTA_days',[]]],
  rows:[['MIH1_2021','MIH1_2021_175_0','W10004_0014/PHP02','1','9','11','18','15.57','66','252.5','23.0']],hdr:['study_id','plot_id','germplasm_id','rep','block','row','col','YLD_t_ha','DTA_days','PH_cm','MOI_pct']},
 {id:'traits',file:'traits.csv',name:'性狀定義（Trait ontology）',need:1,use:['模型訓練'],what:'定義小區觀測表中各性狀之名稱、單位與量測方法，確保跨年度資料一致。',
  cols:[['trait_id',1,'id','對應小區觀測表的欄名',['trait','性狀','性狀代號']],['name',1,'text','中文名稱',['名稱']],['unit',1,'text','單位',['單位']],['method',0,'text','量測方法',['方法']]],
  rows:[['YLD_t_ha','籽粒產量','t/ha','校正至 15.5% 籽粒含水量'],['DTA_days','散粉期','天','播種至小區 50% 植株散粉之天數']]},
 {id:'phenomics',file:'phenomics.csv',name:'表型體學（Phenomics）',need:0,use:['G×E 模型'],gain:'環境內 r：0.25 → 0.38',what:'生長季中以無人機或感測器取得之高通量表型資料（如冠層高度、植被指數），採長格式，一列一筆量測值。注意：G2F 未提供小區層級之無人機量測表，此範例數值僅為格式示意，非實測資料。',
  cols:[['study_id',1,'id','試驗代號',['study','試驗']],['plot_id',1,'id','小區代號',['plot','小區']],['date',1,'date','量測日期',['日期']],['days_after_planting',0,'int','播種後天數',['dap']],['platform',0,'text','平台，例如 UAV-RGB',['sensor','平台']],['variable',1,'text','變數名稱',['trait','變數']],['value',1,'num','數值',['值']]],
  rows:[['MIH1_2021','MIH1_2021_175_0','2021-06-28','46','UAV-RGB','canopy_height_cm','118（示意）']]},
 {id:'weather',file:'weather_daily.csv',name:'每日氣象',need:0,auto:1,use:['環境共變量'],what:'非必要：系統依試驗座標自動擷取全球氣象資料。若有自設氣象站或商用氣象資料，可提供以取代或補充。範例為 G2F 2021 MIH1 田間氣象站逐時資料彙整之日值；該站風速感測值異常，故風速欄留空。',
  cols:[['study_id',1,'id','試驗代號',['study','試驗']],['date',1,'date','日期',['日期']],['tmax_c',1,'num:-40-55','最高溫 °C',['tmax','最高溫']],['tmin_c',1,'num:-50-45','最低溫 °C',['tmin','最低溫']],['precip_mm',1,'num:0-500','降雨 mm',['rain','prcp','降雨']],['solar_mj',0,'num:0-40','日射 MJ/m²',['srad','日射']],['rh_pct',0,'num:0-100','相對濕度 %',['rh','濕度']],['wind_ms',0,'num:0-60','風速 m/s',['wind','風速']]],
  rows:[['MIH1_2021','2021-05-15','22.2','2.3','0.0','19.4','37.6','']]},
 {id:'soil',file:'soil.csv',name:'土壤性質',need:0,auto:1,use:['環境共變量'],what:'非必要：未提供時以全球土壤圖估算；實測值精確度較高。範例為 G2F 2021 MIH1 土壤檢測報告（P 為 Mehlich-III 法）。',
  cols:[['study_id',1,'id','試驗代號',['study','試驗']],['soil_pH',0,'num:3-10','pH',['ph']],['OM_pct',0,'num:0-100','有機質 %',['om','有機質']],['P_ppm',0,'num:0-2000','有效磷',['p','磷']],['K_ppm',0,'num:0-5000','交換性鉀',['k','鉀']],['texture',0,'text','質地',['質地']]],
  rows:[['MIH1_2021','7.0','2.4','58','106','sandy clay loam']]},
 {id:'targets',file:'target_sites.csv',name:'候選目標環境',need:0,use:['基因型篩選'],what:'尚未進行試驗之候選地點。系統擷取當地環境資料後，一併預測各基因型於該地點之表現。',
  cols:[['site_id',1,'id','地點代號',['site','地點']],['lat',1,'num:-90-90','緯度',['latitude','緯度']],['lon',1,'num:-180-180','經度',['longitude','lng','經度']],['planting_date',1,'date','預定播種日',['播種日']],['note',0,'text','備註',['備註']]],
  rows:[['MOH2_2022','38.928631','-92.354136','2022-05-10','G2F 2022 新試驗點，訓練資料未含']]}
];

export const TEMPLATE: Record<string, string> = {
  germplasm: "germplasm.csv", genotype: "genotype_matrix.csv", marker_map: "marker_map.csv", trials: "trials.csv",
  plots: "plot_observations.csv", traits: "traits.csv", phenomics: "phenomics.csv", weather: "weather_daily.csv",
  soil: "soil.csv", targets: "target_sites.csv",
};

