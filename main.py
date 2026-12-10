
# ==========================================
# 14-2. 조회수와 좋아요 산점도
# ==========================================

st.divider()

st.subheader("💗 조회수와 좋아요의 관계")

st.write(
    "영상별 조회수와 좋아요 수의 관계를 보여 줍니다. "
    "각 점에 마우스를 올리면 영상 정보를 확인할 수 있습니다."
)

# 좋아요 수가 공개된 영상만 산점도에 사용
scatter_videos = [
    video for video in videos
    if video["like_count"] is not None
]

if scatter_videos:

    # 쇼츠와 긴 영상 분리
    shorts = [
        video for video in scatter_videos
        if video["is_short"]
    ]

    long_videos = [
        video for video in scatter_videos
        if not video["is_short"]
    ]

    fig_scatter = go.Figure()

    # 쇼츠 산점도
    if shorts:

        fig_scatter.add_trace(
            go.Scatter(
                x=[v["view_count"] for v in shorts],
                y=[v["like_count"] for v in shorts],
                mode="markers",
                name="쇼츠 (3분 이하)",
                marker=dict(
                    color="#B9D9F5",
                    size=11,
                    opacity=0.8,
                    line=dict(
                        width=1,
                        color="#80B8E5"
                    )
                ),
                customdata=[
                    [
                        v["title"],
                        format_date(v["published_at"])
                    ]
                    for v in shorts
                ],
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "공개일: %{customdata[1]}<br>"
                    "조회수: %{x:,}회<br>"
                    "좋아요: %{y:,}개"
                    "<extra>쇼츠</extra>"
                )
            )
        )

    # 긴 영상 산점도
    if long_videos:

        fig_scatter.add_trace(
            go.Scatter(
                x=[v["view_count"] for v in long_videos],
                y=[v["like_count"] for v in long_videos],
                mode="markers",
                name="긴 영상 (3분 초과)",
                marker=dict(
                    color="#2878B5",
                    size=11,
                    opacity=0.8,
                    line=dict(
                        width=1,
                        color="#175080"
                    )
                ),
                customdata=[
                    [
                        v["title"],
                        format_date(v["published_at"])
                    ]
                    for v in long_videos
                ],
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "공개일: %{customdata[1]}<br>"
                    "조회수: %{x:,}회<br>"
                    "좋아요: %{y:,}개"
                    "<extra>긴 영상</extra>"
                )
            )
        )

    # 그래프 레이아웃
    fig_scatter.update_layout(
        height=600,
        template="plotly_white",
        xaxis_title="조회수",
        yaxis_title="좋아요 수",
        hovermode="closest",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1
        ),
        margin=dict(
            l=30,
            r=30,
            t=60,
            b=60
        ),
        xaxis=dict(
            tickformat=",",
            rangemode="tozero"
        ),
        yaxis=dict(
            tickformat=",",
            rangemode="tozero"
        )
    )

    st.plotly_chart(
        fig_scatter,
        use_container_width=True
    )

    st.caption(
        f"산점도 분석 대상: 좋아요 수가 공개된 영상 "
        f"{len(scatter_videos)}편 / 전체 {len(videos)}편"
    )

else:

    st.info(
        "좋아요 수가 공개된 영상이 없어 산점도를 표시할 수 없습니다."
    )

