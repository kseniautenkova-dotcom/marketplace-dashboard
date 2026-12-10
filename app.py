"""BI-дашборд продавца на Wildberries и Ozon."""
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).parent / "data"
COLORS = {"WB": "#8B3FD9", "Ozon": "#1F6FEB"}
ACCENT, POS, NEG = "#1F6FEB", "#2DA44E", "#CF222E"
LAYOUT = dict(template="plotly_white", font=dict(family="Inter, sans-serif", size=13),
              margin=dict(l=10, r=10, t=50, b=10), hovermode="x unified",
              legend=dict(orientation="h", y=1.08, x=0, title=None))

st.set_page_config(page_title="Аналитика WB и Ozon", page_icon="📊", layout="wide")


@st.cache_data
def load():
    m = pd.read_csv(DATA / "monthly.csv")
    m["month"] = pd.to_datetime(m["month"])
    return (m, pd.read_csv(DATA / "abc_xyz.csv"),
            pd.read_csv(DATA / "cohort_retention.csv"))


def styled(fig, title, height=400):
    fig.update_layout(**LAYOUT, title=dict(text=title, x=0, font=dict(size=16)), height=height)
    return fig


def rub(x):
    if abs(x) >= 1e6:
        return f"{x / 1e6:,.1f} млн ₽".replace(",", " ").replace(".", ",")
    return f"{x:,.0f} ₽".replace(",", " ")


def kpis(d):
    s = d[["gmv", "revenue", "orders", "sold_orders", "returned_orders", "margin", "cogs"]].sum()
    return {
        "GMV": s.gmv, "Выручка": s.revenue, "Заказы": s.orders,
        "AOV": s.revenue / s.sold_orders if s.sold_orders else 0,
        "Выкуп": s.sold_orders / (s.sold_orders + s.returned_orders) if s.sold_orders else 0,
        "Маржа": s.margin, "ROI": s.margin / s.cogs if s.cogs else 0,
    }


monthly, abc, cohort = load()
months = sorted(monthly["month"].dt.to_period("M").unique())

# ---------- Фильтры ----------
st.sidebar.header("Фильтры")
start, end = st.sidebar.select_slider(
    "Период", options=months, value=(months[-12], months[-1]),
    format_func=lambda p: p.strftime("%m.%Y"))
mps = st.sidebar.multiselect("Маркетплейс", ["WB", "Ozon"], default=["WB", "Ozon"])
cats_all = sorted(monthly["category"].unique())
cats = st.sidebar.multiselect("Категория", cats_all, default=cats_all)

if not mps or not cats:
    st.warning("Выберите хотя бы один маркетплейс и одну категорию.")
    st.stop()

base = monthly[monthly["marketplace"].isin(mps) & monthly["category"].isin(cats)]
per = base["month"].dt.to_period("M")
cur = base[(per >= start) & (per <= end)]
n = (end - start).n + 1
prev = base[(per >= start - n) & (per <= start - 1)]

st.title("📊 Аналитика продаж на Wildberries и Ozon")
st.caption(f"Период: {start.strftime('%m.%Y')} — {end.strftime('%m.%Y')} · "
           f"сравнение с предыдущими {n} мес.")

# ---------- KPI ----------
k, kp = kpis(cur), (kpis(prev) if len(prev) else None)
cols = st.columns(4) + st.columns(3)
fmt = {"GMV": rub, "Выручка": rub, "Маржа": rub, "AOV": rub,
       "Заказы": lambda v: f"{v:,.0f}".replace(",", " "),
       "Выкуп": lambda v: f"{v:.1%}", "ROI": lambda v: f"{v:.1%}"}
HELP = {"AOV": "Средний чек выкупленного заказа: выручка / число выкупленных заказов",
        "GMV": "Сумма заказов без отмен по цене со скидкой"}
