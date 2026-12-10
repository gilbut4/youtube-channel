
import streamlit as st
import requests
import plotly.graph_objects as go
import pandas as pd
import re

from urllib.parse import urlparse, unquote
from datetime import datetime
from zoneinfo import ZoneInfo


# ==========================================
# 1. 페이지 설정
# ==========================================

st.set_page_config(
    page_title="YouTube 채널 분석 대시보드",
    page_icon="📺",
    layout="wide"
)

API_URL = "https://www.googleapis.com/youtube/v3"

st.title("📺 YouTube 분석 대시보드")
st.write("채널 통계와 대한민국 음악 인기 차트를 확인할 수 있습니다.")

tab_channel, tab_music = st.tabs(
    ["📊 채널 분석", "🎵 음악 차트"]
)


# ==========================================
# 2. YouTube API 공통 요청 함수
# ==========================================

def youtube_api_request(endpoint, params):

    api_key = st.secrets.get("YOUTUBE_API_KEY")

    if not api_key:
        raise ValueError(
            "YOUTUBE_API_KEY가 설정되지 않았습니다. "
            "Streamlit Secrets를 확인해 주세요."
        )

    request_params = params.copy()
    request_params["key"] = api_key

    response = requests.get(
        f"{API_URL}/{endpoint}",
        params=request_params,
        timeout=30
    )

    try:
        data = response.json()
    except ValueError:
        data = {}

    if not response.ok:

        message = data.get("error", {}).get(
            "message",
            f"YouTube API 오류 (HTTP {response.status_code})"
        )

        raise ValueError(message)

    return data


# ==========================================
# 3. 채널 URL 분석
# ==========================================

def parse_channel_url(url):

    url = url.strip()

    if not url:
        raise ValueError("유튜브 채널 주소를 입력해 주세요.")

    if "://" not in url:
        url = "https://" + url

    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()

    if hostname not in (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com"
    ):
        raise ValueError("올바른 유튜브 채널 주소를 입력해 주세요.")

    path = unquote(parsed.path).strip("/")
    parts = path.split("/")

    # 채널 ID 주소
    if len(parts) >= 2 and parts[0].lower() == "channel":

        channel_id = parts[1]

        if not channel_id.startswith("UC"):
            raise ValueError("올바른 채널 ID가 아닙니다.")

        return "id", channel_id

    # 핸들 주소
    if parts and parts[0].startswith("@"):

        handle = parts[0]

        if len(handle) <= 1:
            raise ValueError("올바른 채널 핸들이 아닙니다.")

        return "forHandle", handle

    raise ValueError(
        "지원하지 않는 주소입니다. "
        "@핸들 또는 /channel/UC... 주소를 입력해 주세요."
    )


# ==========================================
# 4. 채널 정보 조회
# ==========================================

def get_channel_info(channel_url):

    search_type, search_value = parse_channel_url(channel_url)

    data = youtube_api_request(
        "channels",
        {
            "part": "snippet,statistics,contentDetails",
            search_type: search_value
        }
    )

    if not data.get("items"):
        raise ValueError("해당 채널을 찾을 수 없습니다.")

    return data["items"][0]


# ==========================================
# 5. 영상 길이 변환
# ==========================================

def parse_duration(duration):

    pattern = re.compile(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?"
    )

    match = pattern.fullmatch(duration)

    if not match:
        return 0

    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)

    return hours * 3600 + minutes * 60 + seconds


# ==========================================
# 6. 최근 영상 ID 50개 조회
# ==========================================

def get_recent_video_ids(uploads_playlist_id):

    data = youtube_api_request(
        "playlistItems",
        {
            "part": "contentDetails",
            "playlistId": uploads_playlist_id,
            "maxResults": 50
        }
    )

    video_ids = []

    for item in data.get("items", []):

        video_id = item.get(
            "contentDetails", {}
        ).get("videoId")

        if video_id:
            video_ids.append(video_id)

    return video_ids


# ==========================================
# 7. 영상 상세 통계 조회
# ==========================================

