import gzip
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path
import numpy as np
import pandas as pd

MONTHS=[f'{y}-{m:02d}' for y,m in [(2025,m) for m in range(9,13)]+[(2026,m) for m in range(1,9)]]
QUARTERS=['2025-12-31','2026-03-31','2026-06-30']
DATA=Path(__file__).resolve().parent

def read_prices(data=DATA):
    with gzip.open(Path(data)/'market_prices.json.gz','rt',encoding='utf-8') as f:return json.load(f)

def price_history(prices,node):
    if node[0]!='S':return None
    ticker=prices['mapping'].get(str(node[1]))
    if ticker is None:return None
    return ticker,prices['stocks'][ticker]['close']

def names_key(name):
    name=unicodedata.normalize('NFKD',name).encode('ascii','ignore').decode().upper()
    return re.findall(r'[A-Z0-9]+',name)

def compatible(issuer,company):
    a,b=names_key(issuer),names_key(company)
    if not a or not b:return False
    return a[0]==b[0] and len(a[0])>=2

def prepare(prices_path,companies_path,data=DATA):
    frame=pd.read_csv(prices_path,dtype={'date':str,'ticker':str})
    frame=frame[frame.date.between('2025-09-01','2026-08-31')].copy().sort_values(['ticker','date'])
    if frame.duplicated(['ticker','date']).any() or not np.isfinite(frame.close).all() or (frame.close<=0).any():raise ValueError('Invalid daily closing prices')
    companies=pd.read_csv(companies_path,dtype={'ticker':str}).set_index('ticker')
    frame['month']=frame.date.str[:7]
    last=frame.groupby(['ticker','month'],sort=False).tail(1)
    stocks={}
    for ticker,rows in last.groupby('ticker'):
        if ticker not in companies.index:continue
        indexed=rows.set_index('month').reindex(MONTHS)
        stocks[ticker]={'name':str(companies.loc[ticker,'name']),'close':[None if pd.isna(v) else float(v) for v in indexed.close], 'dates':[None if pd.isna(v) else str(v) for v in indexed.date]}
    with gzip.open(data/'display_names.json.gz','rt') as f:names=json.load(f)
    medians={}
    for period in QUARTERS:
        meta=json.loads((data/f'{period}.json').read_text())
        with np.load(data/f'{period}.npz',allow_pickle=False) as a:
            s,q,v=a['security'],a['shares'],a['value'];mask=(q>0)&(v>0)
            codes,unique=pd.factorize(np.array([entry[0] for entry in meta['securities']]))
            stats=pd.DataFrame({'security':codes[s[mask]],'price':v[mask]/q[mask]}).groupby('security').price.agg(['median','count'])
        medians[period]={str(unique[i]):float(row['median']) for i,row in stats.iterrows() if row['count']>=10}
    lookup={}
    for ticker,stock in stocks.items():
        values=[stock['close'][MONTHS.index(p[:7])] for p in QUARTERS]
        if any(v is None for v in values):continue
        lookup[ticker]=values
    mapping={}; audit={}
    for cusip,issuer in names[QUARTERS[-1]].items():
        observed=[medians[p].get(cusip) for p in QUARTERS]
        if any(v is None for v in observed):continue
        matches=[ticker for ticker,values in lookup.items() if compatible(issuer,stocks[ticker]['name']) and all(abs(a-b)<=.015 for a,b in zip(observed,values))]
        if len(matches)==1:
            ticker=matches[0];mapping[cusip]=ticker;audit[cusip]={'issuer':issuer,'ticker':ticker,'sec_median_price':observed,'provider_close':lookup[ticker]}
    confirmed={'037833100':'AAPL','67066G104':'NVDA','594918104':'MSFT','02079K305':'GOOGL','02079K107':'GOOG','023135106':'AMZN','084670702':'BRK.B','11135F101':'AVGO','595112103':'MU','30303M102':'META','532457108':'LLY','88160R101':'TSLA','007903107':'AMD','46625H100':'JPM','92826C839':'V','458140100':'INTC','038222105':'AMAT','478160104':'JNJ','512807306':'LRCX','57636Q104':'MA','482480100':'KLAC','17275R102':'CSCO','30231G102':'XOM','149123101':'CAT','931142103':'WMT','00287Y109':'ABBV','91324P102':'UNH','369604301':'GE','060505104':'BAC','22160K105':'COST'}
    for cusip,ticker in confirmed.items():
        observed=[medians[p].get(cusip) for p in QUARTERS];values=lookup.get(ticker)
        if values is None or any(v is None for v in observed) or not all(abs(a-b)<=.015 for a,b in zip(observed,values)):continue
        for duplicate in [c for c,t in mapping.items() if t==ticker and c!=cusip]:
            del mapping[duplicate];del audit[duplicate]
        mapping[cusip]=ticker;audit[cusip]={'issuer':names[QUARTERS[-1]][cusip],'ticker':ticker,'sec_median_price':observed,'provider_close':values,'method':'explicit common-share identifier, price cross-check'}
    counts={t:sum(v==t for v in mapping.values()) for t in set(mapping.values())}
    mapping={c:t for c,t in mapping.items() if counts[t]==1};audit={c:audit[c] for c in mapping}
    result={'months':MONTHS,'quarters':QUARTERS,'stocks':stocks,'mapping':mapping,'mapping_audit':audit,'daily_rows':len(frame),'complete_tickers':sum(all(v is not None for v in s['close']) for s in stocks.values()),'source':'https://dataset.aethereal.top/datasets/sp500-stock-prices','source_sha256':{Path(p).name:hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in (prices_path,companies_path)}}
    with gzip.open(data/'market_prices.json.gz','wt',encoding='utf-8') as f:json.dump(result,f,separators=(',',':'),allow_nan=False)
    frame.drop(columns='month').to_csv(data/'market_daily.csv.gz',index=False,compression='gzip')
    print(len(frame),len(stocks),result['complete_tickers'],len(mapping))
    for c in ['67066G104','037833100','594918104','02079K305','02079K107','023135106','084670702']:
        print(c,mapping.get(c))

if __name__=='__main__':prepare(sys.argv[1],sys.argv[2])
