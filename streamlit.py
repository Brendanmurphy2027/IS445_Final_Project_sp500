from pathlib import Path
import altair as alt
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Five Years on Wall Street", page_icon="📈", layout="centered")

HERE = Path(__file__).parent
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={}"
BLUE, RED, ORANGE = "#1f4e79", "#c0392b", "#d68910"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
W = 620

@st.cache_data
def load_sp500():
    df = pd.read_csv(HERE / "SP500.csv", parse_dates=["observation_date"])
    df = df.rename(columns={"observation_date": "date", "SP500": "close"})
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df.dropna().reset_index(drop=True)
    df["year"] = df["date"].dt.year
    df["month_num"] = df["date"].dt.month
    df["month"] = df["month_num"].apply(lambda m: MONTHS[m - 1])
    df["label"] = df["month"] + " " + df["year"].astype(str)
    return df


@st.cache_data
def make_monthly(df):
    m = (df.groupby(["year", "month_num", "month", "label"], as_index=False)
           .agg(first_close=("close", "first"),
                last_close=("close", "last"),
                trading_days=("close", "size")))
    m["start"] = m["last_close"].shift(1).fillna(m["first_close"])
    m["return_pct"] = (((m["last_close"] / m["start"]) - 1) * 100).round(2)
    m["partial"] = False
    m.loc[m.index[0], "partial"] = True
    m.loc[m.index[-1], "partial"] = True
    return m


@st.cache_data(ttl=60 * 60 * 24, show_spinner=False)
def load_fred(series_id):
    for src in (FRED_URL.format(series_id), HERE / "data" / f"{series_id}.csv"):
        try:
            if isinstance(src, str):
                d = pd.read_csv(src, storage_options={"User-Agent": "Mozilla/5.0"})
            else:
                d = pd.read_csv(src)
            d.columns = ["date", "value"]
            d["date"] = pd.to_datetime(d["date"])
            d["value"] = pd.to_numeric(d["value"], errors="coerce")
            return d.dropna().reset_index(drop=True)
        except Exception:
            continue
    return None


sp = load_sp500()
monthly = make_monthly(sp)
complete = monthly[~monthly["partial"]]

low = sp.loc[sp["close"].idxmin()]
high = sp.loc[sp["close"].idxmax()]
first, last = sp.iloc[0], sp.iloc[-1]
best = complete.loc[complete["return_pct"].idxmax()]
worst = complete.loc[complete["return_pct"].idxmin()]
pct_total = (last["close"] / first["close"] - 1) * 100
rise_from_low = (high["close"] / low["close"] - 1) * 100
fmt_date = lambda d: d.strftime("%B %d, %Y").replace(" 0", " ")


def overview_chart():
    line = alt.Chart(sp).mark_line(color=BLUE, strokeWidth=2).encode(
        x=alt.X("date:T", title="Date", axis=alt.Axis(format="%b %Y")),
        y=alt.Y("close:Q", title="Closing value (index points)",
                scale=alt.Scale(domain=[low["close"] * 0.9, high["close"] * 1.05]),
                axis=alt.Axis(format=",.0f")),
        tooltip=[alt.Tooltip("date:T", title="Date", format="%b %d, %Y"),
                 alt.Tooltip("close:Q", title="Close", format=",.0f")],
    )
    marks = pd.DataFrame({
        "date": [low["date"], high["date"]],
        "close": [low["close"], high["close"]],
        "note": [f"Low: {low['close']:,.0f}", f"High: {high['close']:,.0f}"],
        "color": [RED, "#1e8449"],
    })
    pts = alt.Chart(marks).mark_point(filled=True, size=120).encode(
        x="date:T", y="close:Q", color=alt.Color("color:N", scale=None))
    def label(row, dy):
        return alt.Chart(marks.iloc[[row]]).mark_text(dy=dy, fontSize=13, fontWeight="bold").encode(
            x="date:T", y="close:Q", text="note:N", color=alt.Color("color:N", scale=None))
    txt = label(0, 18) + label(1, -14)
    return (line + pts + txt).properties(width=W, height=320)


