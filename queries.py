import duckdb

from config import EVENTS_FILE

# 세션 정의에 사용되는 공통 CTE: 30분(1,800,000,000 μs) gap → 새 세션
_SESSIONED_CTE = f"""
screen_events AS (
  SELECT
    user_pseudo_id,
    event_date,
    screen_name,
    event_timestamp,
    CASE WHEN
      event_timestamp - LAG(event_timestamp)
        OVER (PARTITION BY user_pseudo_id ORDER BY event_timestamp)
      > 1800000000
      THEN 1 ELSE 0
    END AS new_session_flag
  FROM '{EVENTS_FILE}'
  WHERE event_date BETWEEN $1 AND $2
    AND screen_name IS NOT NULL
),
sessioned AS (
  SELECT *,
    SUM(new_session_flag)
      OVER (PARTITION BY user_pseudo_id ORDER BY event_timestamp) AS session_id
  FROM screen_events
)
"""


def _run_query(sql, start_date, end_date):
    return duckdb.sql(sql, params=[start_date, end_date]).df()


def get_screen_transitions(start_date: str, end_date: str):
    """화면 전환 쌍 (from_screen -> to_screen, count). Sankey용."""
    sql = f"""
    WITH {_SESSIONED_CTE},
    transitions AS (
      SELECT
        screen_name AS from_screen,
        LEAD(screen_name)
          OVER (PARTITION BY user_pseudo_id, session_id ORDER BY event_timestamp) AS to_screen
      FROM sessioned
    )
    SELECT
      from_screen,
      to_screen,
      COUNT(*) AS transition_count
    FROM transitions
    WHERE to_screen IS NOT NULL
    GROUP BY from_screen, to_screen
    ORDER BY transition_count DESC
    """
    return _run_query(sql, start_date, end_date)


def get_entry_exit_screens(start_date: str, end_date: str):
    """세션별 진입 화면 / 이탈 화면 집계. 단일 쿼리로 양쪽 모두 조회."""
    sql = f"""
    WITH {_SESSIONED_CTE},
    session_boundaries AS (
      SELECT
        user_pseudo_id,
        session_id,
        FIRST_VALUE(screen_name) OVER w AS entry_screen,
        LAST_VALUE(screen_name) OVER w AS exit_screen
      FROM sessioned
      WINDOW w AS (
        PARTITION BY user_pseudo_id, session_id
        ORDER BY event_timestamp
        ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
      )
    ),
    distinct_sessions AS (
      SELECT DISTINCT user_pseudo_id, session_id, entry_screen, exit_screen
      FROM session_boundaries
    ),
    entry_counts AS (
      SELECT entry_screen, COUNT(*) AS entry_count
      FROM distinct_sessions
      GROUP BY entry_screen
    ),
    exit_counts AS (
      SELECT exit_screen, COUNT(*) AS exit_count
      FROM distinct_sessions
      GROUP BY exit_screen
    )
    SELECT 'entry' AS kind, entry_screen AS screen, entry_count AS cnt
    FROM entry_counts
    UNION ALL
    SELECT 'exit' AS kind, exit_screen AS screen, exit_count AS cnt
    FROM exit_counts
    ORDER BY kind, cnt DESC
    """
    df = _run_query(sql, start_date, end_date)

    entry_df = (
        df[df["kind"] == "entry"]
        .rename(columns={"screen": "entry_screen", "cnt": "entry_count"})
        .drop(columns=["kind"])
        .reset_index(drop=True)
    )
    exit_df = (
        df[df["kind"] == "exit"]
        .rename(columns={"screen": "exit_screen", "cnt": "exit_count"})
        .drop(columns=["kind"])
        .reset_index(drop=True)
    )
    return entry_df, exit_df


def get_daily_stats(start_date: str, end_date: str):
    """일별 이벤트 수, 유니크 유저 수, 세션 수."""
    sql = f"""
    WITH {_SESSIONED_CTE}
    SELECT
      strptime(event_date, '%Y%m%d')::DATE AS date,
      COUNT(*) AS event_count,
      COUNT(DISTINCT user_pseudo_id) AS unique_users,
      COUNT(DISTINCT user_pseudo_id || '-' || CAST(session_id AS VARCHAR)) AS session_count
    FROM sessioned
    GROUP BY date
    ORDER BY date
    """
    return _run_query(sql, start_date, end_date)
