"""Map coordinates derived only from query-result rows."""
import pandas as pd

def map_points(df):
    """None means no coordinate columns; an empty frame means no valid locations."""
    if df is None:
        return None
    names = {str(c).lower(): c for c in df.columns}
    lat = next((names[n] for n in ("latitude", "lat") if n in names), None)
    lon = next((names[n] for n in ("longitude", "lon", "lng") if n in names), None)
    if lat is None or lon is None:
        return None
    points = pd.DataFrame({
        "latitude": pd.to_numeric(df[lat], errors="coerce"),
        "longitude": pd.to_numeric(df[lon], errors="coerce"),
    })
    # This app covers Manhattan; reject zero, reversed and implausible NYC coordinates.
    valid = points.latitude.between(40.45, 40.95) & points.longitude.between(-74.30, -73.65)
    return points.loc[valid].drop_duplicates().reset_index(drop=True)