for c, (name, v) in zip(cols, k.items()):
    delta = None
    if kp:
        if name in ("Выкуп", "ROI"):
            delta = f"{(v - kp[name]) * 100:+.1f} п.п."
        elif kp[name]:
            delta = f"{v / kp[name] - 1:+.1%}"
    c.metric(name, fmt[name](v), delta, help=HELP.get(name))

tabs = st.tabs(["Динамика", "WB vs Ozon", "Юнит-экономика", "ABC-XYZ", "Когорты", "Сезонность"])

# ---------- Динамика ----------
with tabs[0]:
    ts = cur.groupby("month")[["revenue", "margin"]].sum().reset_index()
    ts["margin_pct"] = ts["margin"] / ts["revenue"]
    fig = go.Figure()
    fig.add_bar(x=ts["month"], y=ts["revenue"], name="Выручка", marker_color=ACCENT)
    fig.add_bar(x=ts["month"], y=ts["margin"], name="Маржа", marker_color=POS)
    fig.add_scatter(x=ts["month"], y=ts["margin_pct"], name="Маржинальность", yaxis="y2",
                    mode="lines+markers", line=dict(color="#E36209", width=2))
    fig.update_layout(yaxis=dict(title="₽"), barmode="group",
                      yaxis2=dict(overlaying="y", side="right", tickformat=".0%", showgrid=False))
    st.plotly_chart(styled(fig, "Выручка и маржа по месяцам", 450), width="stretch")

    bc = cur.groupby(["month", "category"])["revenue"].sum().reset_index()
    fig = px.area(bc, x="month", y="revenue", color="category",
                  labels={"revenue": "Выручка, ₽", "month": "", "category": "Категория"},
                  color_discrete_sequence=px.colors.qualitative.Safe)
    st.plotly_chart(styled(fig, "Структура выручки по категориям"), width="stretch")

# ---------- WB vs Ozon ----------
with tabs[1]:
    mp = cur.rename(columns={"marketplace": "Маркетплейс"}).groupby("Маркетплейс")[["gmv", "revenue", "orders", "sold_orders", "returned_orders",
                                     "margin", "cogs", "commission", "logistics", "ad_cost"]].sum()
    mp["AOV"] = mp["revenue"] / mp["sold_orders"]
    mp["Выкуп"] = mp["sold_orders"] / (mp["sold_orders"] + mp["returned_orders"])
    mp["Маржинальность"] = mp["margin"] / mp["revenue"]
    mp["ROI"] = mp["margin"] / mp["cogs"]
    mp["Комиссия, % выручки"] = mp["commission"] / mp["revenue"]
    c1, c2 = st.columns(2)
    t = cur.groupby(["month", "marketplace"])["revenue"].sum().reset_index()
    fig = px.line(t, x="month", y="revenue", color="marketplace", markers=True,
                  color_discrete_map=COLORS, labels={"revenue": "Выручка, ₽", "month": ""})
    c1.plotly_chart(styled(fig, "Выручка по маркетплейсам"), width="stretch")
    rel = mp[["Маржинальность", "ROI", "Выкуп", "Комиссия, % выручки"]].reset_index().melt(
        id_vars="Маркетплейс", var_name="Показатель", value_name="Значение")
    fig = px.bar(rel, x="Показатель", y="Значение", color="Маркетплейс", barmode="group",
                 color_discrete_map=COLORS, text_auto=".1%")
    fig.update_layout(yaxis_tickformat=".0%", hovermode="closest")
    c2.plotly_chart(styled(fig, "Эффективность"), width="stretch")
    show = mp[["gmv", "revenue", "orders", "AOV", "margin"]].rename(columns={
        "gmv": "GMV, ₽", "revenue": "Выручка, ₽", "orders": "Заказы", "margin": "Маржа, ₽", "AOV": "AOV, ₽"})
    st.dataframe(show.style.format("{:,.0f}"), width="stretch")

