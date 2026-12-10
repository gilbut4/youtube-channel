
import streamlit as st
import requests
import pandas as pd
import plotly.graph_objects as go
import matplotlib.pyplot as plt

import re
import os
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlparse, unquote

from wordcloud import WordCloud, STOPWORDS
from kiwipiepy import Kiwi


# ==================================================
# 1. 기본 설정
# ==================================================

st.set_page_config(
    page_title="YouTube 분석 대시보드",
    page_icon="📺",
    layout="wide"
)

API_URL = "https://www.googleapis.com/youtube/v3"

# 중요: 현재 GitHub 저장소 최상위 폴더에 폰트가 있음
FONT_PATH = "NanumGothic.ttf"


st.title("📺 YouTube 분석 대시보드")
st.write(
    "채널 통계, 음악 인기 차트, 영상 댓글을 분석합니다."
)


# ==================================================
# 2. 공통 함수
# ==================================================

def get_api_key():
    key = st.secrets.get("YOUTUBE_API_KEY")

    if not key:
        raise ValueError(
            "YOUTUBE_API_KEY가 Streamlit Secrets에 없습니다."
        )

    return key


def youtube_api_request(endpoint, params):

    request_params = params.copy()
    request_params["key"] = get_api_key()

    response = requests.get(
        f"{API_URL}/{endpoint}",
        params=request_params,
        timeout=40
    )

    try:
        data = response.json()
    except ValueError:
        data = {}

    if not response.ok:
        message = (
            data.get("error", {}).get("message")
            or f"HTTP 오류 {response.status_code}"
        )
        raise ValueError(message)

    return data


def safe_int(value):
    """숫자 문자열에 쉼표가 있어도 안전하게 변환."""

    if value is None or value == "":
        return 0

    try:
        return int(str(value).replace(",", "").strip())
    except (ValueError, TypeError):
        return 0


def format_number(value):
    return f"{safe_int(value):,}"


def format_date(value):

    if not value:
        return "정보 없음"

    try:
        dt = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )
        return dt.strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return str(value)


def parse_duration(duration):

    match = re.fullmatch(
        r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?",
        duration or ""
    )

    if not match:
        return 0

    hours = int(match.group(1) or 0)
    minutes = int(match.group(2) or 0)
    seconds = int(match.group(3) or 0)

    return hours * 3600 + minutes * 60 + seconds


# ==================================================
# 3. 채널 주소 처리
# ==================================================

def parse_channel_url(url):

    url = url.strip()

    if not url:
        raise ValueError("채널 주소를 입력해 주세요.")

    if "://" not in url:
        url = "https://" + url

    parsed = urlparse(url)

    hostname = (parsed.hostname or "").lower()

    if hostname not in (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com"
    ):
        raise ValueError("올바른 유튜브 채널 주소가 아닙니다.")

    path = unquote(parsed.path).strip("/")
    parts = path.split("/")

    if len(parts) >= 2 and parts[0].lower() == "channel":

        channel_id = parts[1]

        if not channel_id.startswith("UC"):
            raise ValueError("올바른 채널 ID가 아닙니다.")

        return "id", channel_id

    if parts and parts[0].startswith("@"):
        return "forHandle", parts[0]

    raise ValueError(
        "@핸들 또는 /channel/UC... 형식의 주소를 입력해 주세요."
    )


# ==================================================
# 4. 채널 기본 정보
# ==================================================

def get_channel_info(channel_url):

    search_type, search_value = parse_channel_url(
        channel_url
    )

    data = youtube_api_request(
        "channels",
        {
            "part": "snippet,statistics,contentDetails",
            search_type: search_value
        }
    )

    items = data.get("items", [])

    if not items:
        raise ValueError("채널을 찾을 수 없습니다.")

    return items[0]


# ==================================================
# 5. 최근 영상 ID 50개
# ==================================================

def get_recent_video_ids(playlist_id):

    data = youtube_api_request(
        "playlistItems",
        {
            "part": "contentDetails",
            "playlistId": playlist_id,
            "maxResults": 50
        }
    )

    return [
        item["contentDetails"]["videoId"]
        for item in data.get("items", [])
        if item.get("contentDetails", {}).get("videoId")
    ]


