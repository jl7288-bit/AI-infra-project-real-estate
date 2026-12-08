"""
app.py · THE APP ENGINE (you don't need to edit this file)

Turns a plain-English question into SQL, runs it on your MotherDuck tables,
and shows the answer, a chart when the rows suit one, and the SQL and rows behind it.

    question ──► Gemini writes SQL ──► guardrails check it ──► MotherDuck runs it
                 (reads your data dictionary)                       │
    answer ◄── Gemini explains the rows ◄───────────────────────────┘

You change the app through app.toml and docs/data_dictionary.md.
Run it in your Codespace with:   streamlit run app.py
"""
import json
import os
import re
import tomllib

import altair as alt
import duckdb
import pandas as pd
import requests
import streamlit as st
from app_visuals import map_points
from demo_queries import fixed_query, fixed_summary
from site_screen_ui import render_site_screen

DATABASE = "course"   # where pipeline.py publishes: course.main.<table>


# -----------------------------------------------------------------------------
# Settings and secrets
# -----------------------------------------------------------------------------
def read_toml(path):
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as e:
        st.error(f"There's a typo in {path}: {e}. Check quotes and brackets on that line.")
        st.stop()


def read_text(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return ""
    return re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()   # drop template notes


def secret(name):
    """Streamlit Cloud: the Secrets box. Codespace: a Codespaces secret."""
    try:
        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return os.environ.get(name, "").strip()


settings = read_toml("app.toml")
project = read_toml("project.toml")
TABLES = [t["name"] for t in project.get("tables", [])]
DICTIONARY = read_text("docs/data_dictionary.md")
MODELS = settings.get("models", ["gemini-3.5-flash-lite", "gemini-3.8-flash"])
MAX_ROWS = int(settings.get("max_rows", 200))


# -----------------------------------------------------------------------------
# MotherDuck: the same tables your pipeline publishes every morning
# -----------------------------------------------------------------------------
@st.cache_resource
def database():
    token = secret("MOTHERDUCK_TOKEN")
    os.environ["motherduck_token"] = token
    return duckdb.connect(f"md:{DATABASE}")


@st.cache_data(ttl=600)
def describe_tables():
    """Column names and types, read live from MotherDuck."""
    out = {}
    for t in TABLES:
        try:
            cols = database().sql(f"DESCRIBE {DATABASE}.main.{t}").fetchall()
            out[t] = [(c[0], c[1]) for c in cols]
        except Exception:
            out[t] = None          # in project.toml but not on MotherDuck yet
    return out


@st.cache_data(ttl=600)
def last_refresh():
    try:
        return database().sql(
            f"SELECT strftime(last_success, '%b %-d, %Y at %-I:%M %p UTC') "
            f"FROM {DATABASE}.main.pipeline_runs").fetchone()[0]
    except Exception:
        return None


# -----------------------------------------------------------------------------
# Gemini: one request in, one answer out
# -----------------------------------------------------------------------------
class AIError(Exception):
    pass


def ask_gemini(prompt, want_json=False):
    key = secret("GEMINI_API_KEY")
    config = {"temperature": 0}
    if want_json:
        config["responseMimeType"] = "application/json"
    last = None
    for model in MODELS:                       # try each model in app.toml, in order
        r = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": config},
            timeout=60)
        if r.status_code == 200:
            try:
                st.session_state["model_used"] = model
                return r.json()["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError):
                raise AIError("The AI sent back an empty answer. Try rewording the question.")
        if r.status_code == 429:
            raise AIError("The free AI tier is busy: too many questions this minute (or today). "
                          "Wait a minute and ask again.")
        if r.status_code in (400, 401, 403) and "API key" in r.text:
            raise AIError("Gemini didn't accept the key. Check GEMINI_API_KEY in your secrets.")
        last = f"{model}: HTTP {r.status_code}"
        if r.status_code not in (404, 400, 503):   # 404 = that model isn't available: try the next
            break
    if last and last.endswith("HTTP 503"):
        raise AIError("Gemini is temporarily unavailable. Try again shortly, or use the built-in Top 5, recent filings, or Site screening.")
    raise AIError(f"No AI model answered ({last}). Check the models list in app.toml.")


def schema_text():
    lines = []
    for t, cols in describe_tables().items():
        if cols:
            lines.append(f"{DATABASE}.main.{t}(" + ", ".join(f"{c} {ty}" for c, ty in cols) + ")")
    return "\n".join(lines)


def write_sql(question, error=None):
    prompt = f"""You write DuckDB SQL for a read-only question-answering app.

TABLES (the only tables you may use; always write the full name):
{schema_text()}

DATA DICTIONARY (what the tables and columns mean):
{DICTIONARY or "(none provided)"}

RULES:
- One SELECT statement only (WITH is fine). Never change data.
- Return at most {MAX_ROWS} rows; add ORDER BY so the most useful rows come first.
- Prefer a summary or analysis table when it already holds the answer.
- If these tables can't answer the question, don't guess: set "answerable" to false
  and say in "reason" what data would be needed.
{settings.get("extra_instructions", "").strip()}

QUESTION: {question}
"""
    if error:
        prompt += f"\nYour previous SQL failed with this error. Fix it:\n{error}\n"
    prompt += '\nReply with JSON only: {"answerable": true or false, "sql": "...", "reason": "..."}'
    text = ask_gemini(prompt, want_json=True)
    try:
        return json.loads(text.strip().removeprefix("```json").removesuffix("```"))
    except json.JSONDecodeError:
        raise AIError("The AI's reply wasn't in the expected format. Try asking again.")


def explain(question, sql, df):
    rows = df.head(50).to_csv(index=False) if len(df) else "(no rows)"
    prompt = f"""Answer the question in 1 to 3 plain-English sentences for a non-technical reader,
using ONLY the rows below. Include the key numbers. If there are no rows, say no matching data
was found. Don't mention SQL.

Interpretation rules:
A matching DOB NOW New Building filing does not prove current construction or permit validity.
No matching filing does not prove there is no development plan.
The latest filing status is not a consolidated project status. Conflicting source statuses must be reported as unresolved; do not choose a status.
FAR gap and area proxy are preliminary screening indicators, not verified air rights or buildable area.

QUESTION: {question}
ROWS ({len(df)} total, first 50 shown):
{rows}"""
    return ask_gemini(prompt).strip()


# -----------------------------------------------------------------------------
# Guardrails: the AI's SQL is checked before it touches your data
# -----------------------------------------------------------------------------
BLOCKED = r"\b(insert|update|delete|drop|create|alter|attach|detach|copy|export|import|install|" \
          r"load|pragma|set|call|truncate|grant|checkpoint|vacuum)\b"
BLOCKED_FUNCTIONS = r"\b(read_\w+|glob|query_table|sniff_csv|getenv)\s*\("


def guard(sql):
    """Returns (safe_sql, None) or (None, the reason it was blocked)."""
    s = (sql or "").strip().rstrip(";").strip()
    no_strings = re.sub(r"'[^']*'", "''", s)           # ignore words inside 'text values'
    if not s:
        return None, "The AI didn't write any SQL."
    if ";" in no_strings:
        return None, "Blocked: more than one statement."
    if not re.match(r"(?is)^\s*(select|with)\b", s):
        return None, "Blocked: only SELECT questions are allowed."
    if re.search(BLOCKED, no_strings, re.I):
        return None, "Blocked: the SQL tried to change or load data."
    if re.search(BLOCKED_FUNCTIONS, no_strings, re.I):
        return None, "Blocked: the SQL tried to read files or settings."
    return f"SELECT * FROM (\n{s}\n) AS answer LIMIT {MAX_ROWS}", None


def run(sql):
    con = database().cursor()
    con.execute("BEGIN TRANSACTION")       # a second safety net: nothing is ever saved
    try:
        return con.sql(sql).df()
    finally:
        con.execute("ROLLBACK")


def answer(question):
    preset = fixed_query(question)
    if preset is not None:
        sql, kind = preset
        try:
            df = run(sql)
        except duckdb.Error:
            return {"question": question, "status": "error",
                    "text": "The published data could not be queried. Try again shortly."}
        return {"question": question, "status": "ok", "sql": sql, "rows": df,
                "text": fixed_summary(kind, len(df)), "fixed_query": True}
    if not secret("GEMINI_API_KEY"):
        raise AIError("Custom questions need a Gemini key. The built-in Top 5 and recent filings work without it.")
    plan = write_sql(question)
    if not plan.get("answerable", True) or not plan.get("sql"):
        return {"question": question, "status": "cannot",
                "text": plan.get("reason") or "This data can't answer that question."}
    for attempt in (1, 2):                 # if the SQL fails, the AI gets one try to fix it
        safe, blocked = guard(plan.get("sql"))
        if blocked:
            return {"question": question, "status": "blocked", "text": blocked, "sql": plan.get("sql")}
        try:
            df = run(safe)
            break
        except duckdb.Error as e:
            if attempt == 2:
                return {"question": question, "status": "error", "sql": plan.get("sql"),
                        "text": f"The SQL didn't run: {str(e).splitlines()[0]}"}
            plan = write_sql(question, error=f"{plan.get('sql')}\n{e}")
    try:
        summary = explain(question, plan["sql"], df)
    except (AIError, requests.RequestException):
        summary = f"The query returned {len(df)} rows. The AI summary is unavailable; see the results below."
    return {"question": question, "status": "ok", "sql": plan["sql"], "rows": df,
            "text": summary, "fixed": attempt == 2}



# -----------------------------------------------------------------------------
# Charts: drawn from the same rows, so they stay traceable to the SQL
# -----------------------------------------------------------------------------
def chart_for(df):
    """A line chart for dates, a bar chart for categories, or None."""
    if df is None or len(df) < 2:
        return None
    df = df.copy()
    nums = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c]) and c.lower() not in ("latitude", "longitude", "lat", "lon", "lng", "bbl", "bin", "block", "lot", "screening_rank")]
    dates = []
    for c in df.columns:
        if c in nums:
            continue
        if pd.api.types.is_datetime64_any_dtype(df[c]):
            dates.append(c)
        elif df[c].dtype == object and len(df[c].dropna()) and all(hasattr(v, "year") and hasattr(v, "month") for v in df[c].dropna().head(20)):
            df[c] = pd.to_datetime(df[c]); dates.append(c)
    cats = [c for c in df.columns if c not in nums and c not in dates]
    if not nums:
        return None
    y = nums[0]
    if dates:
        x = dates[0]
        enc = dict(x=alt.X(x, title=x), y=alt.Y(y, title=y), tooltip=list(df.columns))
        series = [c for c in cats if 1 < df[c].nunique() <= 8]
        if series:
            enc["color"] = alt.Color(series[0], title=series[0])
        return alt.Chart(df).mark_line(point=True).encode(**enc).properties(width="container", height=280)
    if cats and len(df) <= 30:
        x = cats[0]
        return (alt.Chart(df).mark_bar().encode(
                    x=alt.X(x, sort=None, title=x), y=alt.Y(y, title=y), tooltip=list(df.columns))
                .properties(width="container", height=280))
    return None