def get_video_statistics(video_ids):

    if not video_ids:
        return []

    data = youtube_api_request(
        "videos",
        {
            "part": "snippet,statistics,contentDetails",
            "id": ",".join(video_ids),
            "maxResults": 50
        }
    )

    videos = []

    for item in data.get("items", []):

        snippet = item.get("snippet", {})
        statistics = item.get("statistics", {})
        content = item.get("contentDetails", {})

        duration = parse_duration(
            content.get("duration", "PT0S")
        )

        view_count = int(
            statistics.get("viewCount", 0)
        )

        like_count = statistics.get("likeCount")

        videos.append({
            "id": item.get("id"),
            "title": snippet.get("title", "제목 없음"),
            "published_at": snippet.get("publishedAt", ""),
            "view_count": view_count,
            "like_count": (
                int(like_count)
                if like_count is not None
                else None
            ),
            "duration": duration,
            "is_short": duration <= 180
        })

    videos.sort(
        key=lambda x: x["published_at"]
    )

    return videos


# ==========================================
# 8. 숫자 및 날짜 표시 함수
# ==========================================

def format_number(value):
    return f"{value:,}"


def format_date(date_string):

    if not date_string:
        return "정보 없음"

    try:
        date = datetime.fromisoformat(
            date_string.replace("Z", "+00:00")
        )

        return date.strftime("%Y-%m-%d")

    except ValueError:
        return date_string


# ==========================================
# 9. 음악 인기 차트 조회
# ==========================================

@st.cache_data(ttl=3600, show_spinner=False)
def get_music_chart(api_key):

    response = requests.get(
        f"{API_URL}/videos",
        params={
            "part": "snippet,statistics",
            "chart": "mostPopular",
            "regionCode": "KR",
            "videoCategoryId": "10",
            "maxResults": 10,
            "key": api_key
        },
        timeout=30
    )

    try:
        data = response.json()
    except ValueError:
        data = {}

    if not response.ok:

        message = data.get("error", {}).get(
            "message",
            f"YouTube API 오류 (HTTP {response.status_code})"
        )

        raise ValueError(message)

    return data.get("items", [])


# ==========================================
# 10. 채널 분석 탭
# ==========================================

