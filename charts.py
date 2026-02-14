import pandas as pd
import plotly.express as px
import plotly.graph_objects as go


def build_sankey(df: pd.DataFrame, rank_range: tuple) -> go.Figure:
    """화면 전환 Sankey 다이어그램."""
    all_screens = list(
        pd.concat([df["from_screen"], df["to_screen"]]).unique()
    )
    screen_to_idx = {s: i for i, s in enumerate(all_screens)}

    colors = px.colors.qualitative.Set2
    node_colors = [colors[i % len(colors)] for i in range(len(all_screens))]

    fig = go.Figure(
        go.Sankey(
            arrangement="freeform",
            node=dict(
                pad=30,
                thickness=25,
                label=all_screens,
                color=node_colors,
            ),
            link=dict(
                source=[screen_to_idx[s] for s in df["from_screen"]],
                target=[screen_to_idx[s] for s in df["to_screen"]],
                value=df["transition_count"].tolist(),
                arrowlen=15,
            ),
        )
    )
    fig.update_layout(
        title_text=f"화면 전환 플로우 ({rank_range[0]}~{rank_range[1]}위)",
        font=dict(size=13, color="black"),
        height=800,
        paper_bgcolor="white",
        plot_bgcolor="white",
    )
    return fig


def build_horizontal_bar(df: pd.DataFrame, x_col: str, y_col: str, labels: dict) -> go.Figure:
    """가로 바 차트 (진입/이탈 화면 랭킹용)."""
    fig = px.bar(df, x=x_col, y=y_col, orientation="h", labels=labels)
    fig.update_layout(yaxis=dict(autorange="reversed"), height=400)
    return fig


def build_line(df: pd.DataFrame, x_col: str, y_col: str, labels: dict) -> go.Figure:
    """마커 포함 라인 차트 (일별 트렌드용)."""
    return px.line(df, x=x_col, y=y_col, markers=True, labels=labels)