# -----------------------------------------------------------------------------
# The page
# -----------------------------------------------------------------------------
st.set_page_config(page_title=settings.get("title", "Ask the data"), page_icon="💬", layout="centered")
st.title(settings.get("title", "Ask the data"))
if settings.get("description"):
    st.write(settings["description"])

missing = [n for n in ("MOTHERDUCK_TOKEN",) if not secret(n)]
if missing:
    st.error("Missing secret: " + ", ".join(missing) + ". On Streamlit Cloud: share.streamlit.io → "
             "your app's ⋮ → Settings → Secrets. In a Codespace: add it as a Codespaces secret, then restart.")
    st.stop()
if not TABLES:
    st.error("No tables found. app.py reads the [[tables]] list in project.toml.")
    st.stop()

try:
    found = describe_tables()
except Exception as e:
    st.error(f"Couldn't reach MotherDuck: {e}. Check MOTHERDUCK_TOKEN.")
    st.stop()
if not any(found.values()):
    st.error("None of your tables are on MotherDuck yet. Run your pipeline (GitHub Actions → "
             "Run workflow) and reload this page.")
    st.stop()

refreshed = last_refresh()
st.caption(f"Data refreshed {refreshed} by a daily pipeline." if refreshed else
           "Refresh time unknown: has your pipeline published yet?")