with tab_channel:

    st.subheader("📊 유튜브 채널 분석")

    channel_url = st.text_input(
        "유튜브 채널 주소",
        placeholder="https://www.youtube.com/@GoogleDevelopers",
        key="channel_url"
    )

    search_button = st.button(
        "채널 분석하기",
        type="primary",
        use_container_width=True,
        key="channel_search"
    )

    if search_button:

        if not channel_url.strip():

            st.warning("유튜브 채널 주소를 입력해 주세요.")

        else:

            try:

                with st.spinner(
                    "채널 정보와 최근 영상 50편을 분석하고 있습니다..."
                ):

                    # 채널 기본 정보
                    channel = get_channel_info(channel_url)

                    snippet = channel.get("snippet", {})
                    statistics = channel.get("statistics", {})
                    content = channel.get("contentDetails", {})

                    channel_name = snippet.get(
                        "title",
                        "정보 없음"
                    )

                    subscriber_count = statistics.get(
                        "subscriberCount"
                    )

                    total_views = int(
                        statistics.get("viewCount", 0)
                    )

                    total_videos = int(
                        statistics.get("videoCount", 0)
                    )

                    # 업로드 재생목록
                    uploads_playlist_id = content.get(
                        "relatedPlaylists", {}
                    ).get("uploads")

                    if not uploads_playlist_id:
                        raise ValueError(
                            "채널의 업로드 재생목록을 찾을 수 없습니다."
                        )

                    # 최근 영상 ID
                    video_ids = get_recent_video_ids(
                        uploads_playlist_id
                    )

                    # 영상 통계
                    videos = get_video_statistics(video_ids)

                st.divider()

                # -------------------------------
                # 채널 기본 통계
                # -------------------------------

                st.subheader(f"🎬 {channel_name}")

                st.caption("채널 기본 통계")

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric(
                        "👥 구독자 수",
                        (
                            format_number(int(subscriber_count)) + "명"
                            if subscriber_count is not None
                            else "비공개"
                        )
                    )

                with col2:
                    st.metric(
                        "👁️ 전체 조회수",
                        format_number(total_views) + "회"
                    )

                with col3:
                    st.metric(
                        "🎞️ 전체 영상 수",
                        format_number(total_videos) + "개"
                    )

                # -------------------------------
                # 최근 영상 통계 계산
                # -------------------------------

                total_likes = sum(
                    video["like_count"] or 0
                    for video in videos
                )

                total_recent_views = sum(
                    video["view_count"]
                    for video in videos
                )

                video_count = len(videos)

                average_views = (
                    total_recent_views / video_count
                    if video_count > 0
                    else 0
                )

                like_ratio = (
                    total_likes / total_recent_views * 100
                    if total_recent_views > 0
                    else 0
                )

                # -------------------------------
                # 최근 영상 통계 카드
                # -------------------------------

                st.divider()

                st.subheader("📈 최근 영상 50편 분석")

                col4, col5, col6 = st.columns(3)

                with col4:
                    st.metric(
                        "❤️ 최근 50편 총 좋아요",
                        format_number(total_likes) + "개"
                    )

                with col5:
                    st.metric(
                        "👁️ 최근 50편 평균 조회수",
                        format_number(round(average_views)) + "회"
                    )

                with col6:
                    st.metric(
                        "💗 좋아요 비율",
                        f"{like_ratio:.2f}%"
                    )

                st.caption(
                    f"분석 대상: 최근 업로드 영상 {video_count}편 | "
                    "좋아요 수가 비공개인 영상은 합계에서 제외됩니다."
                )

                # -------------------------------
                # 조회수 막대그래프
                # -------------------------------

                st.divider()

                st.subheader("📊 최근 영상별 조회수")

                if videos:

                    dates = [
                        format_date(v["published_at"])
                        for v in videos
                    ]

                    views = [
                        v["view_count"]
                        for v in videos
                    ]

                    bar_colors = [
                        "#B9D9F5" if v["is_short"]
                        else "#2878B5"
                        for v in videos
                    ]

                    custom_data = [
                        [
                            v["title"],
                            format_date(v["published_at"]),
                            (
                                format_number(v["like_count"]) + "개"
                                if v["like_count"] is not None
                                else "비공개"
                            ),
                            (
                                "쇼츠 (3분 이하)"
                                if v["is_short"]
                                else "긴 영상 (3분 초과)"
                            )
                        ]
                        for v in videos
                    ]

                    fig = go.Figure()

                    fig.add_trace(
                        go.Bar(
                            x=dates,
                            y=views,
                            marker_color=bar_colors,
                            customdata=custom_data,
                            hovertemplate=(
                                "<b>%{customdata[0]}</b><br>"
                                "공개일: %{customdata[1]}<br>"
                                "조회수: %{y:,}회<br>"
                                "좋아요: %{customdata[2]}<br>"
                                "영상 유형: %{customdata[3]}"
                                "<extra></extra>"
                            ),
                            name="영상 조회수"
                        )
                    )

                    fig.add_trace(
                        go.Bar(
                            x=[None],
                            y=[None],
                            marker_color="#2878B5",
                            name="3분 초과 영상"
                        )
                    )

                    fig.add_trace(
                        go.Bar(
                            x=[None],
                            y=[None],
                            marker_color="#B9D9F5",
                            name="3분 이하 영상"
                        )
                    )

                    fig.update_layout(
                        height=520,
                        xaxis_title="공개일",
                        yaxis_title="조회수",
                        hovermode="closest",
                        barmode="overlay",
                        template="plotly_white",
                        legend=dict(
                            orientation="h",
                            yanchor="bottom",
                            y=1.02,
                            xanchor="right",
                            x=1
                        ),
                        margin=dict(
                            l=20,
                            r=20,
                            t=60,
                            b=80
                        ),
                        xaxis=dict(
                            tickangle=-45,
                            type="category"
                        ),
                        yaxis=dict(
                            tickformat=","
                        )
                    )

                    st.plotly_chart(
                        fig,
                        use_container_width=True
                    )

                    st.caption(
                        "연한 파란색: 3분 이하 영상 / "
                        "진한 파란색: 3분 초과 영상"
                    )

                else:

                    st.info("조회할 수 있는 영상이 없습니다.")

                # -------------------------------
                # 조회수와 좋아요 산점도
                # -------------------------------

                st.divider()

                st.subheader("💗 조회수와 좋아요의 관계")

                st.write(
                    "가로축은 조회수, 세로축은 좋아요 수입니다. "
                    "각 점에 마우스를 올리면 영상 정보를 확인할 수 있습니다."
                )

                scatter_videos = [
                    v for v in videos
                    if v["like_count"] is not None
                ]

                if scatter_videos:

                    shorts = [
                        v for v in scatter_videos
                        if v["is_short"]
                    ]

                    long_videos = [
                        v for v in scatter_videos
                        if not v["is_short"]
                    ]

                    fig_scatter = go.Figure()

                    if shorts:

                        fig_scatter.add_trace(
                            go.Scatter(
                                x=[
                                    v["view_count"]
                                    for v in shorts
                                ],
                                y=[
                                    v["like_count"]
                                    for v in shorts
                                ],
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

                    if long_videos:

                        fig_scatter.add_trace(
                            go.Scatter(
                                x=[
                                    v["view_count"]
                                    for v in long_videos
                                ],
                                y=[
                                    v["like_count"]
                                    for v in long_videos
                                ],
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

                    st.caption(
                        "연한 파란색: 쇼츠 / 진한 파란색: 긴 영상"
                    )

                else:

                    st.info(
                        "좋아요 수가 공개된 영상이 없어 "
                        "산점도를 표시할 수 없습니다."
                    )

                # -------------------------------
                # 최고 인기 영상
                # -------------------------------

                st.divider()

                st.subheader("🏆 최고 인기 영상")

                if videos:

                    best_video = max(
                        videos,
                        key=lambda x: x["view_count"]
                    )

                    st.markdown(
                        f"### 🎬 {best_video['title']}"
                    )

                    st.metric(
                        "최고 조회수",
                        format_number(
                            best_video["view_count"]
                        ) + "회"
                    )

                    st.caption(
                        "공개일: " +
                        format_date(best_video["published_at"])
                    )

                    st.markdown(
                        f"[유튜브 영상 바로가기](https://www.youtube.com/watch?v={best_video['id']})"
                    )

                # -------------------------------
                # 최근 영상 상세 목록
                # -------------------------------

                with st.expander("📋 최근 영상 50편 상세 목록"):

                    for index, video in enumerate(
                        reversed(videos), start=1
                    ):

                        like_text = (
                            format_number(video["like_count"]) + "개"
                            if video["like_count"] is not None
                            else "비공개"
                        )

                        video_type = (
                            "쇼츠 (3분 이하)"
                            if video["is_short"]
                            else "긴 영상 (3분 초과)"
                        )

                        st.markdown(
                            f"""
                            **{index}. {video['title']}**

                            - 공개일: {format_date(video['published_at'])}
                            - 조회수: {format_number(video['view_count'])}회
                            - 좋아요: {like_text}
                            - 유형: {video_type}
                            - [영상 보기](https://www.youtube.com/watch?v={video['id']})
                            """
                        )

                        st.divider()

            except ValueError as e:

                st.error(str(e))

            except requests.exceptions.Timeout:

                st.error(
                    "API 요청 시간이 초과되었습니다. "
                    "잠시 후 다시 시도해 주세요."
                )

            except requests.exceptions.RequestException as e:

                st.error(f"네트워크 오류: {e}")

            except Exception as e:

                st.error(f"예상하지 못한 오류: {e}")


# ==========================================
# 11. 음악 차트 탭
# ==========================================

with tab_music:

    st.subheader("🎵 대한민국 YouTube 음악 인기 차트")

    st.write(
        "YouTube Data API를 통해 대한민국 음악 카테고리의 "
        "인기 동영상 TOP 10을 조회합니다."
    )

    st.caption(
        "기준: 대한민국(KR) · 음악 카테고리(10) · 인기 차트"
    )

    refresh_music = st.button(
        "🎵 음악 차트 불러오기 / 새로고침",
        type="primary",
        use_container_width=True,
        key="music_refresh"
    )

    if refresh_music:

        try:

            api_key = st.secrets.get("YOUTUBE_API_KEY")

            if not api_key:
                raise ValueError(
                    "YOUTUBE_API_KEY가 설정되지 않았습니다."
                )

            with st.spinner("대한민국 음악 인기 차트를 가져오는 중입니다..."):

                music_items = get_music_chart(api_key)

            if not music_items:

                st.warning("현재 조회할 수 있는 음악 차트가 없습니다.")

            else:

                # 현재 한국 날짜
                today = datetime.now(
                    ZoneInfo("Asia/Seoul")
                ).date()

                chart_rows = []

                for rank, item in enumerate(music_items, start=1):

                    snippet = item.get("snippet", {})
                    statistics = item.get("statistics", {})

                    title = snippet.get(
                        "title",
                        "제목 없음"
                    )

                    channel_name = snippet.get(
                        "channelTitle",
                        "정보 없음"
                    )

                    published_at = snippet.get(
                        "publishedAt",
                        ""
                    )

                    # 공개일 계산
                    try:

                        published_date = datetime.fromisoformat(
                            published_at.replace("Z", "+00:00")
                        ).date()

                        days_elapsed = (
                            today - published_date
                        ).days

                        days_elapsed = max(0, days_elapsed)

                        days_display = f"{days_elapsed + 1}일째"

                        published_display = published_date.strftime(
                            "%Y-%m-%d"
                        )

                    except (ValueError, TypeError):

                        days_display = "정보 없음"
                        published_display = "정보 없음"

                    view_count = int(
                        statistics.get("viewCount", 0)
                    )

                    like_count = statistics.get("likeCount")

                    like_display = (
                        f"{int(like_count):,}"
                        if like_count is not None
                        else "비공개"
                    )

                    chart_rows.append({
                        "순위": rank,
                        "제목": title,
                        "채널명": channel_name,
                        "조회수": view_count,
                        "좋아요 수": like_display,
                        "공개일": published_display,
                        "공개 며칠째": days_display
                    })

                # -------------------------------
                # 음악 차트 표
                # -------------------------------

                st.divider()

                st.subheader("🏆 대한민국 음악 인기 TOP 10")

                df = pd.DataFrame(chart_rows)

                display_df = df.copy()

                display_df["조회수"] = display_df[
                    "조회수"
                ].apply(lambda x: f"{x:,}회")

                display_df["좋아요 수"] = display_df[
                    "좋아요 수"
                ].apply(
                    lambda x: (
                        f"{int(x):,}개"
                        if x != "비공개"
                        else x
                    )
                )

                st.dataframe(
                    display_df,
                    use_container_width=True,
                    hide_index=True,
                    height=430,
                    column_config={
                        "순위": st.column_config.NumberColumn(
                            "순위",
                            width="small"
                        ),
                        "제목": st.column_config.TextColumn(
                            "제목",
                            width="large"
                        ),
                        "채널명": st.column_config.TextColumn(
                            "채널명",
                            width="medium"
                        )
                    }
                )

                # -------------------------------
                # 조회수 가로 막대그래프
                # -------------------------------

                st.divider()

                st.subheader("📊 음악 인기 차트 조회수")

                # 1위가 위에 표시되도록 역순 정렬
                sorted_rows = list(reversed(chart_rows))

                fig_music = go.Figure()

                fig_music.add_trace(
                    go.Bar(
                        x=[
                            row["조회수"]
                            for row in sorted_rows
                        ],
                        y=[
                            f"{row['순위']}위. {row['제목']}"
                            for row in sorted_rows
                        ],
                        orientation="h",
                        marker=dict(
                            color="#2878B5"
                        ),
                        text=[
                            f"{row['조회수']:,}회"
                            for row in sorted_rows
                        ],
                        textposition="auto",
                        hovertemplate=(
                            "<b>%{y}</b><br>"
                            "조회수: %{x:,}회"
                            "<extra></extra>"
                        )
                    )
                )

                fig_music.update_layout(
                    height=600,
                    template="plotly_white",
                    xaxis_title="조회수",
                    yaxis_title="",
                    showlegend=False,
                    margin=dict(
                        l=20,
                        r=30,
                        t=30,
                        b=50
                    ),
                    xaxis=dict(
                        tickformat=",",
                        rangemode="tozero"
                    ),
                    yaxis=dict(
                        automargin=True
                    )
                )

                st.plotly_chart(
                    fig_music,
                    use_container_width=True
                )

                # -------------------------------
                # 차트 기준 안내
                # -------------------------------

                st.caption(
                    "순위는 YouTube API가 반환한 인기 차트 순서입니다."
                )

                st.caption(
                    "공개 며칠째는 한국 날짜 기준으로 공개일을 1일째로 계산합니다."
                )

                st.caption(
                    "좋아요 수가 비공개인 영상은 '비공개'로 표시합니다."
                )

        except ValueError as e:

            st.error(str(e))

        except requests.exceptions.Timeout:

            st.error(
                "음악 차트 요청 시간이 초과되었습니다. "
                "잠시 후 다시 시도해 주세요."
            )

        except requests.exceptions.RequestException as e:

            st.error(f"네트워크 오류: {e}")

        except Exception as e:

            st.error(f"예상하지 못한 오류: {e}")


# ==========================================
# 12. 하단 안내
# ==========================================

st.divider()

st.caption(
    "데이터 제공: YouTube Data API v3 | "
    "API 키는 Streamlit Secrets에서 관리합니다."
)
