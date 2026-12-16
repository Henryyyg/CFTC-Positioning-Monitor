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
with st.expander('How to interpret percentiles and Z-scores'):
    st.markdown("""
**What is being measured?** Net positioning (longs minus shorts) as a percentage of total open interest, for the selected trader group and report type.

**1yr, 3yr and 5yr percentiles** rank the selected week's net positioning against the last 52, 156 and 260 weekly observations respectively, including the selected week.

| Percentile | Interpretation |
| --- | --- |
| 95% or above | Near historical highs in net positioning |
| 80%–95% | Elevated net positioning |
| Around 50% | Near the historical median |
| 5%–20% | Depressed net positioning |
| 5% or below | Near historical lows in net positioning |

For example, a 1yr percentile of 95% and a 5yr percentile of 60% suggest positioning is elevated relative to the past year but less unusual over a longer horizon.

**1yr Z-score** measures how many standard deviations net positioning is above or below its 52-observation average. It uses the sample standard deviation.

| Z-score | Interpretation |
| --- | --- |
| +2 or above | Unusually high net positioning |
| +1 | One standard deviation above average |
| 0 | In line with the historical mean |
| -1 | One standard deviation below average |
| -2 or below | Unusually low net positioning |

**Why use both?** Percentiles measure historical rank; Z-scores measure the magnitude of the deviation relative to historical variability. A high percentile or positive Z-score does not necessarily mean traders are net long: they may simply be less net short than usual.

**Market implications:** Extreme positioning can flag potential vulnerability to unwinds or short squeezes, but is not a reversal signal. Commercial positions often reflect hedging, and Treasury leveraged fund shorts can reflect basis trades rather than outright directional bets.

**Table colours:** Dark blue highlights percentiles of 95% or above or Z-scores of +2 or above; light blue highlights percentiles from 80% to below 95% or Z-scores from +1 to below +2. Dark orange highlights percentiles of 5% or below or Z-scores of -2 or below; light orange highlights percentiles above 5% through 20% or Z-scores above -2 through -1. Each statistic is coloured independently. Green and red still indicate positive and negative changes.

These thresholds are illustrative screening guides, not probabilities or trading signals. Missing values indicate insufficient valid history or an undefined statistic. CFTC positions are normally measured on Tuesday and published on Friday.
""")
    st.markdown('**Colour key**')
    legend = pd.DataFrame([
        ['Extreme high','≥95%','≥+2.00'],
        ['Elevated','80% to <95%','+1.00 to <+2.00'],
        ['Normal range','>20% to <80%','>-1.00 to <+1.00'],
        ['Depressed','>5% to 20%','>-2.00 to -1.00'],
        ['Extreme low','≤5%','≤-2.00'],
    ], columns=['Positioning','Percentile','Z-score'])
    legend_colors = {
        0: 'background-color: #1d4ed8; color: #ffffff; font-weight: bold',
        1: 'background-color: #dbeafe; color: #1e40af',
        2: '',
        3: 'background-color: #ffedd5; color: #9a3412',
        4: 'background-color: #c2410c; color: #ffffff; font-weight: bold',
    }
    st.dataframe(legend.style.apply(lambda row: [legend_colors[row.name]] * len(row), axis=1),
                 hide_index=True, use_container_width=True)
with st.expander('Understanding trader groups: commercial vs non-commercial'):
    st.markdown("""
**Legacy report**

| Trader group | What it shows |
| --- | --- |
| Commercial | Reportable traders classified as commercial hedgers in the relevant market. Positions often offset business or financial exposures. |
| Non-commercial | Other reportable traders, often funds and speculative investors. Useful for monitoring speculative sentiment and crowded positioning. |
| Non-reportable | Positions below reporting thresholds, calculated as the residual of total open interest less reportable positions. |

**Commercial examples:** An oil producer may short WTI futures to lock in selling prices; a financial institution may short Treasury futures to hedge interest rate exposure; a company may use FX futures to hedge currency risk. Commercial shorts do not necessarily imply a bearish price outlook.

**Non-commercial positioning:** A historically high net position can indicate crowded speculative exposure and potential vulnerability to an unwind. However, non-commercial positions can also reflect spreads, hedges or relative-value strategies rather than outright directional bets.

**More detailed reports:** Turn off the Legacy report toggle to access Traders in Financial Futures (TFF) for equities, Treasuries and FX, or the Disaggregated report for commodities.

| Asset class | Useful starting point | Additional context |
| --- | --- | --- |
| Equities | Non-commercial (Legacy) | Asset managers and leveraged funds (TFF) |
| Treasuries | Leveraged funds (TFF) | Asset managers (TFF) |
| Commodities | Managed money (Disaggregated) | Commercial (Legacy), producers and swap dealers (Disaggregated) |
| FX | Non-commercial (Legacy) | Leveraged funds (TFF) |

**Treasury basis trade caveat:** Leveraged funds may short Treasury futures while holding cash Treasuries. Large futures shorts therefore need not indicate an outright bearish rates view.

Trader classifications are market-specific and differ between report types. Non-commercial is not identical to leveraged funds or managed money, and commercial is not identical to producers or dealers. COT data show aggregate futures positioning (or futures and options combined, depending on coverage), not traders' complete portfolios or intentions.
""")
categories = ['Equities', 'Treasuries', 'Commodities', 'FX'] if page == 'Overview' else [page]
tab_names = ['All', *categories] if page == 'Overview' else categories
panels = dict(zip(tab_names, st.tabs(tab_names))) if page == 'Overview' else {page: st.container()}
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
    def positioning_color(value, high, elevated, depressed, low):
        if pd.isna(value):
            return ''
        if value >= high:
            return 'background-color: #1d4ed8; color: #ffffff; font-weight: bold'
        if value >= elevated:
            return 'background-color: #dbeafe; color: #1e40af'
        if value <= low:
            return 'background-color: #c2410c; color: #ffffff; font-weight: bold'
        if value <= depressed:
            return 'background-color: #ffedd5; color: #9a3412'
        return ''
    percentile_cols = [c for c in ['1yr percentile','3yr percentile','5yr percentile'] if c in visible.columns]
    if percentile_cols:
        styled = styled.map(lambda v: positioning_color(v,95,80,20,5), subset=percentile_cols)
    if '1yr Z-score' in visible.columns:
        styled = styled.map(lambda v: positioning_color(v,2,1,-1,-2), subset=['1yr Z-score'])
    st.dataframe(styled,hide_index=True,use_container_width=True,
                 column_config={'Asset': st.column_config.TextColumn('Asset', pinned=True)})

if page == 'Overview':
    with panels['All']:
        st.caption('Trader groups follow the selections in each asset class tab.')
        if summary.empty:
            st.info('No positioning data available on the selected date.')
        else:
            st.caption(' | '.join(f'{category}: {next((groups[name] for name in ASSETS[category] if name in groups), "No data")}' for category in categories))
            show_positioning_table(summary)
    for category in categories:
        tab = panels[category]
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
