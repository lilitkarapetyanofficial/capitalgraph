import hashlib
import json
import time
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import pandas as pd
from data.prepare_full import rows,date_string
from data.market_prices import read_prices
from core.quarter_db import DATA
from core.storage import BUCKET_LABELS,BUCKET_THRESHOLDS
from ui.summary import QuarterSummary,read_totals,read_activity,neighbors_of
from ui.charts import monthly_figure,market_figure,allocation_figure

def verify(source):
    info=json.loads((DATA/'manifest.json').read_text()); totals=read_totals(DATA);activity=read_activity(DATA)
    months=activity['months']; counts=[0]*len(months);seen=set()
    for archive in info['archives']:
        path=source/archive['name']
        with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==archive['sha256']
        with ZipFile(path) as z:
            for r in rows(z,'SUBMISSION'):
                a=r['ACCESSION_NUMBER'];m=date_string(r['FILING_DATE'])[:7]
                if a not in seen and m in months and r['SUBMISSIONTYPE'] in ('13F-HR','13F-HR/A'):
                    seen.add(a);counts[months.index(m)]+=1
    assert counts==activity['filings']==list(monthly_figure(months,[('Reports',counts)]).data[0].y)
    print('Raw filing counts:',counts,flush=True)
    result={}
    for period,meta in info['periods'].items():
        start=time.perf_counter(); db=QuarterSummary(period,info,totals,DATA); summary_time=time.perf_counter()-start
        with np.load(DATA/f'{period}.npz',allow_pickle=False) as f:
            raw=json.loads((DATA/f'{period}.json').read_text());values=f['value'];mkeys,mi=np.unique([x[1] for x in raw['filings']],return_inverse=True);skeys,si=np.unique([x[0] for x in raw['securities']],return_inverse=True)
            m=mi[f['filing']];s=si[f['security']]
            assert len(values)==meta['rows'] and int(values.sum())==meta['total_value']
            ms=np.zeros(len(mkeys),dtype=np.int64);ss=np.zeros(len(skeys),dtype=np.int64)
            np.add.at(ms,m,values);np.add.at(ss,s,values)
            assert dict(zip(map(str,mkeys),map(int,ms)))==totals[period]['M']
            assert dict(zip(map(str,skeys),map(int,ss)))==totals[period]['S']
            encoded=m*len(skeys)+s
            assert np.unique(encoded).size==meta['edges']
            buckets=np.bincount(np.searchsorted(BUCKET_THRESHOLDS,values,side='right'),minlength=5)
            top=db.top_nodes(period,'S',3);fig=allocation_figure([db.labels[n] for _,n in top],[v for v,_ in top],db.total_value)
            assert sum(fig.data[0].values)==meta['total_value']
            checks=[]
            for kind in ('M','S'):
                for _,node in db.top_nodes(period,kind,3):
                    start=time.perf_counter();edges=neighbors_of(db,node);elapsed=time.perf_counter()-start
                    mask=(m==np.searchsorted(mkeys,node[1])) if kind=='M' else (s==np.searchsorted(skeys,node[1]))
                    opposite=s if kind=='M' else m;keys=skeys if kind=='M' else mkeys;op='S' if kind=='M' else 'M'
                    expected={}
                    for i,v in zip(opposite[mask],values[mask]):
                        n=(op,keys[i].item());c,total=expected.get(n,(0,0));expected[n]=(c+1,total+int(v))
                    assert expected=={n:(e.count,e.value) for n,e in edges.items()}
                    start=time.perf_counter();assert neighbors_of(db,node) is edges;cached=time.perf_counter()-start
                    checks.append({'node':list(node),'relationships':len(edges),'seconds':elapsed,'cached_seconds':cached})
        result[period]={'rows':meta['rows'],'value':meta['total_value'],'edges':meta['edges'],'buckets':dict(zip(BUCKET_LABELS.values(),map(int,buckets))),'summary_seconds':summary_time,'neighborhoods':checks}
        print(period,result[period],flush=True)
    prices=read_prices(DATA);daily=pd.read_csv(DATA/'market_daily.csv.gz');original=pd.read_csv(source/'sp500-stock-prices.csv');original=original[original.date.between('2025-09-01','2026-08-31')].sort_values(['ticker','date']).reset_index(drop=True)
    pd.testing.assert_frame_equal(daily,original,check_exact=True)
    last=daily.assign(month=daily.date.str[:7]).sort_values('date').groupby(['ticker','month']).tail(1).set_index(['ticker','month'])
    for ticker,stock in prices['stocks'].items():
        for i,month in enumerate(prices['months']):
            if (ticker,month) in last.index:
                row=last.loc[(ticker,month)];assert stock['dates'][i]==row.date and stock['close'][i]==row.close
            else:assert stock['close'][i] is None
        assert list(market_figure(prices['months'],[(ticker,stock['close'])]).data[0].y)==stock['close']
    return {'raw_filing_counts':dict(zip(months,counts)),'archives_verified':len(info['archives']),'quarters':result,'daily_prices':len(daily),'monthly_price_series':len(prices['stocks']),'checks':'passed'}

if __name__=='__main__':
    import sys
    result=verify(Path(sys.argv[1]));(Path(__file__).parent/'final_polish_data_audit.json').write_text(json.dumps(result,indent=2)+'\n')
