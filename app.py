import hmac
from datetime import datetime
from zoneinfo import ZoneInfo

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
    c1, c2 = st.columns(2)
    start = c1.date_input("From", value=today().replace(day=1), key="start")
    end = c2.date_input("To", value=today(), key="end")
    if start > end:
        st.error("The first date must not be after the second date.")
    else:
        df = load(
            "select work_date, day, hours from work_hours "
            "where work_date between :a and :b order by work_date",
            a=start, b=end,
        )
        if df.empty:
            st.info("No entries in this period.")
        else:
            total = df["hours"].sum()
            worked = int((df["hours"] > 0).sum())
            m1, m2, m3 = st.columns(3)
            m1.metric("Total hours", f"{total:.2f}")
            m2.metric("Days worked", worked)
            m3.metric("Average per day worked", f"{total / worked:.2f}" if worked else "-")
            st.bar_chart(df, x="work_date", y="hours")
            st.dataframe(df, hide_index=True)
