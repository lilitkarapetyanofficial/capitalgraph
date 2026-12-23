"""Create exact quarter totals per manager and security for cross-quarter comparisons."""
import json,gzip
from pathlib import Path
import numpy as np
DATA=Path(__file__).resolve().parent

def build(data=DATA):
    info=json.loads((data/'manifest.json').read_text());result={};names={}
    for p,summary in info['periods'].items():
        m=json.loads((data/f'{p}.json').read_text())
        with np.load(data/f'{p}.npz',allow_pickle=False) as f:
            values=f['value'].astype(np.int64); filing=f['filing']; security=f['security']
            manager_keys=sorted({r[1] for r in m['filings']});security_keys=sorted({r[0] for r in m['securities']})
            mi={k:i for i,k in enumerate(manager_keys)};si={k:i for i,k in enumerate(security_keys)}
            fm=np.array([mi[r[1]] for r in m['filings']],dtype=np.int32);sm=np.array([si[r[0]] for r in m['securities']],dtype=np.int32)
            a=np.zeros(len(mi),dtype=np.int64);b=np.zeros(len(si),dtype=np.int64)
            np.add.at(a,fm[filing],values);np.add.at(b,sm[security],values)
            assert int(a.sum())==int(b.sum())==summary['total_value']
            result[p]={'M':dict(zip(map(str,manager_keys),map(int,a))),'S':dict(zip(security_keys,map(int,b)))}
            summary['edges']=int(np.unique(fm[filing].astype(np.int64)*len(si)+sm[security]).size)
            counts=np.bincount(security.astype(np.int64),minlength=len(m['securities']))
            best={}
            for (cusip,label),count in zip(m['securities'],counts):
                rank=(int(count),label)
                if cusip not in best or rank>best[cusip]:best[cusip]=rank
            names[p]={cusip:rank[1] for cusip,rank in best.items()}
    with gzip.open(data/'entity_totals.json.gz','wt',encoding='utf-8') as f:json.dump(result,f,separators=(',',':'))
    with gzip.open(data/'display_names.json.gz','wt',encoding='utf-8') as f:json.dump(names,f,separators=(',',':'))
    (data/'manifest.json').write_text(json.dumps(info,indent=2)+'\n',encoding='utf-8')
    return result
if __name__=='__main__':build()
