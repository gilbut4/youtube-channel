
import streamlit as st
import requests
import json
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
st.write(
    "유튜브 채널 주소를 입력하면 YouTube Data API v3를 통해 "
    "채널의 기본 정보와 통계를 조회합니다."
)

st.divider()


# -----------------------------------
# 채널 URL 분석
# -----------------------------------
def parse_channel_url(url):
    """
    유튜브 채널 URL에서 핸들 또는 채널 ID 추출
    지원 형식:
    - https://www.youtube.com/@handle
    - https://www.youtube.com/channel/UCxxxx
    """

    url = url.strip()

    if not url:
        raise ValueError("유튜브 채널 주소를 입력해 주세요.")

    # 프로토콜이 생략된 경우 추가
    if "://" not in url:
        url = "https://" + url

    parsed = urlparse(url)
    hostname = (parsed.hostname or "").lower()

    # 유튜브 도메인 확인
    if hostname not in (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com"
    ):
        raise ValueError(
            "올바른 유튜브 주소가 아닙니다. "
            "youtube.com 주소를 입력해 주세요."
        )

    path = unquote(parsed.path).strip("/")
    parts = path.split("/")

    # 채널 ID 형식
    if len(parts) >= 2 and parts[0].lower() == "channel":
        channel_id = parts[1]

        if not channel_id.startswith("UC"):
            raise ValueError("올바른 채널 ID 형식이 아닙니다.")

        return "id", channel_id

    # 핸들 형식
    if parts and parts[0].startswith("@"):
        handle = parts[0]

        if len(handle) <= 1:
            raise ValueError("올바른 채널 핸들이 아닙니다.")

        return "forHandle", handle

    raise ValueError(
        "지원하지 않는 채널 주소입니다.\n"
        "https://www.youtube.com/@핸들 또는\n"
        "https://www.youtube.com/channel/UC... 형식을 입력해 주세요."
    )


# -----------------------------------
# YouTube API 요청
# -----------------------------------
def get_channel_info(channel_url):

    # Streamlit Secrets에서 API 키 가져오기
    api_key = st.secrets.get("YOUTUBE_API_KEY")

    if not api_key:
        raise ValueError(
            "YOUTUBE_API_KEY가 설정되지 않았습니다. "
            "Streamlit Cloud의 Secrets 설정을 확인해 주세요."
        )

    # URL 분석
    search_type, search_value = parse_channel_url(channel_url)

    # YouTube Data API v3 요청 주소
    api_url = "https://www.googleapis.com/youtube/v3/channels"

    # API 요청 파라미터
    params = {
        "part": "id,snippet,statistics",
        search_type: search_value,
        "key": api_key
    }

    # API 호출
    response = requests.get(
        api_url,
        params=params,
        timeout=30
    )

    # HTTP 오류도 API 원문과 함께 전달
    try:
        response_data = response.json()
    except ValueError:
        response_data = {
            "error": response.text
        }

    if not response.ok:
        return response_data, response.status_code

    return response_data, response.status_code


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
# API 결과 출력
# -----------------------------------
if search_button:

    if not channel_url.strip():
        st.warning("유튜브 채널 주소를 입력해 주세요.")

    else:
        try:
            with st.spinner("유튜브 채널 정보를 가져오는 중입니다..."):

                result, status_code = get_channel_info(channel_url)

            st.divider()

            st.subheader("📊 YouTube API 응답")

            st.caption(f"HTTP 상태 코드: {status_code}")

            # API 응답에 포함된 오류도 원문 그대로 출력
            if status_code != 200:
                st.error("YouTube API 요청에 실패했습니다.")

            # API 응답 JSON 원문 출력
            st.json(result, expanded=True)

            # 결과 다운로드
            json_data = json.dumps(
                result,
                ensure_ascii=False,
                indent=2
            )

            st.download_button(
                label="JSON 응답 다운로드",
                data=json_data,
                file_name="youtube_channel_info.json",
                mime="application/json",
                use_container_width=True
            )

        except ValueError as e:
            st.error(str(e))

        except requests.exceptions.Timeout:
            st.error("YouTube API 요청 시간이 초과되었습니다. 다시 시도해 주세요.")

        except requests.exceptions.RequestException as e:
            st.error(f"네트워크 오류가 발생했습니다: {e}")

        except Exception as e:
            st.error(f"예상하지 못한 오류가 발생했습니다: {e}")


# -----------------------------------
# 사용 안내
# -----------------------------------
with st.expander("ℹ️ 사용 방법"):
    st.markdown("""
    **지원하는 채널 주소**

    1. 핸들 주소
       - https://www.youtube.com/@GoogleDevelopers

    2. 채널 ID 주소
       - https://www.youtube.com/channel/UC_x5XG1OV2P6uZZ5FSM9Ttw

    **조회 항목**

    - 채널 ID
    - 채널명
    - 채널 설명
    - 채널 생성일
    - 채널 썸네일
    - 국가 및 언어 정보(제공되는 경우)
    - 구독자 수(공개되는 경우)
    - 전체 조회수
    - 동영상 업로드 수

    API에서 반환한 JSON 응답을 별도 가공 없이 표시합니다.
    """)
