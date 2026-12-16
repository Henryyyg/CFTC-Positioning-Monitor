import pandas as pd
import plotly.express as px
import streamlit as st
from contracts import ASSETS
from cftc_data import load, calculate, GROUPS, CODE
from headlines import headline

st.set_page_config(page_title='CFTC Positioning Monitor',layout='wide')
st.title('CFTC Positioning Monitor')
st.caption('Source: CFTC | Positions as of report date, normally Tuesday; publication normally Friday 15:30 ET.')
page=st.sidebar.radio('Page',['Overview',*ASSETS])
combined=st.sidebar.radio('Coverage',['Futures only','Futures + options'])=='Futures + options'
legacy=st.sidebar.toggle('Legacy report (commercial / non-commercial)',value=True)
if st.sidebar.button('Refresh CFTC data'): st.cache_data.clear(); st.rerun()
period=st.sidebar.selectbox('Chart history',['3m','6m','1yr','3yr','5yr','10yr','Max'],index=2)
selected=ASSETS if page=='Overview' else {page:ASSETS[page]}
date_slot = st.container()
st.subheader('Positioning summary')
st.caption('Percentiles and Z-scores use net positioning as a share of open interest. Percentiles require full observation windows. Missing values are not zero.')
categories = ['Equities', 'Treasuries', 'Commodities', 'FX'] if page == 'Overview' else [page]
panels = dict(zip(categories, st.tabs(categories))) if page == 'Overview' else {page: st.container()}
histories={}; groups={}; errors=[]
for category,assets in selected.items():
    report='Legacy' if legacy else ('Disaggregated' if category=='Commodities' else 'Financial')
    group=panels[category].selectbox('Trader group',list(GROUPS[report]),key=category+report)
    try:
        with st.spinner(f'Loading {category}...'):
            raw=load(report,combined,tuple(assets.values()))
        for name,code in assets.items():
            if raw.empty or not (raw[CODE]==code).any(): errors.append(f'{name}: no data for code {code}'); continue
            try:
                d=calculate(raw[raw[CODE]==code],report,group)
                histories[name]=d; groups[name]=group
            except Exception as e: errors.append(f'{name}: {e}')
    except Exception as e: errors.append(f'{category}: {e}')
for e in errors: st.warning(e)
if not histories: st.stop()
dates=sorted(set().union(*(set(d.date) for d in histories.values())),reverse=True)
asof=date_slot.selectbox('Position reporting date',dates,format_func=lambda x:x.strftime('%d %b %Y'))
rows=[]; headlines=[]
for name,d in histories.items():
    match=d[d.date==asof]
    if match.empty: st.warning(f'{name}: no observation on selected date'); continue
    r=match.iloc[0]
    rows.append({'Asset':name,'CFTC market':r.market_and_exchange_names,'Code':r[CODE],'Trader group':groups[name],'Longs':r.long,'Shorts':r.short,'Net':r.net,'Weekly change':r.delta_net,'Long change':r.delta_long,'Short change':r.delta_short,'4w change':r.change_4w,'13w change':r.change_13w,'Open interest':r.oi,'Net / OI %':r.net_oi,'1yr percentile':r.p52,'3yr percentile':r.p156,'5yr percentile':r.p260,'1yr Z-score':r.z52})
    headlines.append(headline(name,r,groups[name]))
summary=pd.DataFrame(rows)
def show_positioning_table(frame):
    visible = frame.drop(columns=['CFTC market','Code','Trader group'],errors='ignore')
    contract_cols = ['Longs','Shorts','Net','Weekly change','Long change','Short change','4w change','13w change','Open interest']
    change_cols = ['Weekly change','Long change','Short change','4w change','13w change']
    percent_cols = ['Net / OI %','1yr percentile','3yr percentile','5yr percentile']
    formats = {c: '{:,.0f}' for c in contract_cols}
    formats.update({c: '{:.1f}%' for c in percent_cols})
    formats['1yr Z-score'] = '{:.2f}'
    def change_color(value):
        if pd.isna(value) or value == 0:
            return ''
        return 'color: #16a34a' if value > 0 else 'color: #dc2626'
    styled = visible.style.format({c: fmt for c, fmt in formats.items() if c in visible.columns}, na_rep='—')
    present_changes = [c for c in change_cols if c in visible.columns]
    if present_changes:
        styled = styled.map(change_color, subset=present_changes)
    st.dataframe(styled,hide_index=True,use_container_width=True,
                 column_config={'Asset': st.column_config.TextColumn('Asset', pinned=True)})

if page == 'Overview':
    for category, tab in panels.items():
        with tab:
            if summary.empty:
                st.info('No positioning data available for this asset class on the selected date.')
            else:
                category_summary = summary[summary['Asset'].isin(ASSETS[category])]
                if category_summary.empty:
                    st.info('No positioning data available for this asset class on the selected date.')
                else:
                    show_positioning_table(category_summary)
else:
    with panels[page]:
        show_positioning_table(summary)
st.download_button('Download summary CSV',summary.to_csv(index=False),'cftc_summary.csv','text/csv')
if not summary.empty:
    st.plotly_chart(px.bar(summary,x='Asset',y='1yr percentile',color='Trader group',range_y=[0,100]),use_container_width=True)
    name=st.selectbox('Individual asset',summary.Asset.tolist())
    d=histories[name]; d=d[d.date<=asof].copy()
    months={'3m':3,'6m':6,'1yr':12,'3yr':36,'5yr':60,'10yr':120}
    if period!='Max': d=d[d.date>=asof-pd.DateOffset(months=months[period])]
    r=d.iloc[-1]
    st.subheader(name+' | '+groups[name])
    st.caption(f'{r.market_and_exchange_names} | CFTC code {r[CODE]} | {r.get("contract_units", "") }')
    cols=st.columns(4)
    for c,label,value in zip(cols,['Net position','Weekly change','Gross longs','Gross shorts'],[r.net,r.delta_net,r.long,r.short]): c.metric(label,'N/A' if pd.isna(value) else f'{value:,.0f}')
    for fields,title in [(['net'],'Net positioning (contracts)'),(['long','short'],'Gross long and short positions'),(['net_oi'],'Net positioning / open interest (%)'),(['oi'],'Open interest')]:
        st.plotly_chart(px.line(d,x='date',y=fields,title=title),use_container_width=True)
    st.plotly_chart(px.bar(d,x='date',y='delta_net',title='Weekly net change'),use_container_width=True)
    st.download_button('Download asset history',d.to_csv(index=False),'cftc_history.csv','text/csv')
st.subheader('Headline generator')
st.code('\n'.join(headlines),language=None)
st.caption('Treasury futures shorts may reflect basis trades rather than outright bearish bets. Contract mappings should be checked against the displayed official market names before publication.')
