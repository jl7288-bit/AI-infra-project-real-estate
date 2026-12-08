"""Streamlit interface for the fixed parcel screening workflow."""
import pandas as pd
import streamlit as st

from site_screen import (
    CANDIDATES_SQL, NEARBY_SQL, USE_SCENARIOS, candidate_rows, nearby_rows,
)

CANDIDATE_LABELS = {
    "address": "PLUTO address", "bbl": "BBL", "zonedist1": "Primary zoning",
    "lotarea": "Lot area (sf)", "builtfar": "Built FAR", "reference_far": "Reference FAR",
    "far_gap": "FAR gap", "positive_gap_area_proxy_sqft": "Gap area proxy (sf)",
}
NEARBY_LABELS = {
    "address": "Filing address", "bbl": "BBL", "job_filing_number": "Filing ID",
    "filing_date": "First filing date", "reported_status": "Reported status",
    "distance_m": "Distance (m)",
}


def _number(value, precision=0):
    return f"{value:,.{precision}f}" if pd.notna(value) else "Unknown"


def _text(value):
    return str(value) if pd.notna(value) else "Unknown"


def render_site_screen(con):
    st.subheader("Find lots worth a closer look")
    st.write("Rank parcels in one FAR scenario, pick a lot, and see what has been filed nearby.")
    filters = st.columns(3)
    scenario = filters[0].selectbox("FAR scenario", list(USE_SCENARIOS),
                                    format_func=USE_SCENARIOS.get)
    radius = filters[1].selectbox("Search radius", (250, 500, 1000), index=1,
                                  format_func=lambda m: f"{m:,} m")
    months = filters[2].selectbox("Filing window", (12, 24, 36), index=1,
                                  format_func=lambda m: f"Past {m} months")
    no_match_only = st.checkbox("Only lots without a matching DOB NOW New Building filing",
                                value=True)
    rows = candidate_rows(con, scenario, no_match_only)
    if rows.empty:
        st.info("No lots in this selection have a positive FAR gap and a usable lot area.")
        return

    st.markdown("**1 · Screening results**")
    st.caption(f"Showing up to 25 lots ranked by {USE_SCENARIOS[scenario].lower()} gap area proxy.")
    st.dataframe(rows[list(CANDIDATE_LABELS)].rename(columns=CANDIDATE_LABELS),
                 hide_index=True, height=250,
                 column_config={
                     "Lot area (sf)": st.column_config.NumberColumn(format="%.0f"),
                     "Built FAR": st.column_config.NumberColumn(format="%.2f"),
                     "Reference FAR": st.column_config.NumberColumn(format="%.2f"),
                     "FAR gap": st.column_config.NumberColumn(format="%+.2f"),
                     "Gap area proxy (sf)": st.column_config.NumberColumn(format="%.0f"),
                 })

    st.markdown("**2 · Target parcel**")
    by_bbl = rows.set_index("bbl", drop=False)
    selected_bbl = st.selectbox(
        "Select a target parcel", by_bbl.index.tolist(),
        format_func=lambda bbl: f"{_text(by_bbl.at[bbl, 'address'])} · BBL {bbl}",
    )
    lot = by_bbl.loc[selected_bbl]
    st.markdown(f"#### {_text(lot['address'])}")
    st.caption(f"BBL {lot['bbl']}  ·  Primary zoning: {_text(lot['zonedist1'])}  ·  "
               f"PLUTO {_text(lot['version'])}")
    for col, (label, value) in zip(st.columns(4), (
        ("Lot area", f"{_number(lot['lotarea'])} sf"),
        ("Built FAR", _number(lot["builtfar"], 2)),
        ("Reference FAR", _number(lot["reference_far"], 2)),
        ("FAR gap", f"+{_number(lot['far_gap'], 2)}"),
    )):
        col.metric(label, value)
    st.write(f"**Gap area proxy: {_number(lot['positive_gap_area_proxy_sqft'])} sf** "
             "· (reference FAR − built FAR) × lot area")
    st.caption(f"Existing building area: {_number(lot['bldgarea'])} sf  ·  "
               f"PLUTO land use code: {_text(lot['landuse'])}  ·  "
               f"Building class: {_text(lot['bldgclass'])}")
    if pd.notna(lot["landmark"]) or pd.notna(lot["histdist"]):
        st.caption(f"Landmark: {_text(lot['landmark'])}  ·  "
                   f"Historic district: {_text(lot['histdist'])}")
    if lot["has_nb_filing"]:
        filed_on = lot["latest_nb_filing_date"]
        date_label = str(pd.Timestamp(filed_on).date()) if pd.notna(filed_on) else "date unknown"
        st.caption(f"On this lot: {_number(lot['nb_filing_count'])} distinct filing IDs. "
                   f"Latest filing: {_text(lot['latest_nb_filing_number'])} ({date_label}); "
                   f"reported status: {_text(lot['latest_nb_filing_status'])}.")
    else:
        st.caption("No matching New Building filing in this DOB NOW snapshot. Other filings or plans may exist.")
    st.caption("The gap is a screening estimate. Confirm zoning, buildable area and any air rights separately.")

    st.markdown("**3 · Nearby New Building filings**")
    if pd.isna(lot["latitude"]) or pd.isna(lot["longitude"]):
        st.info("This target has no usable PLUTO coordinates. Nearby distance cannot be calculated.")
        return

    filings = nearby_rows(con, selected_bbl, radius, months)
    st.caption(f"Other tax lots within {radius:,} m, using straight-line distance. "
               f"Up to 10 filings first observed in the past {months} months, nearest first. "
               "Only filings that match PLUTO lots with usable coordinates are included.")
    if filings.empty:
        st.info("No matching nearby New Building filings in this window. Try a larger radius or a longer time window.")
    else:
        points = filings[["bbl", "latitude", "longitude"]].drop_duplicates(subset=["bbl"])
        points = points.assign(marker_color="#267B77", marker_size=22)
        target = pd.DataFrame([{
            "bbl": selected_bbl, "latitude": lot["latitude"], "longitude": lot["longitude"],
            "marker_color": "#D67632", "marker_size": 42,
        }])
        st.map(pd.concat([points, target], ignore_index=True), latitude="latitude",
               longitude="longitude", color="marker_color", size="marker_size", height=360)
        st.caption("Orange: target parcel. Teal: lots with returned filings. Points show approximate tax-lot positions.")
        st.dataframe(filings[list(NEARBY_LABELS)].rename(columns=NEARBY_LABELS),
                     hide_index=True,
                     column_config={"Distance (m)": st.column_config.NumberColumn(format="%.0f")})
        st.caption("A nearby filing is a case for follow-up; it does not confirm approval, construction or comparable development rights.")
    with st.expander("How the screening and nearby results were made"):
        st.write("Candidate lots · parameters:", [scenario, no_match_only])
        st.code(CANDIDATES_SQL, language="sql")
        st.write("Nearby filings · parameters:", [selected_bbl, radius, months])
        st.code(NEARBY_SQL, language="sql")