def explorer_chart():
    pick = alt.selection_point(name="pick", fields=["year", "month_num"],
                               value=[{"year": 2022, "month_num": 6}],
                               on="click", clear=False)

    hb = alt.Chart(monthly).encode(
        x=alt.X("month:O", sort=MONTHS, title=None,
                axis=alt.Axis(labelAngle=0, orient="top", labelFontSize=12)),
        y=alt.Y("year:O", title=None, axis=alt.Axis(labelFontSize=12)),
    )
    heat = hb.mark_rect().encode(
        stroke=alt.condition(pick, alt.value("black"), alt.value("white")),
        strokeWidth=alt.condition(pick, alt.value(3), alt.value(1)),
        color=alt.Color("return_pct:Q", title="Change during the month (%)",
                        scale=alt.Scale(scheme="redyellowgreen", domainMid=0),
                        legend=alt.Legend(orient="bottom", gradientLength=320)),
        opacity=alt.condition(pick, alt.value(1.0), alt.value(0.5)),
        tooltip=[alt.Tooltip("label:N", title="Month"),
                 alt.Tooltip("return_pct:Q", title="Change (%)", format="+.2f"),
                 alt.Tooltip("last_close:Q", title="Month-end close", format=",.0f")],
    ).add_params(pick)
    nums = hb.mark_text(fontSize=12, color="black").encode(
        text=alt.Text("return_pct:Q", format="+.1f"))
    driver = (heat + nums).properties(
        width=W, height=300, title="1) Click any month")

    lb = alt.Chart(sp).transform_filter(pick).encode(
        x=alt.X("date:T", title="Date", axis=alt.Axis(format="%b %d", labelAngle=-30)),
        y=alt.Y("close:Q", title="Closing value (index points)",
                scale=alt.Scale(zero=False), axis=alt.Axis(format=",.0f")),
    )
    line = lb.mark_line(color=BLUE, strokeWidth=3)
    dots = lb.mark_point(color=BLUE, filled=True, size=60).encode(
        tooltip=[alt.Tooltip("date:T", title="Date", format="%A, %b %d, %Y"),
                 alt.Tooltip("close:Q", title="Close", format=",.2f")])
    name = (alt.Chart(sp).transform_filter(pick)
            .transform_aggregate(label="max(label)")
            .mark_text(align="center", baseline="bottom", fontSize=18, fontWeight="bold", color=BLUE)
            .encode(x=alt.value(W / 2), y=alt.value(-12), text="label:N"))
    driven = (line + dots + name).properties(
        width=W, height=300,
        title=alt.TitleParams("2) See that month, day by day", offset=34))

    return alt.vconcat(driver, driven).resolve_scale(color="independent")


def context_chart(series, y_title, color, step=False):
    """S&P 500 on top, a contextual series underneath, sharing the same dates."""
    lo = sp["date"].min().replace(day=1)
    hi = sp["date"].max()
    s = series[(series["date"] >= lo) & (series["date"] <= hi)]
    x = alt.X("date:T", scale=alt.Scale(domain=[lo, hi]), axis=alt.Axis(format="%b %Y"))

    top = alt.Chart(sp).mark_line(color=BLUE, strokeWidth=2).encode(
        x=x.title(None).axis(labels=False, ticks=False),
        y=alt.Y("close:Q", title="S&P 500 (points)", scale=alt.Scale(zero=False),
                axis=alt.Axis(format=",.0f")),
        tooltip=[alt.Tooltip("date:T", title="Date", format="%b %d, %Y"),
                 alt.Tooltip("close:Q", title="S&P 500", format=",.0f")],
    ).properties(width=W, height=170)

    bottom = alt.Chart(s).mark_line(
        color=color, strokeWidth=2, interpolate="step-after" if step else "linear"
    ).encode(
        x=x.title("Date"),
        y=alt.Y("value:Q", title=y_title, scale=alt.Scale(zero=False)),
        tooltip=[alt.Tooltip("date:T", title="Date", format="%b %d, %Y"),
                 alt.Tooltip("value:Q", title=y_title, format=",.2f")],
    ).properties(width=W, height=170)

    return alt.vconcat(top, bottom).resolve_scale(x="shared")



st.title("Five Years on Wall Street: A Rollercoaster You Can Click Through")
st.markdown("**By Brendan Murphy**")
st.caption(f"Data covers {fmt_date(first['date'])} to {fmt_date(last['date'])}.")

st.markdown("""
Every evening, financial headlines throw out the exact same metric: *"the S&P 500 closed at…"* 
Because the index tracks 500 of the largest publicly traded U.S. companies, it acts as a daily 
pulse check on corporate America—and directly shapes millions of retirement portfolios.

Still, a single closing number doesn't tell you much on its own. Looking across five years of 
daily closes gives a much clearer picture of **what the market actually felt like to hold through.**
""")

st.header("The big picture")
st.markdown(f"""
Plotting every daily close from late 2021 through late 2026 shows two distinct regimes. First 
came the 2022 slide, dragging the index down to a trough of **{low['close']:,.0f}** points on 
**{fmt_date(low['date'])}**. From there, it reversed course and climbed to a peak of 
**{high['close']:,.0f}** on **{fmt_date(high['date'])}**—a **{rise_from_low:,.0f}%** jump off 
the bottom. Start to finish, the S&P 500 gained **{pct_total:+.0f}%**, moving from 
{first['close']:,.0f} to {last['close']:,.0f}.
""")
st.altair_chart(overview_chart(), width="content")
st.caption("Hover over the line to see any day's closing value.")

st.header("Explore it month by month")
st.markdown("""
Zooming out to a five-year line smooths over the day-to-day swings that make markets stressful 
to watch. Breaking the data into a monthly grid makes those shifts easier to spot: **green** 
cells mark positive months, **red** cells mark losses, and **yellow** cells show months that 
finished roughly flat. Each number represents the percentage change from the prior month's close 
(so *−8.4* means an 8.4% drop).

Click any cell on the calendar to load every trading day from that month below. A month that 
bled out steadily looks completely different from one that sold off hard and bounced back before 
the bell on the 30th.
""")
st.altair_chart(explorer_chart(), width="content")
st.caption("Tip: hover over a square for exact numbers. The first and last months are partial "
           "(the data starts on Nov 15, 2021 and ends on Nov 13, 2026).")

