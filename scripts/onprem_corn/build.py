# 產生 onprem/corn_g2f.zip 的一次性腳本（2026-12-24）。路徑為當時的暫存位置，重跑前請改成實際位置。
# 步驟 2：標記品管同 src/s1b_vcf_ingest.py（30.9 萬個），再依物理位置等距抽稀；表型用 src/s2_qc.py 清理後的小區資料；座標取自各年 field metadata；trials.csv 的座標之後改用「製作玉米訓練與預測 Excel 範本」校正過的值（TXH2_2018、TXH4_2019 等查不到者留空）。
import numpy as np,pandas as pd,json,sqlite3,os,re
D='/tmp/w/corn'
P=[np.load(f'{D}/parts/{k}.npz') for k in range(6)]
M=np.vstack([p['M'] for p in P]).T; chrom=np.concatenate([p['chrom'] for p in P]); pos=np.concatenate([p['pos'] for p in P]); ids=np.concatenate([p['ids'] for p in P]); names=json.load(open(D+'/names.json'))
miss=(M<0).mean(0); p=np.where(M<0,0,M).sum(0)/np.maximum((M>=0).sum(0),1)/2; maf=np.minimum(p,1-p)
k=(miss<=.2)&(maf>=.05)&np.isin(chrom,[str(i) for i in range(1,11)])
M,chrom,pos,ids,maf=M[:,k],chrom[k].astype(int),pos[k],ids[k],maf[k]; print('qc',M.shape,ids[:3])
db=sqlite3.connect('/tmp/w/db/breeding.db')
ph=pd.read_csv('qc/pheno_clean.csv'); g=pd.read_sql('select * from germplasm',db); st=pd.read_sql('select * from study',db); ou=pd.read_sql('select plot_id,Replicate,Block from observation_unit',db)
# trials：座標先用同年 metadata，再用其他年同地點
C=lambda d,pat:[c for c in d.columns if re.search(pat,c,re.I)]
co={}
for y in ('2018','2020','2021'):
    m=pd.read_csv(f'meta/{y}.csv',encoding='latin1'); ec=C(m,'^experiment|experiment_code|^exp')[0]
    for la,lo in ((r'latitude.*corner.*1',r'longitude.*corner.*1'),(r'weather.*station.*lat',r'weather.*station.*lon')):
        la,lo=C(m,la),C(m,lo)
        if not la or not lo: print(y,'none',list(m.columns)[:30]); continue
        for e,a,b in zip(m[ec],pd.to_numeric(m[la[0]],errors='coerce'),pd.to_numeric(m[lo[0]],errors='coerce')):
            if pd.notna(a) and pd.notna(b) and 20<abs(a)<60: co.setdefault((str(e).strip()[:4],y),(round(a,4),round(b,4)))
ex=pd.read_csv('ex/g2f_2021_example/trials.csv').set_index('study_id')
def xy(s,l,y):
    if s in ex.index and pd.notna(ex.lat[s]): return ex.lat[s],ex.lon[s]
    l=l[:4]
    for z in (str(y),'2021','2020','2018'):
        if (l,z) in co: return co[(l,z)]
    for i in ex.index:
        if i[:4]==l and pd.notna(ex.lat[i]): return ex.lat[i],ex.lon[i]
    return None,None
d=lambda s:pd.to_datetime(s,format='%m/%d/%y',errors='coerce').dt.strftime('%Y-%m-%d')
T=pd.DataFrame({'study_id':st.study_id,'year':st.year,'location':st.location,'planting_date':d(st.date_planted),'harvest_date':d(st.date_harvested)})
z=[xy(a,b,c) for a,b,c in zip(st.study_id,st.location,st.year)]; T.insert(3,'lat',[a for a,_ in z]); T.insert(4,'lon',[b for _,b in z])
TR={'YLD':'YLD_t_ha','DTA':'DTA_days','PH':'PH_cm','MOI':'MOI_pct'}
q=ph[['study_id','plot_id','germplasm_id',*TR]].rename(columns=TR).merge(ou,on='plot_id',how='left').rename(columns={'Replicate':'rep','Block':'block'})
q=q[q[list(TR.values())].notna().any(axis=1)]
q=q[['study_id','plot_id','germplasm_id','rep','block',*TR.values()]].round(2)
T=T[T.study_id.isin(q.study_id)]
print('plots',len(q),q.isna().sum().to_dict(),'dup',q.plot_id.duplicated().sum(),'studies',len(T)); print(T[T.isna().any(axis=1)])
inb=pd.DataFrame({'germplasm_id':names,'type':'inbred','parent1':'','parent2':''}); h=g.assign(type='hybrid')[['germplasm_id','type','parent1','parent2']]
h=h[h.germplasm_id.isin(q.germplasm_id)]
G=pd.concat([inb,h]); print('germ',len(inb),len(h),G.germplasm_id.duplicated().sum())
tr=pd.read_csv('ex/g2f_2021_example/traits.csv'); tr=tr[tr.trait_id.isin(TR.values())]
def thin(lim):
    out=[]; n=len(pos)
    for c in range(1,11):
        on=np.where(chrom==c)[0]; on=on[np.argsort(pos[on])]; nb=int(lim*len(on)/n)
        # 依物理位置等寬分段，每段留 MAF 最高者
        e=np.linspace(pos[on][0],pos[on][-1]+1,nb+1); b=np.digitize(pos[on],e)
        for u in np.unique(b): w=on[b==u]; out.append(w[np.argmax(maf[w])])
    return np.sort(out)
for lim in (5000,20000):
    s=thin(lim); o=f'csv{lim}'; os.makedirs(o,exist_ok=True); print(lim,len(s))
    X=pd.DataFrame(M[:,s],index=names,columns=ids[s]).astype(object).where(M[:,s]>=0,''); X.index.name='germplasm_id'; X.to_csv(o+'/genotype_matrix.csv')
    pd.DataFrame({'marker_id':ids[s],'chrom':chrom[s],'pos':pos[s]}).to_csv(o+'/marker_map.csv',index=False)
    G.to_csv(o+'/germplasm.csv',index=False);T.to_csv(o+'/trials.csv',index=False);q.to_csv(o+'/plot_observations.csv',index=False);tr.to_csv(o+'/traits.csv',index=False)