# ==================================================
# 6. 영상 통계
# ==================================================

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

        like_value = statistics.get("likeCount")

        videos.append({
            "id": item["id"],
            "title": snippet.get("title", "제목 없음"),
            "published_at": snippet.get("publishedAt", ""),
            "view_count": safe_int(
                statistics.get("viewCount")
            ),
            "like_count": (
                safe_int(like_value)
                if like_value is not None
                else None
            ),
            "duration": duration,
            "is_short": duration <= 180
        })

    videos.sort(
        key=lambda x: x["published_at"]
    )

    return videos


# ==================================================
# 7. 음악 인기 차트
# ==================================================

@st.cache_data(ttl=3600, show_spinner=False)
def get_music_chart():

    response = requests.get(
        f"{API_URL}/videos",
        params={
            "part": "snippet,statistics",
            "chart": "mostPopular",
            "regionCode": "KR",
            "videoCategoryId": "10",
            "maxResults": 10,
            "key": get_api_key()
        },
        timeout=40
    )

    try:
        data = response.json()
    except ValueError:
        data = {}

    if not response.ok:
        raise ValueError(
            data.get("error", {}).get(
                "message",
                f"HTTP 오류 {response.status_code}"
            )
        )

    return data.get("items", [])


# ==================================================
# 8. 댓글 최대 1,000개 수집
# ==================================================

def get_video_comments(video_id, max_comments=1000):

    comments = []
    next_page_token = None

    while len(comments) < max_comments:

        remaining = max_comments - len(comments)

        page_size = min(100, remaining)

        params = {
            "part": "snippet",
            "videoId": video_id,
            "maxResults": page_size,
            "orderBy": "relevance",
            "textFormat": "plainText"
        }

        if next_page_token:
            params["pageToken"] = next_page_token

        data = youtube_api_request(
            "commentThreads",
            params
        )

        items = data.get("items", [])

        if not items:
            break

        for item in items:

            comment = (
                item.get("snippet", {})
                .get("topLevelComment", {})
            )

            snippet = comment.get("snippet", {})

            comments.append({
                "내용": snippet.get("textDisplay", ""),
                "좋아요 수": safe_int(
                    snippet.get("likeCount")
                ),
                "작성일": snippet.get("publishedAt", ""),
                "작성자": snippet.get(
                    "authorDisplayName", "익명"
                )
            })

            if len(comments) >= max_comments:
                break

        next_page_token = data.get("nextPageToken")

        if not next_page_token:
            break

    return comments


# ==================================================
# 9. 영어 단어 분석
# ==================================================

def analyze_english_words(comments):

    stop_words = set(STOPWORDS)

    stop_words.update({
        "the", "is", "and", "it", "this",
        "that", "was", "are", "were",
        "for", "you", "your", "with",
        "have", "has", "had", "but",
        "not", "all", "can", "will",
        "just", "they", "them", "their",
        "there", "here", "from", "what",
        "when", "where", "who", "why",
        "how", "his", "her", "she",
        "him", "our", "out", "one",
        "two", "too", "very", "more",
        "most", "some", "any", "also",
        "than", "then", "now", "get",
        "got", "would", "could", "should",
        "did", "does", "doing", "been",
        "being", "because", "about",
        "into", "over", "under", "after",
        "before", "again", "only",
        "really", "much", "many",
        "like", "know", "think",
        "make", "made", "see", "look",
        "watch", "video", "youtube",
        "comment", "comments", "www",
        "https", "com"
    })

    all_text = " ".join(
        c.get("내용", "") for c in comments
    )

    words = re.findall(
        r"\b[a-zA-Z]{3,}\b",
        all_text.lower()
    )

    filtered = [
        word for word in words
        if word not in stop_words
        and len(word) >= 3
    ]

    return Counter(filtered)


# ==================================================
# 10. 한국어 명사 분석 - Kiwi
# ==================================================

@st.cache_resource
def get_kiwi():
    return Kiwi()


