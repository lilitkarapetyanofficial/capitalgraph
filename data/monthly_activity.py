import gzip
import json
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile
import pandas as pd
from data.prepare_full import rows, date_string

DATA=Path(__file__).resolve().parent
MONTHS=[f'{year}-{month:02d}' for year,month in [(2025,m) for m in range(9,13)]+[(2026,m) for m in range(1,9)]]

def build(archives, output=DATA):
    months={m:i for i,m in enumerate(MONTHS)}
    filings=[0]*12
    amendments=[0]*12
    restatements=[0]*12
    additions=[0]*12
    managers=defaultdict(lambda:[0]*12)
    securities=defaultdict(lambda:[0]*12)
    seen=set()
    for path in archives:
        with ZipFile(path) as z:
            covers={r['ACCESSION_NUMBER']:r for r in rows(z,'COVERPAGE')}
            lookup={}
            for r in rows(z,'SUBMISSION'):
                a=r['ACCESSION_NUMBER'];m=date_string(r['FILING_DATE'])[:7]
                if a in seen or m not in months or r['SUBMISSIONTYPE'] not in ('13F-HR','13F-HR/A'):continue
                seen.add(a);i=months[m];lookup[a]=i
                filings[i]+=1;managers[str(int(r['CIK']))][i]+=1
                if r['SUBMISSIONTYPE']=='13F-HR/A':
                    amendments[i]+=1
                    kind=covers.get(a,{}).get('AMENDMENTTYPE','').strip().upper()
                    if kind=='RESTATEMENT':restatements[i]+=1
                    elif kind=='NEW HOLDINGS':additions[i]+=1
            name=next(n for n in z.namelist() if Path(n).name.upper()=='INFOTABLE.TSV')
            with z.open(name) as f:
                for chunk in pd.read_csv(f,sep='\t',usecols=['ACCESSION_NUMBER','CUSIP','SSHPRNAMTTYPE','PUTCALL'],dtype=str,keep_default_na=False,chunksize=400000):
                    month=chunk.ACCESSION_NUMBER.map(lookup)
                    cusip=chunk.CUSIP.str.strip().str.upper()
                    valid=month.notna() & chunk.SSHPRNAMTTYPE.eq('SH') & chunk.PUTCALL.str.strip().eq('') & cusip.str.fullmatch('[A-Z0-9]{9}')
                    counts=pd.DataFrame({'month':month[valid].astype(int),'cusip':cusip[valid]}).groupby(['cusip','month']).size()
                    for (code,i),n in counts.items():securities[code][i]+=int(n)
        print(path, sum(filings), flush=True)
    result={'months':MONTHS,'filings':filings,'amendments':amendments,'restatements':restatements,'new_holdings':additions,'managers':dict(managers),'securities':dict(securities),'distinct_managers':[sum(v[i]>0 for v in managers.values()) for i in range(12)],'distinct_securities':[sum(v[i]>0 for v in securities.values()) for i in range(12)],'security_lines':[sum(v[i] for v in securities.values()) for i in range(12)]}
    with gzip.open(Path(output)/'monthly_activity.json.gz','wt',encoding='utf-8') as f:json.dump(result,f,separators=(',',':'))
    print({k:v for k,v in result.items() if k not in ('managers','securities')},flush=True)
    return result

if __name__=='__main__':
    import sys
    build(sys.argv[1:])
