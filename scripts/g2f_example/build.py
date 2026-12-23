# 產生 web/public/examples/g2f_2021_example.zip 的一次性腳本（2026-12-23）。
# 輸入：原型 breeding.db、CyVerse G2F 2021／2022 field metadata、weather、soil、phenotype 檔，以及 437k VCF（stream.py 由 stdin 串流讀取）。
# 路徑為當時的暫存位置，重跑前請改成實際下載位置。
import sqlite3, json, os, re
import pandas as pd, numpy as np
OUT='/tmp/g2fx/g2f_2021_example'; os.makedirs(OUT, exist_ok=True)
db = sqlite3.connect('/mnt/project-files/digital-breeding-prototype/database/breeding.db')
st = pd.read_sql("select * from study where year=2021 order by study_id", db)
ou = pd.read_sql("select ou.* from observation_unit ou join study s using(study_id) where s.year=2021", db)
ob = pd.read_sql("select o.* from observation o join observation_unit ou using(plot_id) join study s using(study_id) where s.year=2021", db)
g = pd.read_sql("select * from germplasm", db).set_index('germplasm_id')
STATE = {'GE': 'Germany'}
# ---------- trials ----------
m = pd.read_csv('/tmp/g2f21/g2f_2021_field_metadata.csv', encoding='latin1').drop_duplicates('Experiment_Code').set_index('Experiment_Code')
m22 = pd.read_csv('/tmp/g2f21/m22.csv', encoding='latin1').drop_duplicates('Experiment_Code').set_index('Experiment_Code')
C1 = ('Latitude_of_Field_Corner_#1 (lower left)', 'Longitude_of_Field_Corner_#1 (lower left)')
WS = ('Weather_Station_Latitude (in decimal numbers NOT DMS)', 'Weather_Station_Longitude (in decimal numbers NOT DMS)')
coord_note = {}
def coords(l):
    for src, tab, cols in (('field', m, C1), ('station', m, WS), ('2022', m22, C1)):
        if l in tab.index and pd.notna(tab.at[l, cols[0]]):
            if src != 'field': coord_note[l] = src
            return round(float(tab.at[l, cols[0]]), 6), round(float(tab.at[l, cols[1]]), 6)
    return np.nan, np.nan
def city(l):
    c = str(m.City.get(l, '')).strip()
    c = re.sub(r',\s*[A-Z]{2}$', '', c).replace('Noth Platte', 'North Platte').replace('Gottingen', 'Göttingen').strip()
    return f"{c}, {STATE.get(l[:2], l[:2])}"
d = lambda s: pd.to_datetime(s, format='%m/%d/%y').strftime('%Y-%m-%d')
xy = st.location.map(coords)
trials = pd.DataFrame({'study_id': st.study_id, 'year': st.year, 'location': st.location.map(city),
    'lat': [a for a, b in xy], 'lon': [b for a, b in xy], 'planting_date': st.date_planted.map(d), 'harvest_date': st.date_harvested.map(d),
    'management': st.location.map(lambda l: f"previous crop {m.Previous_Crop.get(l)}" if isinstance(m.Previous_Crop.get(l), str) else '')})
trials.to_csv(f'{OUT}/trials.csv', index=False)
# ---------- traits & plots ----------
TR = [('YLD', 'YLD_t_ha', '籽粒產量', 't/ha', '小區穀重換算並校正至 15.5% 籽粒含水量（G2F 原始單位 bu/A）'),
      ('DTA', 'DTA_days', '散粉期', '天', '播種至小區 50% 植株散粉之天數'),
      ('DTS', 'DTS_days', '吐絲期', '天', '播種至小區 50% 植株吐絲之天數'),
      ('PH', 'PH_cm', '株高', 'cm', '地面至旗葉葉舌之高度（G2F 量測規範）'),
      ('EH', 'EH_cm', '穗位高', 'cm', '地面至最上位穗著生節之高度'),
      ('MOI', 'MOI_pct', '收穫籽粒含水量', '%', '收穫時以收穫機穀物測量儀量測'),
      ('STD', 'STD_plants', '小區株數', '株', '收穫前小區存活株數'),
      ('RL', 'RL_plants', '根倒伏株數', '株', '植株傾斜超過 30 度之株數'),
      ('SL', 'SL_plants', '莖倒伏株數', '株', '穗位以下莖稈折斷之株數'),
      ('TWT', 'TWT_kg_m3', '容重', 'kg/m3', '籽粒容重（G2F 原始單位 lbs/bu 換算）')]