def analyze_korean_nouns(comments):

    kiwi = get_kiwi()

    stop_words = {
        "진짜", "너무", "그냥", "이거", "근데",
        "저거", "그거", "이런", "저런", "그런",
        "정말", "완전", "약간", "조금", "많이",
        "엄청", "계속", "아직", "이미", "다시",
        "오늘", "내일", "어제", "여기", "저기",
        "거기", "우리", "여러분", "사람", "생각",
        "때문", "정도", "부분", "모습", "이제",
        "그때", "이번", "저번", "처음", "마지막",
        "영상", "댓글", "유튜브", "채널",
        "정도", "그것", "이것", "저것",
        "이유", "경우", "정말로", "아무",
        "무엇", "누구", "뭔가", "여기저기",
        "자기", "자신", "모두", "전부"
    }

    word_counts = Counter()

    for comment in comments:

        text = comment.get("내용", "")

        if not text:
            continue

        tokens = kiwi.tokenize(text)

        for token in tokens:

            word = token.form.strip()

            # 일반명사와 고유명사만 추출
            if token.tag not in ("NNG", "NNP"):
                continue

            # 두 글자 이상
            if len(word) < 2:
                continue

            # 불용어 제외
            if word in stop_words:
                continue

            # 한글만 허용
            if not re.fullmatch(r"[가-힣]+", word):
                continue

            word_counts[word] += 1

    return word_counts


# ==================================================
# 11. 영어 워드 클라우드
# ==================================================

def create_english_wordcloud(word_counts):

    if not word_counts:
        return None

    wc = WordCloud(
        width=1400,
        height=700,
        background_color="white",
        colormap="viridis",
        max_words=150,
        min_font_size=10,
        max_font_size=110,
        collocations=False,
        random_state=42
    ).generate_from_frequencies(word_counts)

    fig, ax = plt.subplots(figsize=(16, 8))

    ax.imshow(
        wc,
        interpolation="bilinear"
    )

    ax.axis("off")
    fig.tight_layout(pad=0)

    return fig


# ==================================================
# 12. 한국어 워드 클라우드
# ==================================================

def create_korean_wordcloud(word_counts):

    if not word_counts:
        return None

    if not os.path.isfile(FONT_PATH):
        raise FileNotFoundError(
            "NanumGothic.ttf 폰트 파일을 찾을 수 없습니다. "
            "GitHub 저장소 최상위에 폰트 파일을 업로드했는지 확인하세요."
        )

    wc = WordCloud(
        font_path=FONT_PATH,
        width=1400,
        height=700,
        background_color="white",
        colormap="viridis",
        max_words=150,
        min_font_size=10,
        max_font_size=110,
        collocations=False,
        random_state=42
    ).generate_from_frequencies(word_counts)

    fig, ax = plt.subplots(figsize=(16, 8))

    ax.imshow(
        wc,
        interpolation="bilinear"
    )

    ax.axis("off")
    fig.tight_layout(pad=0)

    return fig


# ==================================================
# 13. 탭 구성
# ==================================================

tab_channel, tab_music, tab_comments = st.tabs([
    "📊 채널 분석",
    "🎵 음악 차트",
    "💬 댓글 분석"
])


# ==================================================
# 14. 채널 분석 탭
# ==================================================

