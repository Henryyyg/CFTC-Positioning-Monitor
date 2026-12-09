# CFTC Positioning Monitor
Install: `pip install -r requirements.txt`
Run: `streamlit run CFTC_monitor.py`
Source: https://publicreporting.cftc.gov/stories/s/r4w3-av2u

Market codes are initial candidates, not live-validated. Check official market names displayed in the dashboard, especially Brent and equities. No aggregation across overlapping contracts. USD Index is not aggregate USD positioning. Missing report dates are not forward-filled. Refresh clears cached API data; no background scheduler. Percentiles use rolling observations of net/open interest, including the current observation. The app does not provide price overlays or aggregate USD notional positioning.