with st.sidebar:
    st.header("About this data")
    st.write("Answers come only from these tables:")
    for t, cols in found.items():
        st.write(f"- `{t}`" + ("" if cols else " (not on MotherDuck yet)"))
    st.write("Every answer shows the SQL and rows behind it, so you can check it.")
    if DICTIONARY:
        with st.expander("Data dictionary"):
            st.markdown(DICTIONARY)
    st.caption(f"AI model: {st.session_state.get('model_used', MODELS[0])}. Free tier: questions "
               "and table descriptions are sent to Google. Public data only.")

view = st.radio("Explore", ("Site screening", "Ask the data"), horizontal=True)
if view == "Site screening":
    con = database().cursor()
    try:
        render_site_screen(con)
    except duckdb.Error:
        st.error("The parcel screening tables could not be queried. Check the latest data refresh.")
    finally:
        con.close()
    st.stop()

if "history" not in st.session_state:
    st.session_state.history = []

st.write("**Try one:**")
cols = st.columns(2)
clicked = None
for i, q in enumerate(settings.get("examples", [])[:6]):
    if cols[i % 2].button(q, key=f"example{i}"):
        clicked = q

question = st.chat_input("Ask a question about this data") or clicked
if question:
    spinner = "Reading published data…" if fixed_query(question) else "Writing SQL, running it, reading the rows…"
    with st.spinner(spinner):
        try:
            st.session_state.history.insert(0, answer(question))
        except (AIError, requests.RequestException) as e:
            message = str(e) if isinstance(e, AIError) else "The AI connection is temporarily unavailable."
            st.session_state.history.insert(0, {"question": question, "status": "ai", "text": message})

