# Independent source-to-column verification. Optional: needs the original SEC ZIPs.
# The app itself needs only the bundled prepared files.

import argparse,csv,io,json,re
from collections import Counter
from decimal import Decimal,InvalidOperation
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from core.quarter_db import DATA,ColumnStorage
from core.storage import bucket_label

def verify(folder):
    manifest=json.loads((DATA/'manifest.json').read_text()); stores={p:ColumnStorage(p) for p in manifest['periods']}
    lookup={};sk={};cursor=Counter(); totals=Counter()
    for p,s in stores.items():
        sk[p]=np.cumsum(s.sk_delta,dtype=np.int64)
        for f in s.filings:lookup[f[0]]=(p,f)
        assert len(np.unique(sk[p]))==s.n

    for entry in manifest['archives']:
        path=folder/entry['name']; print('Verifying',path.name,flush=True)
        with ZipFile(path) as z, z.open('INFOTABLE.tsv') as raw, io.TextIOWrapper(raw,encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f,delimiter='\t'):
                info=lookup.get(row['ACCESSION_NUMBER'])
                if info is None or info[1][-1]!=path.name:continue
                if row['SSHPRNAMTTYPE'].strip().upper()!='SH' or row['PUTCALL'].strip():continue
                issuer=row['NAMEOFISSUER'].strip();cusip=row['CUSIP'].strip().upper()
                try:
                    v=Decimal(row['VALUE']);s=Decimal(row['SSHPRNAMT']);source_id=int(row['INFOTABLE_SK'])
                    if not (v.is_finite() and s.is_finite() and 0<=v<2**63 and 0<=s<2**63 and v==v.to_integral_value() and s==s.to_integral_value() and 0<=source_id<2**63 and issuer and re.fullmatch(r'[A-Z0-9]{9}',cusip)):continue
                except (InvalidOperation,ValueError):continue
                p,filing=info; store=stores[p];i=cursor[p];cursor[p]+=1
                assert i<store.n
                actual=store.get(store.offset+i+1)
                assert actual==(store.offset+i+1,filing[1],filing[3],issuer,cusip,bucket_label(int(v)),int(s),int(v)),(p,i)
                assert int(sk[p][i])==source_id and store.filings[int(store.filing[i])][0]==row['ACCESSION_NUMBER']
                totals[p]+=int(v)
    for p,s in stores.items():assert cursor[p]==s.n and totals[p]==manifest['periods'][p]['total_value']
    return {'rows_verified':dict(cursor),'value_verified':dict(totals),'checks':'passed'}

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('folder',type=Path);args=parser.parse_args();result=verify(args.folder);print(json.dumps(result,indent=2));(Path(__file__).parent/'source_verification.json').write_text(json.dumps(result,indent=2))