import gc
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
from core.quarter_db import DATA,QuarterDB
from core.storage import BUCKET_LABELS
from ui.summary import read_totals,QuarterSummary,read_activity
from ui.charts import allocation_figure,quarterly_bars,comparison_figures,market_figure,monthly_figure,network_figure,bar_figure
from data.market_prices import read_prices
from ui.presentation import holdings_table

def verify(price_csv=None):
    manifest=json.loads((DATA/'manifest.json').read_text()); totals=read_totals(DATA)
    periods=list(manifest['periods']); prices=read_prices(DATA);activity=read_activity(DATA)
    results={}
    for p in periods:
        db=QuarterDB(p);s=db.storage;g=db.graph;summary=QuarterSummary(p,manifest,totals,DATA)
        bounds=[0,100000,1000000,10000000,100000000,float('inf')]
        counts={label:int(np.count_nonzero((s.value>=lo)&(s.value<hi))) for label,lo,hi in zip(BUCKET_LABELS.values(),bounds,bounds[1:])}
        assert db.bucket_counts()==counts and sum(counts.values())==len(db)==len(summary)
        for label,count in counts.items():
            for start in (0,max(0,count-3),count):
                n,rows=db.bucket_query(label,start,3)
                assert n==count and len(rows)==min(3,max(0,count-start)) and all(r.value_bucket==label for r in rows)
        # Independent integer aggregation of every original manager/security pair.
        managers,mi=np.unique([f[1] for f in s.filings],return_inverse=True)
        securities,si=np.unique([f[0] for f in s.securities],return_inverse=True)
        m=mi[s.filing];k=si[s.security];encoded=m*len(securities)+k
        keys,inv,frequency=np.unique(encoded,return_inverse=True,return_counts=True)
        edge_value=np.zeros(len(keys),dtype=np.int64);np.add.at(edge_value,inv,s.value)
        assert len(keys)==g.edge_count==summary.edge_count
        for key,n,v in zip(keys,frequency,edge_value):
            u=('M',int(managers[key//len(securities)]));w=('S',str(securities[key%len(securities)]));e=g.adj[u][w]
            assert (e.count,e.value)==(int(n),int(v)) and g.adj[w][u] is e
        for kind,codes,labels in [('M',m,managers),('S',k,securities)]:
            sums=np.zeros(len(labels),dtype=np.int64);np.add.at(sums,codes,s.value)
            expected={str(label):int(v) for label,v in zip(labels,sums)}
            assert expected==totals[p][kind]
            assert all(sum(e.value for e in g.adj[n].values())==v for n,v in summary.totals.items() if n[0]==kind)
        top=summary.top_nodes(p,'S',10);assert top==db.top_nodes(p,'S',10)
        allocation=allocation_figure([summary.labels[n] for _,n in top[:3]],[v for v,_ in top[:3]],summary.total_value)
        assert sum(allocation.data[0].values)==int(s.value.sum())
        assert list(bar_figure(list(counts),list(counts.values()),'Counts',unit='Holding lines').data[0].x)==list(counts.values())[::-1]
        root=next(iter(g.adj));order,dist,parent=g.bfs(root);discovery,finish,parents=g.dfs(root)
        assert set(order)==set(discovery)==set(finish)
        assert all(dist[n]==dist[parent[n]]+1 and n in g.adj[parent[n]] for n in order[1:])
        assert all(discovery[n]<finish[n] for n in discovery)
        assert sum(map(len,g.components()))==len(g.adj)
        if len(order)>1:
            path=g.shortest_path(root,order[-1]);assert len(path)-1==dist[order[-1]]
            network_figure(db,path,list(zip(path,path[1:])),'BFS','path').to_json()
        if root[0]=='M':
            for count,node in g.shared_managers(root,10):assert count==len(set(g.adj[root])&set(g.adj[node]))
        results[p]={'records':len(db),'value':g.total_value,'edges_checked':len(keys),'bucket_counts':counts,'bfs_vertices':len(order),'dfs_vertices':len(discovery)}
        print(p,results[p],flush=True)
        del db,s,g,summary,m,k,encoded,keys,inv,frequency,edge_value,top,allocation,order,dist,parent,discovery,finish,parents,e
        gc.collect()
    vals=[manifest['periods'][p]['total_value'] for p in periods]
    assert list(quarterly_bars(periods,vals).data[0].y)==vals
    for c in ('67066G104','037833100','594918104'):
        series=[totals[p]['S'][c] for p in periods];fig,_=comparison_figures(periods,[c],[series]);assert list(fig.data[0].y)==series
    assert list(monthly_figure(activity['months'],[('Reports',activity['filings'])]).data[0].y)==activity['filings']
    daily=pd.read_csv(DATA/'market_daily.csv.gz')
    if price_csv:
        raw=pd.read_csv(price_csv);raw=raw[raw.date.between('2025-09-01','2026-08-31')].sort_values(['ticker','date']).reset_index(drop=True)
        pd.testing.assert_frame_equal(daily,raw,check_exact=True)
    for ticker,stock in prices['stocks'].items():
        assert list(market_figure(prices['months'],[(ticker,stock['close'])]).data[0].y)==stock['close']
    return {'quarters':results,'price_rows':len(daily),'source_price_csv_compared':bool(price_csv),'monthly_filings':sum(activity['filings']),'market_chart_series_checked':len(prices['stocks']),'checks':'passed'}

if __name__=='__main__':
    result=verify(sys.argv[1] if len(sys.argv)>1 else None)
    (Path(__file__).parent/'bucket_data_audit.json').write_text(json.dumps(result,indent=2)+'\n')