with tab_channel:

    st.subheader("📊 유튜브 채널 분석")

    channel_url = st.text_input(
        "유튜브 채널 주소",
        placeholder="https://www.youtube.com/@GoogleDevelopers",
        key="channel_url"
    )

    if st.button(
        "채널 분석하기",
        type="primary",
        use_container_width=True,
        key="channel_search"
    ):

        if not channel_url.strip():

            st.warning("채널 주소를 입력해 주세요.")

        else:

            try:

                with st.spinner("채널 정보를 불러오는 중입니다..."):

                    channel = get_channel_info(channel_url)

                    snippet = channel.get("snippet", {})
                    statistics = channel.get("statistics", {})
                    content = channel.get("contentDetails", {})

                    channel_name = snippet.get(
                        "title", "정보 없음"
                    )

                    subscriber_count = statistics.get(
                        "subscriberCount"
                    )

                    total_views = safe_int(
                        statistics.get("viewCount")
                    )

                    total_videos = safe_int(
                        statistics.get("videoCount")
                    )

                    uploads_id = (
                        content.get("relatedPlaylists", {})
                        .get("uploads")
                    )

                    if not uploads_id:
                        raise ValueError(
                            "업로드 재생목록을 찾을 수 없습니다."
                        )

                    video_ids = get_recent_video_ids(
                        uploads_id
                    )

                    videos = get_video_statistics(video_ids)

                st.divider()

                st.subheader(f"🎬 {channel_name}")

                c1, c2, c3 = st.columns(3)

                c1.metric(
                    "👥 구독자 수",
                    (
                        format_number(subscriber_count) + "명"
                        if subscriber_count is not None
                        else "비공개"
                    )
                )

                c2.metric(
                    "👁️ 전체 조회수",
                    format_number(total_views) + "회"
                )

                c3.metric(
                    "🎞️ 전체 영상 수",
                    format_number(total_videos) + "개"
                )

                total_likes = sum(
                    v["like_count"] or 0 for v in videos
                )

                total_recent_views = sum(
                    v["view_count"] for v in videos
                )

                average_views = (
                    total_recent_views / len(videos)
                    if videos else 0
                )

                like_ratio = (
                    total_likes / total_recent_views * 100
                    if total_recent_views else 0
                )

                st.divider()

                st.subheader("📈 최근 영상 50편 분석")

                c4, c5, c6 = st.columns(3)

                c4.metric(
                    "❤️ 최근 50편 총 좋아요",
                    format_number(total_likes) + "개"
                )

                c5.metric(
                    "👁️ 최근 50편 평균 조회수",
                    format_number(round(average_views)) + "회"
                )

                c6.metric(
                    "💗 좋아요 비율",
                    f"{like_ratio:.2f}%"
                )

                st.caption(
                    f"분석 대상: 최근 영상 {len(videos)}편"
                )

                if videos:

                    # 공개일별 조회수 막대그래프

                    st.divider()
                    st.subheader("📊 최근 영상별 조회수")

                    fig = go.Figure()

                    fig.add_trace(
                        go.Bar(
                            x=[
                                format_date(v["published_at"])
                                for v in videos
                            ],
                            y=[
                                v["view_count"] for v in videos
                            ],
                            marker_color=[
                                "#B9D9F5" if v["is_short"]
                                else "#2878B5"
                                for v in videos
                            ],
                            customdata=[
                                [
                                    v["title"],
                                    format_date(v["published_at"]),
                                    (
                                        format_number(v["like_count"]) + "개"
                                        if v["like_count"] is not None
                                        else "비공개"
                                    )
                                ]
                                for v in videos
                            ],
                            hovertemplate=(
                                "<b>%{customdata[0]}</b><br>"
                                "공개일: %{customdata[1]}<br>"
                                "조회수: %{y:,}회<br>"
                                "좋아요: %{customdata[2]}"
                                "<extra></extra>"
                            )
                        )
                    )

                    fig.update_layout(
                        height=500,
                        template="plotly_white",
                        xaxis_title="공개일",
                        yaxis_title="조회수",
                        xaxis_tickangle=-45
                    )

                    st.plotly_chart(
                        fig,
                        use_container_width=True
                    )

                    st.caption(
                        "연한 파란색: 3분 이하 쇼츠 / "
                        "진한 파란색: 3분 초과 영상"
                    )

                    # 조회수와 좋아요 산점도

                    st.divider()
                    st.subheader("💗 조회수와 좋아요의 관계")

                    scatter_videos = [
                        v for v in videos
                        if v["like_count"] is not None
                    ]

                    fig_scatter = go.Figure()

                    for is_short, label, color in [
                        (True, "쇼츠", "#B9D9F5"),
                        (False, "긴 영상", "#2878B5")
                    ]:

                        selected = [
                            v for v in scatter_videos
                            if v["is_short"] == is_short
                        ]

                        if selected:

                            fig_scatter.add_trace(
                                go.Scatter(
                                    x=[
                                        v["view_count"]
                                        for v in selected
                                    ],
                                    y=[
                                        v["like_count"]
                                        for v in selected
                                    ],
                                    mode="markers",
                                    name=label,
                                    marker=dict(
                                        color=color,
                                        size=11
                                    ),
                                    customdata=[
                                        [
                                            v["title"],
                                            format_date(v["published_at"])
                                        ]
                                        for v in selected
                                    ],
                                    hovertemplate=(
                                        "<b>%{customdata[0]}</b><br>"
                                        "공개일: %{customdata[1]}<br>"
                                        "조회수: %{x:,}회<br>"
                                        "좋아요: %{y:,}개"
                                        "<extra></extra>"
                                    )
                                )
                            )

                    fig_scatter.update_layout(
                        height=550,
                        template="plotly_white",
                        xaxis_title="조회수",
                        yaxis_title="좋아요 수"
                    )

                    st.plotly_chart(
                        fig_scatter,
                        use_container_width=True
                    )

                    # 최고 인기 영상

                    st.divider()
                    st.subheader("🏆 최고 인기 영상")

                    best = max(
                        videos,
                        key=lambda v: v["view_count"]
                    )

                    st.markdown(f"### 🎬 {best['title']}")

                    st.metric(
                        "최고 조회수",
                        format_number(best["view_count"]) + "회"
                    )

                    st.caption(
                        "공개일: " + format_date(best["published_at"])
                    )

                    st.markdown(
                        f"[유튜브 영상 보기]"
                        f"(https://www.youtube.com/watch?v={best['id']})"
                    )

                    # 상세 목록

                    with st.expander("📋 최근 영상 상세 목록"):

                        for index, v in enumerate(
                            reversed(videos),
                            start=1
                        ):

                            like_text = (
                                format_number(v["like_count"]) + "개"
                                if v["like_count"] is not None
                                else "비공개"
                            )

                            video_type = (
                                "쇼츠" if v["is_short"]
                                else "긴 영상"
                            )

                            st.markdown(
                                f"""
                                **{index}. {v['title']}**

                                - 공개일: {format_date(v['published_at'])}
                                - 조회수: {format_number(v['view_count'])}회
                                - 좋아요: {like_text}
                                - 유형: {video_type}
                                - [영상 보기](https://www.youtube.com/watch?v={v['id']})
                                """
                            )

                            st.divider()

                else:
                    st.info("최근 영상이 없습니다.")

            except requests.exceptions.Timeout:
                st.error("API 요청 시간이 초과되었습니다.")

            except requests.exceptions.RequestException as e:
                st.error(f"네트워크 오류: {e}")

            except Exception as e:
                st.error(f"오류가 발생했습니다: {e}")