st.markdown(f"""
The red cells aren't scattered at random—they cluster heavily inside **2022**, while the years 
that followed lean green or pale yellow. Looking only at full calendar months, **{best['label']}** 
posted the strongest gain at **{best['return_pct']:+.1f}%**, while **{worst['label']}** took the 
heaviest hit at **{worst['return_pct']:+.1f}%**. Clicking back and forth between those two cells 
shows just how differently the daily price action played out.
""")

st.header("Why was it so bumpy? Context #1: investor nerves")
st.markdown("""
Stock prices don't move in isolation. To see what was driving the turbulence, it helps to line 
the S&P 500 up against the **VIX**—Wall Street's "fear gauge." Derived from options pricing, 
the VIX tracks how much volatility traders expect over the next 30 days. Stacking the S&P 500 
(blue) directly over the VIX (red) highlights how closely spikes in expected volatility line up 
with market sell-offs.
""")
vix = load_fred("VIXCLS")
if vix is not None:
    st.altair_chart(context_chart(vix, "VIX (fear gauge)", RED), width="content")
    st.caption("Source: Cboe VIX via FRED (see Sources). Hover for exact values.")
else:
    st.warning("The VIX data could not be loaded right now. Please refresh the page in a moment.")
st.markdown("""
Whenever the red line surges, traders are bracing for wide daily swings—and those spikes almost 
always coincide with steep drops in the index above. That relationship is what drives the 
volatility clustering visible in the heatmap: turbulent sessions tend to arrive in waves rather 
than isolated days.
""")

st.header("Context #2: the price of borrowing money")
st.markdown("""
**Interest rates** were the other major weight on the market. When inflation surged in 2022, 
the Federal Reserve pushed the **federal funds rate** higher at its fastest pace in decades. 
Higher borrowing costs squeeze corporate margins, and rising yields on cash and Treasuries 
suddenly give investors a low-risk alternative to equities. Placing the fed funds rate (orange) 
underneath the S&P 500 (blue) shows how tightly the two timelines overlap.
""")
fed = load_fred("FEDFUNDS")
if fed is not None:
    st.altair_chart(context_chart(fed, "Federal funds rate (%)", ORANGE, step=True),
                    width="content")
    st.caption("Source: Federal Reserve via FRED (see Sources). The rate is reported monthly.")
else:
    st.warning("The interest-rate data could not be loaded right now. Please refresh the page in a moment.")
st.markdown("""
The sharpest equity drawdowns happened right as the Fed was stepping on the brakes. Charts 
alone can't isolate a single cause when dozens of macro variables are moving at once, but the 
rate trajectory explains a lot of the pressure stocks faced throughout 2022.
""")

st.header("What to take away")
st.markdown(f"""
- **Headline returns hide the path.** Finishing up {pct_total:+.0f}% looks smooth on paper, 
  but getting there meant sitting through sharp drawdowns and multi-month losing streaks.
- **Volatility clusters.** Red months arrived in bunches, tightly synced with VIX spikes and 
  aggressive rate hikes.
- **Recoveries take patience.** Climbing from the {low['date'].strftime('%B %Y')} trough to the 
  {high['date'].strftime('%B %Y')} peak took 
  {(high['date'].year - low['date'].year) * 12 + high['date'].month - low['date'].month} months.

*This article describes past data and is not investment advice.*
""")

st.header("Sources and data")
st.markdown("""
All three datasets are publicly available through FRED, the economic database maintained by the 
Federal Reserve Bank of St. Louis (accessed December 2026).

1. **Main dataset:** S&P Dow Jones Indices LLC, *S&P 500* [SP500], retrieved from FRED,
   Federal Reserve Bank of St. Louis. https://fred.stlouisfed.org/series/SP500
   (daily closing values; use of the series is limited to personal, non-commercial use with attribution).
2. **Contextual dataset 1:** Chicago Board Options Exchange, *CBOE Volatility Index: VIX* [VIXCLS],
   retrieved from FRED, Federal Reserve Bank of St. Louis. https://fred.stlouisfed.org/series/VIXCLS
3. **Contextual dataset 2:** Board of Governors of the Federal Reserve System (US),
   *Federal Funds Effective Rate* [FEDFUNDS], retrieved from FRED, Federal Reserve Bank of
   St. Louis. https://fred.stlouisfed.org/series/FEDFUNDS

**Methodology notes:** Non-trading days (market holidays with null values) were dropped. Monthly 
returns are calculated from the prior month's final close to the current month's final close, 
except for November 2021, which starts mid-month and uses its first available close.
""")
st.caption("Final Project, Part 3 · Created by Brendan Murphy · Built with Streamlit, Altair, and pandas.")