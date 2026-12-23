import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile
from data.prepare_full import select_filings, rows, integer
from decimal import InvalidOperation
import re

def build(archives, output):
    period='2025-09-30'
    archives=list(map(Path,archives))
    selected,audit=select_filings(archives,(period,))
    totals=defaultdict(int)
    count=0
    total=0
    for path in archives:
        with ZipFile(path) as z:
            for r in rows(z,'INFOTABLE'):
                info=selected.get(r['ACCESSION_NUMBER'])
                if not info or info[-1]!=path.name or r['SSHPRNAMTTYPE'].strip().upper()!='SH' or r.get('PUTCALL','').strip():continue
                code=r['CUSIP'].strip().upper()
                try:
                    shares=integer(r['SSHPRNAMT']);value=integer(r['VALUE']);sk=int(r['INFOTABLE_SK'])
                    if not (0<=shares<2**63 and 0<=value<2**63 and 0<=sk<2**63 and r['NAMEOFISSUER'].strip() and re.fullmatch(r'[A-Z0-9]{9}',code)):continue
                except (ValueError,InvalidOperation,OverflowError):continue
                totals[code]+=value;count+=1;total+=value
        print(path.name,count,flush=True)
    result={'period':period,'rows':count,'total_value':total,'audit':audit,'securities':dict(totals)}
    assert sum(totals.values())==total
    with gzip.open(output,'wt',encoding='utf-8') as f:json.dump(result,f,separators=(',',':'))
    print(period,count,total,flush=True)
    return result

if __name__=='__main__':
    build(sys.argv[1:],Path(__file__).with_name('history_baseline.json.gz'))