# ==================================================
# 15. 음악 차트 탭
# ==================================================

with tab_music:

    st.subheader("🎵 대한민국 음악 인기 차트 TOP 10")

    st.write(
        "YouTube API에서 한국 음악 카테고리 인기 영상을 조회합니다."
    )

    if st.button(
        "🎵 음악 차트 불러오기 / 새로고침",
        type="primary",
        use_container_width=True,
        key="music_refresh"
    ):

        try:

            with st.spinner("음악 차트를 불러오는 중입니다..."):

                music_items = get_music_chart()

            if not music_items:

                st.warning("음악 차트 데이터가 없습니다.")

            else:

                today = datetime.now(
                    ZoneInfo("Asia/Seoul")
                ).date()

                rows = []

                for rank, item in enumerate(
                    music_items,
                    start=1
                ):

                    snippet = item.get("snippet", {})
                    statistics = item.get("statistics", {})

                    published_at = snippet.get(
                        "publishedAt", ""
                    )

                    try:

                        published_date = datetime.fromisoformat(
                            published_at.replace("Z", "+00:00")
                        ).date()

                        days = (
                            today - published_date
                        ).days

                        days_display = (
                            f"{max(0, days) + 1}일째"
                        )

                        published_display = (
                            published_date.strftime("%Y-%m-%d")
                        )

                    except (ValueError, TypeError):

                        days_display = "정보 없음"
                        published_display = "정보 없음"

                    like_value = statistics.get("likeCount")

                    rows.append({
                        "순위": rank,
                        "제목": snippet.get("title", "제목 없음"),
                        "채널명": snippet.get(
                            "channelTitle", "정보 없음"
                        ),
                        "조회수": safe_int(
                            statistics.get("viewCount")
                        ),
                        "좋아요 수": (
                            safe_int(like_value)
                            if like_value is not None
                            else None
                        ),
                        "공개일": published_display,
                        "공개 며칠째": days_display
                    })

                st.divider()

                df = pd.DataFrame(rows)
                display_df = df.copy()

                display_df["조회수"] = (
                    display_df["조회수"].apply(
                        lambda x: f"{x:,}회"
                    )
                )

                display_df["좋아요 수"] = (
                    display_df["좋아요 수"].apply(
                        lambda x: (
                            f"{int(x):,}개"
                            if pd.notna(x)
                            else "비공개"
                        )
                    )
                )

                st.dataframe(
                    display_df,
                    use_container_width=True,
                    hide_index=True,
                    height=430
                )

                st.divider()
                st.subheader("📊 음악 차트 조회수")

                sorted_rows = list(reversed(rows))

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
                        marker_color="#2878B5",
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
                    showlegend=False
                )

                st.plotly_chart(
                    fig_music,
                    use_container_width=True
                )

                st.caption(
                    "공개 며칠째는 한국 날짜 기준이며 공개일을 1일째로 계산합니다."
                )

        except requests.exceptions.Timeout:
            st.error("음악 차트 요청 시간이 초과되었습니다.")

        except requests.exceptions.RequestException as e:
            st.error(f"네트워크 오류: {e}")

        except Exception as e:
            st.error(f"음악 차트 오류: {e}")


