import requests
import pandas as pd
import streamlit as st
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

DATASETS = {'Legacy':('6dca-aqww','jun7-fc8e'),'Financial':('gpe5-46if','yw9f-hn96'),'Disaggregated':('72hh-3qpy','kh3c-gbw2')}
GROUPS = {
 'Legacy': {'Non-commercial':('noncomm_positions_long_all','noncomm_positions_short_all'),'Commercial':('comm_positions_long_all','comm_positions_short_all'),'Non-reportable':('nonrept_positions_long_all','nonrept_positions_short_all')},
 'Financial': {'Leveraged funds':('lev_money_positions_long','lev_money_positions_short'),'Asset managers':('asset_mgr_positions_long','asset_mgr_positions_short'),'Dealers':('dealer_positions_long_all','dealer_positions_short_all'),'Other reportables':('other_rept_positions_long','other_rept_positions_short'),'Non-reportable':('nonrept_positions_long_all','nonrept_positions_short_all')},
 'Disaggregated': {'Managed money':('m_money_positions_long_all','m_money_positions_short_all'),'Producers':('prod_merc_positions_long','prod_merc_positions_short'),'Swap dealers':('swap_positions_long_all','swap__positions_short_all'),'Other reportables':('other_rept_positions_long','other_rept_positions_short')}
}
DATE='report_date_as_yyyy_mm_dd'
CODE='cftc_contract_market_code'
BASE='https://publicreporting.cftc.gov'

@st.cache_data(ttl=300, show_spinner=False)
def load(report, combined, codes):
    dataset=DATASETS[report][int(combined)]
    session=requests.Session()
    session.mount('https://',HTTPAdapter(max_retries=Retry(total=3,backoff_factor=1,status_forcelist=[429,500,502,503,504])))
    rows=[]
    where=CODE+' in ('+','.join("'"+c+"'" for c in codes)+')'
    for offset in range(0,200000,5000):
        r=session.get(f'{BASE}/resource/{dataset}.json',params={'$where':where,'$order':DATE+' ASC,id ASC','$limit':5000,'$offset':offset},timeout=60)
        r.raise_for_status(); batch=r.json(); rows.extend(batch)
        if len(batch)<5000: break
    else: raise RuntimeError('API pagination limit reached')
    df=pd.DataFrame(rows)
    if df.empty: return df
    df['date']=pd.to_datetime(df[DATE]).dt.normalize()
    if df.duplicated([CODE,'date']).any(): raise ValueError('Duplicate market/date rows from CFTC')
    return df

def calculate(df, report, group):
    long,short=GROUPS[report][group]
    df=df.copy().sort_values('date')
    # Resolve known schema spelling variants without guessing values.
    for target,field in [('long',long),('short',short),('oi','open_interest_all')]:
        candidates=[field,field.replace('swap__','swap_'),field+'_all',field.removesuffix('_all')]
        found=next((c for c in candidates if c in df),None)
        if found is None: raise ValueError(f'Missing CFTC field: {field}')
        df[target]=pd.to_numeric(df[found],errors='coerce')
    df['net']=df.long-df.short
    df['net_oi']=100*df.net/df.oi.where(df.oi>0)
    for col in ['long','short','net','oi']:
        df['delta_'+col]=df[col].diff().where(df.date.diff().dt.days.between(5,9))
    df['previous']=df.net.shift().where(df.date.diff().dt.days.between(5,9))
    for n in [4,13]:
        df[f'change_{n}w']=df.net-df.set_index('date').net.reindex(df.date-pd.Timedelta(weeks=n)).to_numpy()
    for n in [52,156,260]:
        roll=df.net_oi.rolling(n,min_periods=n)
        df[f'p{n}']=roll.rank(pct=True)*100
    roll=df.net_oi.rolling(52,min_periods=52)
    df['z52']=(df.net_oi-roll.mean())/roll.std().replace(0,float('nan'))
    return df