# ---------- Юнит-экономика ----------
with tabs[2]:
    cat = st.selectbox("Категория", ["Все выбранные"] + cats)
    d = cur if cat == "Все выбранные" else cur[cur["category"] == cat]
    s = d[["revenue", "commission", "logistics", "returns_cost", "cogs", "ad_cost", "margin"]].sum()
    steps = [("Выручка", s.revenue, "absolute"), ("Комиссия", -s.commission, "relative"),
             ("Логистика", -s.logistics, "relative"), ("Возвраты", -s.returns_cost, "relative"),
             ("Себестоимость", -s.cogs, "relative"), ("Реклама", -s.ad_cost, "relative"),
             ("Маржа", s.margin, "total")]
    fig = go.Figure(go.Waterfall(
        x=[x[0] for x in steps], y=[x[1] for x in steps], measure=[x[2] for x in steps],
        text=[rub(abs(x[1])) for x in steps], textposition="outside",
        increasing=dict(marker_color=ACCENT), decreasing=dict(marker_color=NEG),
        totals=dict(marker_color=POS), connector=dict(line=dict(color="#999", dash="dot"))))
    fig.update_layout(hovermode="closest", showlegend=False)
    st.plotly_chart(styled(fig, f"Из чего складывается маржа: {cat.lower()}", 480),
                    width="stretch")
    ce = cur.groupby("category")[["revenue", "margin", "cogs", "commission", "logistics",
                                  "returns_cost", "ad_cost"]].sum()
    ce = pd.DataFrame({
        "Выручка, ₽": ce.revenue, "Маржа, ₽": ce.margin,
        "Маржинальность": ce.margin / ce.revenue, "ROI": ce.margin / ce.cogs,
        "Комиссия": ce.commission / ce.revenue, "Логистика": ce.logistics / ce.revenue,
        "ДРР": ce.ad_cost / ce.revenue}).rename_axis("Категория").sort_values("Маржа, ₽", ascending=False)
    st.dataframe(ce.style.format({c: "{:,.0f}" for c in ["Выручка, ₽", "Маржа, ₽"]} |
                                 {c: "{:.1%}" for c in ce.columns[2:]}), width="stretch")

# ---------- ABC-XYZ ----------
with tabs[3]:
    st.caption("ABC по выручке/марже и XYZ по стабильности продаж рассчитаны за весь период "
               "(фильтр по периоду и маркетплейсу не применяется).")
    a = abc[abc["category"].isin(cats)]
    basis = st.radio("ABC по", ["марже", "выручке"], horizontal=True)
    col = "abc_margin" if basis == "марже" else "abc_revenue"
    mat = a.pivot_table(index=col, columns="xyz", values="sku", aggfunc="count", fill_value=0)
    mat = mat.reindex(index=["A", "B", "C"], columns=["X", "Y", "Z"], fill_value=0)
    c1, c2 = st.columns([1, 1])
    fig = px.imshow(mat, text_auto=True, color_continuous_scale="Blues", aspect="auto",
                    labels=dict(x="XYZ (стабильность)", y=f"ABC (по {basis})", color="SKU"))
    fig.update_layout(hovermode="closest")
    c1.plotly_chart(styled(fig, "Количество SKU в матрице"), width="stretch")
    rec = a.groupby("recommendation").agg(sku=("sku", "count"), margin=("margin", "sum")).reset_index()
    fig = px.bar(rec.sort_values("margin"), x="margin", y="recommendation", orientation="h",
                 text="sku", labels={"margin": "Маржа, ₽", "recommendation": ""},
                 color_discrete_sequence=[ACCENT])
    fig.update_traces(texttemplate="%{text} SKU")
    fig.update_layout(hovermode="closest")
    c2.plotly_chart(styled(fig, "Рекомендации: маржа и число SKU"), width="stretch")

    recs = st.multiselect("Рекомендация", sorted(a["recommendation"].unique()))
    tbl = a if not recs else a[a["recommendation"].isin(recs)]
    tbl = tbl[["sku", "category", "revenue", "margin", "margin_pct", "ROI", "units_sold",
               "abc_revenue", "abc_margin", "xyz", "safety_stock", "recommendation"]].rename(columns={
        "sku": "SKU", "category": "Категория", "revenue": "Выручка, ₽", "margin": "Маржа, ₽",
        "margin_pct": "Маржинальность", "units_sold": "Продано, шт", "abc_revenue": "ABC выручка",
        "abc_margin": "ABC маржа", "xyz": "XYZ", "safety_stock": "Страх. запас, шт",
        "recommendation": "Рекомендация"}).sort_values("Маржа, ₽", ascending=False)
    st.dataframe(tbl, hide_index=True, width="stretch", column_config={
        "Выручка, ₽": st.column_config.NumberColumn(format="%.0f"),
        "Маржа, ₽": st.column_config.NumberColumn(format="%.0f"),
        "Маржинальность": st.column_config.NumberColumn(format="percent"),
        "ROI": st.column_config.NumberColumn(format="percent")})
    st.download_button("⬇️ Скачать таблицу (CSV)", tbl.to_csv(index=False).encode("utf-8-sig"),
                       "sku_recommendations.csv", "text/csv")

