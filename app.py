import hmac
from datetime import datetime
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

st.set_page_config(page_title="Work hours", page_icon="🕒")
conn = st.connection("supabase", type="sql")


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
                    previous = s.execute(
                        text("select hours from work_hours where work_date = :d"),
                        {"d": work_date},
                    ).scalar()
                    s.execute(
                        text(
                            "insert into work_hours (work_date, hours) values (:d, :h) "
                            "on conflict (work_date) do update set hours = excluded.hours"
                        ),
                        {"d": work_date, "h": hours},
                    )
                    s.commit()
                if previous is None:
                    st.success(f"Saved {hours:g} hours for {work_date:%A} {work_date}.")
                else:
                    st.success(
                        f"Updated {work_date:%A} {work_date}: {float(previous):g} hours changed to {hours:g} hours."
                    )
            except IntegrityError:
                st.error("Could not save. Check that the hours are between 0 and 24.")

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
    rows = load("select work_date, day, hours from work_hours order by work_date")
    if rows.empty:
        st.info("No entries yet.")
    else:
        rows["work_date"] = pd.to_datetime(rows["work_date"]).dt.date
        first, last = rows["work_date"].min(), rows["work_date"].max()
        default_start = min(max(first, today().replace(day=1)), last)

        mode = st.radio("Choose the range with", ["Slider", "Exact dates"], horizontal=True)
        if mode == "Slider" and first < last:
            start, end = st.slider(
                "Date range",
                min_value=first,
                max_value=last,
                value=(default_start, last),
                format="DD MMM YYYY",
            )
        else:
            c1, c2 = st.columns(2)
            start = c1.date_input("From", value=default_start, min_value=first, max_value=last, key="start")
            end = c2.date_input("To", value=last, min_value=first, max_value=last, key="end")

        if start > end:
            st.error("The first date must not be after the second date.")
        else:
            df = rows[(rows["work_date"] >= start) & (rows["work_date"] <= end)].copy()
            if df.empty:
                st.info("No entries in this range.")
            else:
                total = df["hours"].sum()
                worked = int((df["hours"] > 0).sum())

                m1, m2 = st.columns(2)
                m1.metric("Total hours", f"{total:.2f}")
                m2.metric("Days worked", worked)

                df["work_date"] = pd.to_datetime(df["work_date"])
                chart = (
                    alt.Chart(df)
                    .mark_bar(color="#1f77b4")
                    .encode(
                        x=alt.X("work_date:O", timeUnit="yearmonthdate", title=None, axis=alt.Axis(format="%d %b", labelAngle=-45)),
                        y=alt.Y("hours:Q", title="Hours"),
                        tooltip=[
                            alt.Tooltip("work_date:T", title="Date", format="%a %d %b %Y"),
                            alt.Tooltip("hours:Q", title="Hours", format=".2f"),
                        ],
                    )
                    .properties(
                        height=320,
                        width="container",
                        title=f"{total:.2f} hours from {start:%d %b} to {end:%d %b %Y}",
                    )
                )
                st.altair_chart(chart)

                table = df[["work_date", "day", "hours"]].assign(work_date=df["work_date"].dt.date)
                total_row = pd.DataFrame([{"work_date": "Total", "day": "", "hours": total}])
                csv_table = pd.concat([table.astype({"work_date": str}), total_row], ignore_index=True)
                st.download_button(
                    "Download as CSV",
                    csv_table.to_csv(index=False),
                    f"work_hours_{start}_to_{end}.csv",
                    "text/csv",
                )
                with st.expander("Show the rows"):
                    st.dataframe(table, hide_index=True)
