
import streamlit as st
import requests
from urllib.parse import urlparse, unquote

# -----------------------------------
# 페이지 설정
# -----------------------------------
st.set_page_config(
    page_title="YouTube 채널 정보 조회",
    page_icon="📺",
    layout="wide"
)

st.title("📺 YouTube 채널 정보 조회")
st.write("유튜브 채널 주소를 입력하면 채널의 주요 통계를 조회합니다.")

st.divider()


# -----------------------------------
# 채널 URL 분석
# -----------------------------------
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
        raise ValueError("올바른 유튜브 주소를 입력해 주세요.")

    path = unquote(parsed.path).strip("/")
    parts = path.split("/")

    # 채널 ID 형식
    if len(parts) >= 2 and parts[0].lower() == "channel":
        channel_id = parts[1]

        if not channel_id.startswith("UC"):
            raise ValueError("올바른 채널 ID가 아닙니다.")

        return "id", channel_id

    # 핸들 형식
    if parts and parts[0].startswith("@"):
        handle = parts[0]

        if len(handle) <= 1:
            raise ValueError("올바른 채널 핸들이 아닙니다.")

        return "forHandle", handle

    raise ValueError(
        "지원하지 않는 채널 주소입니다.\n"
        "@핸들 또는 /channel/UC... 형식을 입력해 주세요."
    )


# -----------------------------------
# YouTube API 요청
# -----------------------------------
def get_channel_info(channel_url):

    api_key = st.secrets.get("YOUTUBE_API_KEY")

    if not api_key:
        raise ValueError(
            "YOUTUBE_API_KEY가 설정되지 않았습니다. "
            "Streamlit Secrets를 확인해 주세요."
        )

    search_type, search_value = parse_channel_url(channel_url)

    api_url = "https://www.googleapis.com/youtube/v3/channels"

    params = {
        "part": "snippet,statistics",
        search_type: search_value,
        "key": api_key
    }

    response = requests.get(
        api_url,
        params=params,
        timeout=30
    )

    try:
        data = response.json()
    except ValueError:
        data = {}

    if not response.ok:
        error_message = data.get("error", {}).get(
            "message",
            "YouTube API 요청에 실패했습니다."
        )
        raise ValueError(error_message)

    if not data.get("items"):
        raise ValueError("해당 채널을 찾을 수 없습니다.")

    return data["items"][0]


# -----------------------------------
# 사용자 입력
# -----------------------------------
channel_url = st.text_input(
    "유튜브 채널 주소",
    placeholder="https://www.youtube.com/@GoogleDevelopers"
)

search_button = st.button(
    "채널 정보 조회",
    type="primary",
    use_container_width=True
)


# -----------------------------------
# 결과 출력
# -----------------------------------
if search_button:

    if not channel_url.strip():
        st.warning("유튜브 채널 주소를 입력해 주세요.")

    else:
        try:
            with st.spinner("채널 정보를 조회하고 있습니다..."):

                channel = get_channel_info(channel_url)

            # API 응답에서 필요한 정보 추출
            snippet = channel.get("snippet", {})
            statistics = channel.get("statistics", {})

            channel_name = snippet.get(
                "title",
                "정보 없음"
            )

            subscriber_count = statistics.get(
                "subscriberCount"
            )

            view_count = statistics.get(
                "viewCount",
                "0"
            )

            video_count = statistics.get(
                "videoCount",
                "0"
            )

            # 숫자에 천 단위 쉼표 표시
            subscriber_display = (
                f"{int(subscriber_count):,}명"
                if subscriber_count is not None
                else "비공개"
            )

            view_display = f"{int(view_count):,}회"
            video_display = f"{int(video_count):,}개"

            st.divider()

            st.subheader("📊 채널 조회 결과")

            # 채널 이름
            st.markdown(f"### 🎬 {channel_name}")

            st.divider()

            # 주요 통계
            col1, col2, col3 = st.columns(3)

            with col1:
                st.metric(
                    label="👥 구독자 수",
                    value=subscriber_display
                )

            with col2:
                st.metric(
                    label="👁️ 총 조회수",
                    value=view_display
                )

            with col3:
                st.metric(
                    label="🎞️ 영상 수",
                    value=video_display
                )

        except ValueError as e:
            st.error(str(e))

        except requests.exceptions.Timeout:
            st.error("API 요청 시간이 초과되었습니다. 다시 시도해 주세요.")

        except requests.exceptions.RequestException as e:
            st.error(f"네트워크 오류: {e}")

        except Exception as e:
            st.error(f"예상하지 못한 오류가 발생했습니다: {e}")


# -----------------------------------
# 사용 안내
# -----------------------------------
with st.expander("ℹ️ 사용 방법"):
    st.markdown("""
    **지원하는 채널 주소**

    - https://www.youtube.com/@채널핸들
    - https://www.youtube.com/channel/UCxxxxxxxx

    **조회 항목**

    - 채널 이름
    - 구독자 수
    - 총 조회수
    - 영상 수

    구독자 수가 비공개인 경우 '비공개'로 표시됩니다.
    """)

