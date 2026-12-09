import pandas as pd

def position(v):
    if pd.isna(v): return 'unavailable'
    if v==0: return 'flat'
    return f'net {"long" if v>0 else "short"} {abs(v)/1000:,.1f}k contracts'

def headline(asset, row, group):
    return f'CFTC: {asset} {group.lower()} {position(row.net)} (prev. {position(row.previous)})'