pd.DataFrame([t[1:] for t in TR], columns=['trait_id', 'name', 'unit', 'method']).to_csv(f'{OUT}/traits.csv', index=False)
w = ob.pivot_table(index='plot_id', columns='trait_id', values='value', aggfunc='first')
w = w.rename(columns={a: b for a, b, *_ in TR})[[t[1] for t in TR]]
plots = ou.rename(columns={'Replicate': 'rep', 'Block': 'block', 'Range': 'row', 'Pass': 'col'})[['study_id', 'plot_id', 'germplasm_id', 'rep', 'block', 'row', 'col']]
plots = plots.join(w, on='plot_id').sort_values(['study_id', 'plot_id'])
for c in ['rep', 'block', 'row', 'col']: plots[c] = plots[c].astype('Int64')
for c in w.columns: plots[c] = plots[c].round(2)
plots.to_csv(f'{OUT}/plot_observations.csv', index=False)
# ---------- germplasm ----------
hy = sorted(plots.germplasm_id.unique())
gh = g.loc[hy]
par = sorted(set(gh.parent1.dropna()) | set(gh.parent2.dropna()))
germ = pd.concat([pd.DataFrame({'germplasm_id': hy, 'type': 'hybrid', 'parent1': gh.parent1.values, 'parent2': gh.parent2.values, 'heterotic_group': '', 'pedigree': hy}),
                  pd.DataFrame({'germplasm_id': par, 'type': 'inbred', 'parent1': '', 'parent2': '', 'heterotic_group': '', 'pedigree': ''})])
germ.to_csv(f'{OUT}/germplasm.csv', index=False)
# ---------- weather ----------
wx = pd.read_csv('/tmp/g2f21/g2f_2021_weather_cleaned.csv', low_memory=False)
wx = wx.dropna(subset=['Year', 'Month', 'Day']); wx['date'] = pd.to_datetime(dict(year=wx.Year.astype(int), month=wx.Month.astype(int), day=wx.Day.astype(int))).dt.strftime('%Y-%m-%d')
rows = []
for loc, x in wx.groupby('Field Location'):
    n = x.groupby('date').size(); full = n.mode().iloc[0]
    dd = x.groupby('date').agg(tmax_c=('Temperature [C]', 'max'), tmin_c=('Temperature [C]', 'min'), precip_mm=('Rainfall [mm]', 'sum'),
                               solar=('Solar Radiation [W/m2]', 'mean'), rh_pct=('Relative Humidity [%]', 'mean'), wind_ms=('Wind Speed [m/s]', 'mean'))
    dd = dd[n.reindex(dd.index) >= 0.8 * full]
    dd['solar_mj'] = (dd.solar * 0.0864).where(lambda v: v <= 40)
    if x['Wind Speed [m/s]'].mean() < 0.1: dd['wind_ms'] = np.nan
    for sid in [s for s in st.study_id if s.split('_')[0] in loc.split('_')]:
        r = trials.set_index('study_id').loc[sid]
        e = dd[(dd.index >= r.planting_date) & (dd.index <= r.harvest_date)].copy()
        e.insert(0, 'study_id', sid); rows.append(e.reset_index())
wd = pd.concat(rows)[['study_id', 'date', 'tmax_c', 'tmin_c', 'precip_mm', 'solar_mj', 'rh_pct', 'wind_ms']].round(1)
wd.to_csv(f'{OUT}/weather_daily.csv', index=False)
# ---------- soil ----------
so = pd.read_csv('/tmp/g2f21/g2f_2021_soil_data.csv')
so['Location'] = so.Location.str.replace('W1H', 'WIH')
srows = []
for _, r in so.iterrows():
    for sid in [s for s in st.study_id if s.split('_')[0] in r.Location.split('_')]:
        srows.append({'study_id': sid, 'soil_pH': r['1:1 Soil pH'], 'OM_pct': r['Organic Matter LOI %'], 'P_ppm': r['Mehlich P-III ppm P'],
                      'K_ppm': r['Potassium ppm K'], 'texture': str(r.Texture).lower()})
pd.DataFrame(srows).sort_values('study_id').to_csv(f'{OUT}/soil.csv', index=False)
# ---------- target sites (G2F 2022) ----------
p22 = pd.read_csv('/tmp/g2f21/p22.csv', low_memory=False)
pc = [c for c in p22.columns if 'Planted' in c][0]
pdte = p22.groupby('Field-Location')[pc].agg(lambda s: s.mode().iloc[0] if s.notna().any() else '')
ts = []
for l in m22.index:
    la, lo = (m22.at[l, C1[0]], m22.at[l, C1[1]]) if pd.notna(m22.at[l, C1[0]]) else (m22.at[l, WS[0]], m22.at[l, WS[1]])
    pdv = str(pdte.get(l, ''))[:10]
    if pd.isna(la) or not pdv: continue
    ts.append({'site_id': f'{l}_2022', 'lat': round(float(la), 6), 'lon': round(float(lo), 6), 'planting_date': pdv,
               'note': 'G2F 2022 試驗點' + ('（2021 年未設此點）' if f'{l}_2021' not in set(st.study_id) else '')})
pd.DataFrame(ts).to_csv(f'{OUT}/target_sites.csv', index=False)
json.dump({'coord_note': coord_note, 'n_hybrids': len(hy), 'n_parents': len(par), 'plots': len(plots), 'weather_rows': len(wd),
           'weather_studies': int(wd.study_id.nunique()), 'soil_studies': len(srows), 'targets': len(ts),
           'missing_weather': sorted(set(st.study_id) - set(wd.study_id)), 'missing_soil': sorted(set(st.study_id) - {r['study_id'] for r in srows})},
          open('summary.json', 'w'), ensure_ascii=False, indent=1)
print(open('summary.json').read())
