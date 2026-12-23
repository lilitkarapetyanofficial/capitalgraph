"""Prepare every eligible share holding from available SEC archives, without sampling."""
import csv, io, json, hashlib, re, argparse
from collections import defaultdict, Counter
from datetime import datetime
from pathlib import Path
from zipfile import ZipFile
from array import array
from decimal import Decimal, InvalidOperation
import numpy as np
DATA = Path(__file__).resolve().parent
PERIODS = ('2025-12-31','2026-03-31','2026-06-30','2026-09-30')
def date_string(s):
    try: return datetime.strptime(s, '%d-%b-%Y').date().isoformat()
    except ValueError: return ''
def rows(z, table):
    name=next(n for n in z.namelist() if Path(n).name.upper()==table+'.TSV')
    with z.open(name) as raw, io.TextIOWrapper(raw, encoding='utf-8-sig', newline='') as f:
        yield from csv.DictReader(f, delimiter='\t')
def select_filings(archives, periods=PERIODS):
    groups=defaultdict(list); seen=set(); audit=Counter()
    for path in archives:
        with ZipFile(path) as z:
            covers={r['ACCESSION_NUMBER']:r for r in rows(z,'COVERPAGE')}
            for r in rows(z,'SUBMISSION'):
                a=r['ACCESSION_NUMBER']; c=covers.get(a)
                if a in seen or not c: continue
                seen.add(a)
                if r['SUBMISSIONTYPE'] not in ('13F-HR','13F-HR/A'): continue
                p=date_string(c['REPORTCALENDARORQUARTER']); name=c['FILINGMANAGER_NAME'].strip()
                if p not in periods or not name: continue
                typ='INITIAL' if r['SUBMISSIONTYPE']=='13F-HR' else c.get('AMENDMENTTYPE','').strip().upper()
                if typ not in ('INITIAL','RESTATEMENT','NEW HOLDINGS'):
                    audit['unknown_amendment_type']+=1; continue
                filing=date_string(r['FILING_DATE'])
                if not filing: audit['invalid_filing_date']+=1; continue
                try: number=int(c.get('AMENDMENTNO') or 0)
                except ValueError: audit['invalid_amendment_number']+=1; continue
                groups[int(r['CIK']),p].append((filing,number,a,path,typ,name,c.get('FORM13FFILENUMBER','')))
    selected={}
    for (cik,p), filings in groups.items():
        chain=[]
        for f in sorted(filings,key=lambda x:x[:3]):
            if f[4] in ('INITIAL','RESTATEMENT'):
                audit['superseded_filings']+=len(chain); chain=[f]
            elif chain: chain.append(f)
            else: audit['additions_without_base']+=1
        for filing,number,a,path,typ,name,report_no in chain:
            selected[a]=(cik,p,name,typ,filing,number,report_no,path.name)
            audit['selected_'+typ.lower().replace(' ','_')]+=1
    return selected,dict(audit)
def integer(s):
    try: return int(s)
    except ValueError:
        d=Decimal(s)
        if not d.is_finite() or d!=d.to_integral_value(): raise ValueError()
        return int(d)
class QuarterWriter:
    def __init__(self, period):
        self.period=period; self.filings=[]; self.filing_map={}; self.securities=[]; self.security_map={}
        self.filing=array('I'); self.security=array('I'); self.shares=array('Q'); self.value=array('Q'); self.sk=array('Q'); self.total=0; self.skipped=Counter()
    def add(self,r,metadata):
        if r['SSHPRNAMTTYPE'].strip().upper()!='SH' or r.get('PUTCALL','').strip():
            self.skipped['options_or_principal']+=1; return
        issuer=r['NAMEOFISSUER'].strip(); cusip=r['CUSIP'].strip().upper()
        try:
            shares=integer(r['SSHPRNAMT']); value=integer(r['VALUE']); sk=int(r['INFOTABLE_SK'])
            if not (0<=shares<2**63 and 0<=value<2**63 and 0<=sk<2**63 and issuer and re.fullmatch(r'[A-Z0-9]{9}',cusip)): raise ValueError()
        except (ValueError,InvalidOperation,OverflowError):
            self.skipped['invalid_or_fractional']+=1; return
        a=r['ACCESSION_NUMBER']; f=self.filing_map.get(a)
        if f is None:
            f=len(self.filings); self.filing_map[a]=f; self.filings.append([a,*metadata])
        s=self.security_map.get((cusip,issuer))
        if s is None:
            s=len(self.securities); self.security_map[(cusip,issuer)]=s; self.securities.append([cusip,issuer])
        self.filing.append(f); self.security.append(s); self.shares.append(shares); self.value.append(value); self.sk.append(sk); self.total+=value
    def save(self,output,offset):
        p=self.period; n=len(self.value)
        if not n: return None
        delta=np.diff(np.asarray(self.sk).astype(np.int64),prepend=np.int64(0))
        if delta.min()>=-2**31 and delta.max()<2**31: delta=delta.astype(np.int32)
        def compact(a):
            a=np.asarray(a); return a.astype(np.uint16 if a.max()<65536 else np.uint32 if a.max()<2**32 else np.uint64)
        path=output/f'{p}.npz'
        np.savez_compressed(path,filing=compact(self.filing),security=compact(self.security),shares=compact(self.shares),value=compact(self.value),sk_delta=delta)
        (output/f'{p}.json').write_text(json.dumps({'period':p,'offset':offset,'filings':self.filings,'securities':self.securities},ensure_ascii=False),encoding='utf-8')
        return {'rows':n,'offset':offset,'total_value':self.total,'managers':len({f[1] for f in self.filings}),'securities':len({s[0] for s in self.securities}),'filings':len(self.filings),'skipped':dict(self.skipped),'file':path.name,'size_bytes':path.stat().st_size}
def prepare(archives,output=DATA,periods=PERIODS):
    output=Path(output); output.mkdir(parents=True,exist_ok=True); unique={}
    for path in sorted(map(Path,archives)):
        with path.open('rb') as f:
            h=hashlib.sha256()
            for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
        unique.setdefault(h.hexdigest(),path)
    archives=list(unique.values()); selected,audit=select_filings(archives,periods)
    print('Selected filings',len(selected),audit,flush=True); writers={p:QuarterWriter(p) for p in periods}
    for path in archives:
        print('Reading',path.name,flush=True)
        with ZipFile(path) as z:
            for r in rows(z,'INFOTABLE'):
                info=selected.get(r['ACCESSION_NUMBER'])
                if info and info[-1]==path.name: writers[info[1]].add(r,info)
    offset=0; results={}
    for p,w in writers.items():
        item=w.save(output,offset)
        if item: results[p]=item; offset+=item['rows']; print(p,item,flush=True)
    manifest={'source':'SEC Form 13F public holdings reports, full eligible lines from available archives','rows':offset,'periods':results,'missing_periods':[p for p in periods if p not in results],'amendments':audit,'archives':[{'name':p.name,'sha256':h} for h,p in unique.items()],'sampling':False,'scope':'Whole-share SH entries; excludes put/call options, principal amounts, invalid identifiers/values. Restatements replace earlier filings; additions supplement an available base. Later archive unavailable.'}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    from data.entity_totals import build
    build(output)
    return json.loads((output/'manifest.json').read_text())
if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('archives',nargs='+',type=Path); parser.add_argument('--output',type=Path,default=DATA); args=parser.parse_args(); print(json.dumps(prepare(args.archives,args.output),indent=2))
