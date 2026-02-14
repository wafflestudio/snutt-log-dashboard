import datetime
import os

import boto3
import pandas as pd
import streamlit as st

from charts import build_horizontal_bar, build_line, build_sankey
from config import DATA_DIR, EVENTS_FILE, S3_BUCKET, S3_KEY
from queries import get_daily_stats, get_entry_exit_screens, get_screen_transitions


def _ensure_data():
    """로컬에 Parquet 파일이 없으면 S3에서 다운로드."""
    if os.path.exists(EVENTS_FILE):
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    s3 = boto3.client("s3")
    s3.download_file(S3_BUCKET, S3_KEY, EVENTS_FILE)


_ensure_data()

st.set_page_config(page_title="SNUTT 유저 플로우", layout="wide")

# Plotly Sankey 노드 라벨의 기본 text-shadow 제거
st.markdown(
    "<style>.js-plotly-plot text.node-label { text-shadow: none !important; }</style>",
    unsafe_allow_html=True,
)

st.title("SNUTT 일별 유저 플로우 대시보드")

# ── 사이드바: 날짜 범위 선택 ──
with st.sidebar:
    st.header("조회 조건")
    today = datetime.date.today()
    default_start = today - datetime.timedelta(days=7)
    start_date = st.date_input("시작일", value=default_start)
    end_date = st.date_input("종료일", value=today)
    query_btn = st.button("조회", type="primary", use_container_width=True)


# ── 캐싱된 쿼리 함수 ──
@st.cache_data(ttl=3600, show_spinner=False)
def load_transitions(start: str, end: str):
    return get_screen_transitions(start, end)


@st.cache_data(ttl=3600, show_spinner=False)
def load_entry_exit(start: str, end: str):
    return get_entry_exit_screens(start, end)


@st.cache_data(ttl=3600, show_spinner=False)
def load_daily(start: str, end: str):
    return get_daily_stats(start, end)


# ── 조회 버튼 클릭 시 session_state에 데이터 저장 ──
if query_btn:
    start_str = start_date.strftime("%Y%m%d")
    end_str = end_date.strftime("%Y%m%d")

    with st.spinner("데이터 로딩 중..."):
        st.session_state["transitions"] = load_transitions(start_str, end_str)
        entry_df, exit_df = load_entry_exit(start_str, end_str)
        st.session_state["entry"] = entry_df
        st.session_state["exit"] = exit_df
        st.session_state["daily"] = load_daily(start_str, end_str)
        st.session_state["queried"] = True

# ── 메인 영역 ──
if not st.session_state.get("queried"):
    st.info("사이드바에서 날짜를 선택하고 '조회' 버튼을 클릭하세요.")
else:
    df_trans = st.session_state["transitions"]
    entry_df = st.session_state["entry"]
    exit_df = st.session_state["exit"]
    df_daily = st.session_state["daily"]

    tab_sankey, tab_entry_exit, tab_trend = st.tabs(
        ["유저 플로우 (Sankey)", "진입/이탈 화면", "일별 트렌드"]
    )

    # ── Tab 1: Sankey ──
    with tab_sankey:
        if df_trans.empty:
            st.warning("해당 기간에 데이터가 없습니다.")
        else:
            st.caption(f"총 {len(df_trans)}개 전환 쌍")

            max_rows = len(df_trans)
            rank_range = st.slider(
                "Sankey 표시 순위 범위 (최대 50개 권장)",
                1, max_rows, (1, 20),
                help="예: (1, 20) = 상위 20개, (21, 40) = 21~40위",
            )
            if rank_range[1] - rank_range[0] + 1 > 50:
                st.warning("50개 초과 시 렌더링이 느릴 수 있습니다.")
            df_top = df_trans.iloc[rank_range[0] - 1 : rank_range[1]]

            # 특정 화면 필터
            all_screens_in_data = sorted(
                pd.concat([df_top["from_screen"], df_top["to_screen"]]).unique()
            )
            selected_screens = st.multiselect(
                "화면 필터 (비우면 전체 표시)", all_screens_in_data
            )
            if selected_screens:
                df_top = df_top[
                    df_top["from_screen"].isin(selected_screens)
                    | df_top["to_screen"].isin(selected_screens)
                ]

            st.plotly_chart(build_sankey(df_top, rank_range), use_container_width=True)

            with st.expander("전체 전환 데이터"):
                st.dataframe(df_trans, use_container_width=True)

    # ── Tab 2: 진입/이탈 화면 ──
    with tab_entry_exit:
        col1, col2 = st.columns(2)

        with col1:
            st.subheader("진입 화면 Top 10")
            if entry_df.empty:
                st.warning("데이터 없음")
            else:
                st.plotly_chart(
                    build_horizontal_bar(
                        entry_df.head(10), "entry_count", "entry_screen",
                        {"entry_count": "세션 수", "entry_screen": "화면"},
                    ),
                    use_container_width=True,
                )

        with col2:
            st.subheader("이탈 화면 Top 10")
            if exit_df.empty:
                st.warning("데이터 없음")
            else:
                st.plotly_chart(
                    build_horizontal_bar(
                        exit_df.head(10), "exit_count", "exit_screen",
                        {"exit_count": "세션 수", "exit_screen": "화면"},
                    ),
                    use_container_width=True,
                )

    # ── Tab 3: 일별 트렌드 ──
    with tab_trend:
        if df_daily.empty:
            st.warning("해당 기간에 데이터가 없습니다.")
        else:
            for subtitle, y_col, y_label in [
                ("일별 총 이벤트 수", "event_count", "이벤트 수"),
                ("일별 유니크 유저 수", "unique_users", "유저 수"),
                ("일별 세션 수", "session_count", "세션 수"),
            ]:
                st.subheader(subtitle)
                st.plotly_chart(
                    build_line(df_daily, "date", y_col, {"date": "날짜", y_col: y_label}),
                    use_container_width=True,
                )