# ==================================================
# 16. 댓글 분석 탭
# ==================================================

with tab_comments:

    st.subheader("💬 유튜브 댓글 분석")

    st.write(
        "영상 ID를 입력하면 인기순 댓글을 최대 1,000개까지 수집합니다."
    )

    st.info(
        "영상 ID는 유튜브 주소에서 watch?v= 뒤에 있는 "
        "문자열입니다."
    )

    video_id_input = st.text_input(
        "유튜브 영상 ID",
        placeholder="예: dQw4w9WgXcQ",
        key="comment_video_id"
    )

    comment_limit = st.selectbox(
        "댓글 수집 개수",
        options=[100, 200, 300, 500, 700, 1000],
        index=5,
        key="comment_limit"
    )

    analyze_comments = st.button(
        "💬 댓글 분석하기",
        type="primary",
        use_container_width=True,
        key="comment_search"
    )

    if analyze_comments:

        video_id = video_id_input.strip()

        if not re.fullmatch(
            r"[A-Za-z0-9_-]{11}",
            video_id
        ):

            st.error(
                "올바른 11자리 유튜브 영상 ID를 입력해 주세요."
            )

        else:

            try:

                with st.spinner(
                    f"댓글을 최대 {comment_limit:,}개 수집하고 있습니다..."
                ):

                    comments = get_video_comments(
                        video_id,
                        max_comments=comment_limit
                    )

                st.divider()
                st.subheader("📊 댓글 수집 결과")

                st.metric(
                    "수집된 댓글 수",
                    f"{len(comments):,}개"
                )

                if not comments:

                    st.warning(
                        "수집된 댓글이 없습니다. "
                        "댓글이 비활성화된 영상인지 확인해 주세요."
                    )

                else:

                    # ----------------------------------
                    # 좋아요 TOP 3
                    # ----------------------------------

                    st.divider()

                    st.subheader(
                        "🏆 좋아요가 가장 많은 댓글 TOP 3"
                    )

                    top_comments = sorted(
                        comments,
                        key=lambda x: x["좋아요 수"],
                        reverse=True
                    )[:3]

                    top_columns = st.columns(3)

                    medals = ["🥇 1위", "🥈 2위", "🥉 3위"]

                    for index, comment in enumerate(
                        top_comments
                    ):

                        with top_columns[index]:

                            st.markdown(
                                f"### {medals[index]}"
                            )

                            st.metric(
                                "❤️ 좋아요",
                                format_number(
                                    comment["좋아요 수"]
                                ) + "개"
                            )

                            st.markdown(
                                f"**{comment['작성자']}**"
                            )

                            st.write(comment["내용"])

                            st.caption(
                                "작성일: " +
                                format_date(comment["작성일"])
                            )

                    # ----------------------------------
                    # 댓글 목록
                    # ----------------------------------

                    st.divider()
                    st.subheader("📋 전체 댓글 목록")

                    table_rows = []

                    for index, comment in enumerate(
                        comments,
                        start=1
                    ):

                        table_rows.append({
                            "순위": index,
                            "댓글 내용": comment["내용"],
                            "좋아요 수": comment["좋아요 수"],
                            "작성자": comment["작성자"],
                            "작성일": format_date(
                                comment["작성일"]
                            )
                        })

                    comment_df = pd.DataFrame(table_rows)

                    display_comments = comment_df.copy()

                    display_comments["좋아요 수"] = (
                        display_comments["좋아요 수"].apply(
                            lambda x: f"{x:,}개"
                        )
                    )

                    st.dataframe(
                        display_comments,
                        use_container_width=True,
                        hide_index=True,
                        height=600
                    )

                    # ----------------------------------
                    # 댓글 좋아요 TOP 10
                    # ----------------------------------

                    st.divider()
                    st.subheader("❤️ 댓글 좋아요 TOP 10")

                    top10 = sorted(
                        comments,
                        key=lambda x: x["좋아요 수"],
                        reverse=True
                    )[:10]

                    graph_rows = list(reversed(top10))

                    fig_comments = go.Figure()

                    fig_comments.add_trace(
                        go.Bar(
                            x=[
                                c["좋아요 수"]
                                for c in graph_rows
                            ],
                            y=[
                                f"{i + 1}위. {c['작성자']}"
                                for i, c in enumerate(graph_rows)
                            ],
                            orientation="h",
                            marker_color="#C83D59",
                            customdata=[
                                [c["내용"]]
                                for c in graph_rows
                            ],
                            hovertemplate=(
                                "<b>%{y}</b><br>"
                                "좋아요: %{x:,}개<br>"
                                "%{customdata[0]}"
                                "<extra></extra>"
                            )
                        )
                    )

                    fig_comments.update_layout(
                        height=450,
                        template="plotly_white",
                        xaxis_title="좋아요 수",
                        yaxis_title="",
                        showlegend=False
                    )

                    st.plotly_chart(
                        fig_comments,
                        use_container_width=True
                    )

                    # ==================================
                    # 영어 단어 분석
                    # ==================================

                    st.divider()
                    st.subheader("🇺🇸 영어 댓글 분석")

                    english_counts = analyze_english_words(
                        comments
                    )

                    if english_counts:

                        e1, e2 = st.columns(2)

                        e1.metric(
                            "영어 단어 총 등장 횟수",
                            f"{sum(english_counts.values()):,}회"
                        )

                        e2.metric(
                            "고유 영어 단어 수",
                            f"{len(english_counts):,}개"
                        )

                        st.subheader(
                            "☁️ 영어 워드 클라우드"
                        )

                        english_fig = create_english_wordcloud(
                            english_counts
                        )

                        st.pyplot(
                            english_fig,
                            use_container_width=True
                        )

                        plt.close(english_fig)

                        st.subheader(
                            "🔤 영어 단어 TOP 20"
                        )

                        english_df = pd.DataFrame(
                            english_counts.most_common(20),
                            columns=["영어 단어", "등장 횟수"]
                        )

                        english_df.insert(
                            0,
                            "순위",
                            range(1, len(english_df) + 1)
                        )

                        st.dataframe(
                            english_df,
                            use_container_width=True,
                            hide_index=True
                        )

                    else:

                        st.info(
                            "분석할 영어 단어가 없습니다."
                        )

                    # ==================================
                    # 한국어 명사 분석
                    # ==================================

                    st.divider()

                    st.subheader(
                        "🇰🇷 한국어 댓글 명사 분석"
                    )

                    st.write(
                        "Kiwi 형태소 분석기로 한국어 댓글의 명사만 추출합니다."
                    )

                    st.caption(
                        "일반명사(NNG) 및 고유명사(NNP) · "
                        "두 글자 이상 · 불용어 제외"
                    )

                    with st.spinner(
                        "한국어 형태소를 분석하고 있습니다..."
                    ):

                        korean_counts = analyze_korean_nouns(
                            comments
                        )

                    if korean_counts:

                        total_nouns = sum(
                            korean_counts.values()
                        )

                        unique_nouns = len(korean_counts)

                        k1, k2 = st.columns(2)

                        k1.metric(
                            "한국어 명사 총 등장 횟수",
                            f"{total_nouns:,}회"
                        )

                        k2.metric(
                            "고유 명사 수",
                            f"{unique_nouns:,}개"
                        )

                        # TOP 15 가로 막대그래프

                        st.divider()

                        st.subheader(
                            "📊 자주 등장한 한국어 명사 TOP 15"
                        )

                        top15 = korean_counts.most_common(15)

                        top15_df = pd.DataFrame(
                            top15,
                            columns=["명사", "등장 횟수"]
                        )

                        top15_df = top15_df.sort_values(
                            "등장 횟수",
                            ascending=True
                        )

                        fig_korean = go.Figure()

                        fig_korean.add_trace(
                            go.Bar(
                                x=top15_df["등장 횟수"],
                                y=top15_df["명사"],
                                orientation="h",
                                marker_color="#2878B5",
                                text=top15_df["등장 횟수"],
                                textposition="outside",
                                hovertemplate=(
                                    "<b>%{y}</b><br>"
                                    "등장 횟수: %{x:,}회"
                                    "<extra></extra>"
                                )
                            )
                        )

                        fig_korean.update_layout(
                            height=600,
                            template="plotly_white",
                            xaxis_title="등장 횟수",
                            yaxis_title="명사",
                            showlegend=False
                        )

                        st.plotly_chart(
                            fig_korean,
                            use_container_width=True
                        )

                        # 한국어 워드 클라우드

                        st.divider()

                        st.subheader(
                            "☁️ 한국어 명사 워드 클라우드"
                        )

                        korean_fig = create_korean_wordcloud(
                            korean_counts
                        )

                        st.pyplot(
                            korean_fig,
                            use_container_width=True
                        )

                        plt.close(korean_fig)

                        st.caption(
                            "명사가 자주 등장할수록 글자가 크게 표시됩니다."
                        )

                        # TOP 15 표

                        st.subheader(
                            "🔤 한국어 명사 빈도 TOP 15"
                        )

                        korean_df = pd.DataFrame(
                            korean_counts.most_common(15),
                            columns=["명사", "등장 횟수"]
                        )

                        korean_df.insert(
                            0,
                            "순위",
                            range(1, len(korean_df) + 1)
                        )

                        st.dataframe(
                            korean_df,
                            use_container_width=True,
                            hide_index=True
                        )

                    else:

                        st.info(
                            "분석할 한국어 명사가 없습니다. "
                            "한국어 댓글이 있는지 확인해 주세요."
                        )

                    # ----------------------------------
                    # CSV 다운로드
                    # ----------------------------------

                    st.divider()

                    csv_data = comment_df.to_csv(
                        index=False
                    ).encode("utf-8-sig")

                    st.download_button(
                        label="📥 댓글 데이터 CSV 다운로드",
                        data=csv_data,
                        file_name=f"{video_id}_comments.csv",
                        mime="text/csv",
                        use_container_width=True
                    )

            except ValueError as e:

                st.error(str(e))

            except requests.exceptions.Timeout:

                st.error("댓글 수집 요청 시간이 초과되었습니다.")

            except requests.exceptions.RequestException as e:

                st.error(f"네트워크 오류: {e}")

            except Exception as e:

                st.error(
                    f"댓글 분석 오류: {e}"
                )


# ==================================================
# 17. 하단 안내
# ==================================================

st.divider()

st.caption(
    "데이터 제공: YouTube Data API v3 | "
    "한국어 형태소 분석: Kiwi | "
    "한글 폰트: NanumGothic"
)
