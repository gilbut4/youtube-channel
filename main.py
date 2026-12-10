
import streamlit as st
import requests
import plotly.graph_objects as go
import re

from urllib.parse import urlparse, unquote
from datetime import datetime


# ==========================================
# 1. 페이지 설정
# ==========================================

st.set_page_config(
    page_title="YouTube 채널 분석 대시보드",
    page_icon="📺",
    layout="wide"
)

st.title("📺 YouTube 채널 분석 대시보드")
st.write("채널 주소를 입력하면 채널 통계와 최근 영상 50편을 분석합니다.")

st.divider()

API_URL = "https://www.googleapis.com/youtube/v3"


# ==========================================
# 2. 채널 URL 분석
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
# 3. YouTube API 공통 요청 함수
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

    # 공개일 오름차순 정렬
    videos.sort(
        key=lambda x: x["published_at"]
    )

    return videos


# ==========================================
# 8. 숫자 및 날짜 표시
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
# 9. 채널 입력
# ==========================================

channel_url = st.text_input(
    "유튜브 채널 주소",
    placeholder="https://www.youtube.com/@GoogleDevelopers"
)

search_button = st.button(
    "채널 분석하기",
    type="primary",
    use_container_width=True
)


# ==========================================
# 10. 대시보드 실행
# ==========================================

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

                # 업로드 재생목록 ID
                uploads_playlist_id = content.get(
                    "relatedPlaylists", {}
                ).get("uploads")

                if not uploads_playlist_id:
                    raise ValueError(
                        "채널의 업로드 재생목록을 찾을 수 없습니다."
                    )

                # 최근 영상 ID 50개
                video_ids = get_recent_video_ids(
                    uploads_playlist_id
                )

                # 영상별 상세 정보
                videos = get_video_statistics(video_ids)

            # ==================================
            # 11. 채널 기본 정보
            # ==================================

            st.divider()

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

            # ==================================
            # 12. 최근 영상 50편 통계 계산
            # ==================================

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

            # ==================================
            # 13. 추가 통계 카드 3개
            # ==================================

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
                "좋아요 수가 비공개인 영상은 합산에서 제외됩니다."
            )

            # ==================================
            # 14. 영상별 조회수 막대그래프
            # ==================================

            st.divider()

            st.subheader("📊 최근 영상별 조회수")

            if videos:

                dates = [
                    format_date(video["published_at"])
                    for video in videos
                ]

                views = [
                    video["view_count"]
                    for video in videos
                ]

                bar_colors = [
                    "#B9D9F5" if video["is_short"]
                    else "#2878B5"
                    for video in videos
                ]

                custom_data = [
                    [
                        video["title"],
                        format_date(video["published_at"]),
                        (
                            format_number(video["like_count"]) + "개"
                            if video["like_count"] is not None
                            else "비공개"
                        ),
                        (
                            "쇼츠 (3분 이하)"
                            if video["is_short"]
                            else "긴 영상 (3분 초과)"
                        )
                    ]
                    for video in videos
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

                # 범례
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

            # ==================================
            # 15. 조회수와 좋아요 산점도
            # ==================================

            st.divider()

            st.subheader("💗 조회수와 좋아요의 관계")

            st.write(
                "최근 영상 50편의 조회수와 좋아요 수를 비교합니다. "
                "점에 마우스를 올리면 영상 정보를 확인할 수 있습니다."
            )

            # 좋아요 수가 공개된 영상만 사용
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
                            x=[
                                video["view_count"]
                                for video in shorts
                            ],
                            y=[
                                video["like_count"]
                                for video in shorts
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
                                    video["title"],
                                    format_date(video["published_at"])
                                ]
                                for video in shorts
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
                            x=[
                                video["view_count"]
                                for video in long_videos
                            ],
                            y=[
                                video["like_count"]
                                for video in long_videos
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
                                    video["title"],
                                    format_date(video["published_at"])
                                ]
                                for video in long_videos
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

                # 산점도 레이아웃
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

            # ==================================
            # 16. 최고 인기 영상
            # ==================================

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

            # ==================================
            # 17. 최근 영상 상세 목록
            # ==================================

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
                "YouTube API 요청 시간이 초과되었습니다. "
                "잠시 후 다시 시도해 주세요."
            )

        except requests.exceptions.RequestException as e:

            st.error(f"네트워크 오류: {e}")

        except Exception as e:

            st.error(f"예상하지 못한 오류가 발생했습니다: {e}")


# ==========================================
# 18. 사용 안내
# ==========================================

with st.expander("ℹ️ 이용 안내"):

    st.markdown("""
    ### 지원하는 채널 주소

    - https://www.youtube.com/@채널핸들
    - https://www.youtube.com/channel/UCxxxxxxxx

    ### 채널 기본 정보

    - 채널 이름
    - 구독자 수
    - 전체 조회수
    - 전체 영상 수

    ### 최근 영상 분석

    - 최근 업로드 영상 최대 50편
    - 영상별 제목 및 공개일
    - 영상별 조회수와 좋아요
    - 최근 50편 총 좋아요
    - 최근 50편 평균 조회수
    - 좋아요 비율

    ### 그래프

    - 공개일별 조회수 막대그래프
    - 조회수와 좋아요 산점도
    - 쇼츠와 긴 영상 색상 구분
    - 마우스 오버 시 영상 정보 표시

    ### 유의사항

    - 좋아요 수가 비공개인 영상은 합계에서 제외됩니다.
    - 삭제되거나 비공개 처리된 영상은 조회 결과에서 제외될 수 있습니다.
    - 3분 이하 영상은 길이 기준으로 쇼츠 색상으로 표시합니다.
    - 실제 YouTube Shorts 판별과는 다를 수 있습니다.
    """)