for item in st.session_state.history:
    st.divider()
    st.subheader(item["question"])
    if item["status"] == "ok":
        st.success(item["text"])
        points = map_points(item.get("rows"))
        if points is not None:
            if points.empty:
                st.info("These results have no valid map coordinates. The table remains available below.")
            else:
                st.map(points, latitude="latitude", longitude="longitude")
                st.caption(f"{len(points)} distinct locations from {len(item['rows'])} returned rows. "
                           f"Results are limited to {MAX_ROWS} rows; this is not a complete inventory. "
                           "Points are approximate tax-lot locations, not boundaries. "
                           "Missing or invalid coordinates are omitted from the map.")
        elif not item.get("fixed_query"):
            pic = chart_for(item.get("rows"))
            if pic is not None:
                st.altair_chart(pic)
                st.caption("Chart drawn from the rows below, not by the AI.")
    elif item["status"] == "cannot":
        st.warning("This data can't answer that. " + item["text"])
    else:
        st.error(item["text"])
    if item.get("sql"):
        with st.expander("How this answer was made", expanded=item is st.session_state.history[0]):
            if item.get("fixed_query"):
                st.write("**1. Built-in SQL query**")
            else:
                st.write("**1. The SQL the AI wrote**" + (" (it fixed its first try)" if item.get("fixed") else ""))
            st.code(item["sql"], language="sql")
            if "rows" in item:
                st.write(f"**2. The rows it returned** ({len(item['rows'])})")
                st.dataframe(item["rows"], hide_index=True)
