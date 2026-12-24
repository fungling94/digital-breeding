# 產生 onprem/corn_g2f.zip 的一次性腳本（2026-12-24）。路徑為當時的暫存位置，重跑前請改成實際位置。
# 步驟 1：分 6 段平行下載 CyVerse 的 G2F 437k VCF（3.9 GB，不落地），只留原型雜交種的親本。用法：python fetch.py <0-5>
import subprocess,sys,re,sqlite3,numpy as np,pandas as pd,json
U='https://data.cyverse.org/dav-anon/iplant/projects/commons_repo/curated/GenomesToFields_G2F_genotypic_data_2014_to_2023/inbreds_G2F_2014-2023_437k.vcf'
SIZE=3852860306; N=6; k=int(sys.argv[1]); D='/tmp/w/corn'
norm=lambda s: re.sub(r"[^A-Z0-9]","",str(s).upper())
hd=subprocess.run(['curl','-s','-r','0-3000000',U],capture_output=True).stdout.decode()
samples=next(l for l in hd.split('\n') if l.startswith('#CHROM')).rstrip('\r').split('\t')[9:]
g=pd.read_sql('select * from germplasm',sqlite3.connect('/tmp/w/db/breeding.db'))
parents=pd.unique(pd.concat([g.parent1,g.parent2]))
key=pd.read_csv(D+'/key.txt',sep='\t',dtype=str); alias={}
for _,r in key.iterrows():
    alias[norm(r.Cultivar)]=r.Cultivar
    if isinstance(r.get('Alternative name'),str):
        for a in re.split(r'[;,/]',r['Alternative name']):
            if a.strip(): alias.setdefault(norm(a),r.Cultivar)
sn={norm(s):i for i,s in enumerate(samples)}; pm={}
for p in parents:
    n=norm(p)
    if n in sn: pm[p]=sn[n]
    elif n in alias and norm(alias[n]) in sn: pm[p]=sn[norm(alias[n])]
names=list(pm); cols=np.array([pm[p] for p in names])
if k==0: json.dump(names,open(D+'/names.json','w')); print(len(parents),len(names),len(set(cols)))
a=SIZE*k//N; b=SIZE*(k+1)//N
pr=subprocess.Popen(['curl','-sS','--retry','5','-r',f'{a}-{min(b+100000,SIZE)-1}',U],stdout=subprocess.PIPE,bufsize=1<<22)
off=a
if k: off+=len(pr.stdout.readline())
ch,po,ids,rows=[],[],[],[]
while off<b or (off==b and k<N-1):
    l=pr.stdout.readline()
    if not l: break
    off+=len(l)
    if l[:1]==b'#': continue
    f=l.rstrip().split(b'\t',9)
    if b',' in f[4]: continue
    gt=f[9]
    if len(gt)==4*len(samples)-1:
        v=np.frombuffer(gt+b'\t',np.uint8).reshape(-1,4)[cols]; x=np.where((v[:,0]>49)|(v[:,2]>49)|(v[:,0]<48)|(v[:,2]<48),-1,v[:,0].astype(int)+v[:,2]-96).astype(np.int8)
    else:
        q=gt.split(b'\t'); L={b'0/0':0,b'1/1':2,b'0/1':1,b'1/0':1,b'0|0':0,b'1|1':2,b'0|1':1,b'1|0':1}; x=np.array([L.get(q[i][:3],-1) for i in cols],np.int8)
    ch.append(f[0].decode());po.append(int(f[1]));ids.append(f[2].decode());rows.append(x)
pr.kill()
np.savez(f'{D}/parts/{k}.npz',chrom=np.array(ch),pos=np.array(po),ids=np.array(ids),M=np.vstack(rows)); print(k,len(ids),flush=True)