# ---------- Когорты ----------
with tabs[4]:
    st.caption("Доля покупателей когорты (месяц первой покупки), совершивших покупку через N месяцев. "
               "Рассчитано по обоим маркетплейсам за весь период.")
    ch = cohort.set_index("cohort")
    max_m = st.slider("Месяцев жизни", 3, len(ch.columns) - 1, 12)
    ch = ch[ch.columns[1:max_m + 1]]
    fig = px.imshow(ch, text_auto=".1%", color_continuous_scale="Blues", aspect="auto",
                    labels=dict(x="Месяц жизни", y="Когорта", color="Удержание"))
    fig.update_layout(hovermode="closest", coloraxis_colorbar_tickformat=".0%")
    st.plotly_chart(styled(fig, "Удержание покупателей (без месяца 0 = 100%)", 650),
                    width="stretch")

# ---------- Сезонность ----------
with tabs[5]:
    se = base.groupby("month")["revenue"].sum().reset_index()
    se["year"] = se["month"].dt.year.astype(str)
    se["m"] = se["month"].dt.month
    c1, c2 = st.columns(2)
    fig = px.line(se, x="m", y="revenue", color="year", markers=True,
                  labels={"m": "Месяц", "revenue": "Выручка, ₽", "year": "Год"},
                  color_discrete_sequence=["#9AB8E8", ACCENT])
    fig.update_xaxes(dtick=1)
    c1.plotly_chart(styled(fig, "Выручка: год к году"), width="stretch")
    se["idx"] = se["revenue"] / se.groupby("year")["revenue"].transform("mean")
    idx = se.groupby("m")["idx"].mean().reset_index()
    fig = px.bar(idx, x="m", y="idx", labels={"m": "Месяц", "idx": "Индекс"},
                 color="idx", color_continuous_scale="RdBu_r", color_continuous_midpoint=1)
    fig.add_hline(y=1, line_dash="dot", line_color="#666")
    fig.update_xaxes(dtick=1)
    fig.update_layout(coloraxis_showscale=False, hovermode="closest")
    c2.plotly_chart(styled(fig, "Индекс сезонности (1 = средний месяц года)"), width="stretch")
    hm = base.assign(m=base["month"].dt.month).groupby(["category", "m"])["revenue"].sum().unstack()
    hm = hm.div(hm.mean(axis=1), axis=0)
    fig = px.imshow(hm, text_auto=".2f", color_continuous_scale="RdBu_r", color_continuous_midpoint=1,
                    aspect="auto", labels=dict(x="Месяц", y="", color="Индекс"))
    fig.update_layout(hovermode="closest")
    st.plotly_chart(styled(fig, "Сезонность по категориям"), width="stretch")
    st.caption("Сезонность считается по всем месяцам, без учёта фильтра периода.")
