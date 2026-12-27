import hmac
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

st.set_page_config(page_title="Work hours", page_icon="🕒")
conn = st.connection("supabase", type="sql")


DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def today():
    return datetime.now(ZoneInfo("Europe/Copenhagen")).date()


def load(sql, **params):
    df = conn.query(sql, params=params, ttl=0)
    if "hours" in df:
        df["hours"] = df["hours"].astype(float)
    return df


# ---------- login ----------
if not st.session_state.get("ok"):
    st.title("Work hours")
    with st.form("login"):
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in"):
            if hmac.compare_digest(password.encode(), st.secrets["APP_PASSWORD"].encode()):
                st.session_state["ok"] = True
                st.rerun()
            st.error("Wrong password.")
    st.stop()

st.title("Work hours")
if st.sidebar.button("Log out"):
    st.session_state.clear()
    st.rerun()

tab_add, tab_day, tab_range = st.tabs(["Add hours", "One day", "Date range"])

# ---------- add ----------
with tab_add:
    with st.form("add", clear_on_submit=True):
        work_date = st.date_input("Date", value=today())
        hours = st.number_input("Hours worked", min_value=0.0, max_value=24.0, step=0.25, format="%.2f")
        if st.form_submit_button("Save hours"):
            try:
                with conn.session as s:
                    s.execute(
                        text("insert into work_hours (work_date, hours) values (:d, :h)"),
                        {"d": work_date, "h": hours},
                    )
                    s.commit()
                st.success(f"Saved {hours:g} hours for {work_date:%A} {work_date}.")
            except IntegrityError:
                st.error(f"{work_date} already has an entry.")

    st.subheader("Latest entries")
    st.dataframe(
        load("select work_date, day, hours from work_hours order by work_date desc limit 14"),
        hide_index=True,
    )

# ---------- one day ----------
with tab_day:
    pick = st.date_input("Date", value=today(), key="pick")
    row = load("select day, hours from work_hours where work_date = :d", d=pick)
    if row.empty:
        st.info(f"No entry for {pick}.")
    else:
        st.metric(f"{row['day'][0]} {pick}", f"{row['hours'][0]:g} hours")

# ---------- range ----------
with tab_range:
    t = today()
    preset = st.radio(
        "Period",
        ["This week", "This month", "Last 30 days", "This year", "Custom"],
        horizontal=True,
        index=1,
    )
    if preset == "This week":
        start, end = t - timedelta(days=t.weekday()), t
    elif preset == "This month":
        start, end = t.replace(day=1), t
    elif preset == "Last 30 days":
        start, end = t - timedelta(days=29), t
    elif preset == "This year":
        start, end = t.replace(month=1, day=1), t
    else:
        c1, c2 = st.columns(2)
        start = c1.date_input("From", value=t.replace(day=1), key="start")
        end = c2.date_input("To", value=t, key="end")

    if start > end:
        st.error("The first date must not be after the second date.")
    else:
        st.caption(f"{start:%d %b %Y} to {end:%d %b %Y}")
        df = load(
            "select work_date, day, hours from work_hours "
            "where work_date between :a and :b order by work_date",
            a=start, b=end,
        )
        if df.empty:
            st.info("No entries in this period.")
        else:
            df["work_date"] = pd.to_datetime(df["work_date"])
            total = df["hours"].sum()
            worked = int((df["hours"] > 0).sum())
            best = df.loc[df["hours"].idxmax()]

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Total hours", f"{total:.2f}")
            m2.metric("Days worked", worked)
            m3.metric("Average per day worked", f"{total / worked:.2f}" if worked else "-")
            m4.metric("Longest day", f"{best['hours']:g} h", f"{best['day']} {best['work_date']:%d %b}", delta_color="off")

            view = st.radio("Chart", ["Daily", "By weekday", "Running total"], horizontal=True)
            date_tip = alt.Tooltip("work_date:T", title="Date", format="%a %d %b %Y")

            if view == "Daily":
                df["avg7"] = df["hours"].rolling(7, min_periods=1).mean()
                base = alt.Chart(df).encode(x=alt.X("work_date:T", title=None))
                line = base.mark_line(point=True, color="#146c78").encode(
                    y=alt.Y("hours:Q", title="Hours"),
                    tooltip=[date_tip, alt.Tooltip("hours:Q", title="Hours", format=".2f")],
                )
                avg = base.mark_line(strokeDash=[5, 4], color="#b23a26").encode(
                    y="avg7:Q",
                    tooltip=[date_tip, alt.Tooltip("avg7:Q", title="Rolling 7-day average", format=".2f")],
                )
                chart = (line + avg).properties(height=320, width="container").interactive()
                st.caption("Solid line: hours per day. Dashed line: rolling 7-day average. Drag to pan, scroll to zoom.")
            elif view == "By weekday":
                wd = df.groupby("day", as_index=False)["hours"].mean()
                chart = (
                    alt.Chart(wd)
                    .mark_bar(color="#146c78")
                    .encode(
                        x=alt.X("day:N", sort=DAYS, title=None),
                        y=alt.Y("hours:Q", title="Average hours"),
                        tooltip=[alt.Tooltip("day:N", title="Day"), alt.Tooltip("hours:Q", title="Average hours", format=".2f")],
                    )
                    .properties(height=320, width="container")
                )
            else:
                df["running"] = df["hours"].cumsum()
                chart = (
                    alt.Chart(df)
                    .mark_area(line={"color": "#146c78"}, color="#146c78", opacity=0.25)
                    .encode(
                        x=alt.X("work_date:T", title=None),
                        y=alt.Y("running:Q", title="Total hours so far"),
                        tooltip=[date_tip, alt.Tooltip("running:Q", title="Total so far", format=".2f")],
                    )
                    .properties(height=320, width="container")
                    .interactive()
                )
            st.altair_chart(chart)

            with st.expander("Show the rows"):
                table = df[["work_date", "day", "hours"]].assign(work_date=df["work_date"].dt.date)
                st.dataframe(table, hide_index=True)
                st.download_button("Download as CSV", table.to_csv(index=False), "work_hours.csv", "text/csv")
