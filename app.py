import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
import numpy as np
import io
import textwrap
import tempfile
import os
import urllib.request

# 1. 웹페이지 기본 설정
st.set_page_config(page_title="인스타/쓰레드 자동 편집 콘솔", page_icon="✨", layout="centered")
st.title("✨ 인스타/쓰레드 사진 & 후킹 문구 자동 생성기")
st.caption("사진을 올리면 인스타 규격 자동 리사이징 + AI 2줄 후킹 문구 합성을 무료로 처리합니다.")

# 2. 사이드바 설정 (Secrets 자동 불러오기)
with st.sidebar:
    st.header("⚙️ 기본 설정")
    if "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
        st.success("✅ 서버 API 키가 자동 연결되었습니다.")
    else:
        api_key = st.text_input("Google Gemini API 키 입력", type="password", help="Google AI Studio에서 발급받은 키를 입력하세요.")

    ratio_option = st.selectbox(
        "출력 사이즈 (인스타그램 규격)",
        ["4:5 세로형 피드 (1080x1350)", "1:1 정사각형 피드 (1080x1080)", "9:16 릴스/스토리 (1080x1920)"]
    )
    
    text_position = st.radio("후킹 문구 배치 위치", ["하단 배치", "상단 배치", "중앙 배치"])
    tone_option = st.selectbox("AI 문구 스타일", ["궁금증 유발 (클릭 유도)", "감성적이고 따뜻한 톤", "핵심 정보 요약 (꿀팁형)"])

# 사이즈 매핑 함수
def get_target_size(option):
    if "4:5" in option:
        return (1080, 1350)
    elif "1:1" in option:
        return (1080, 1080)
    else:
        return (1080, 1920)

# 이미지 리사이징 및 텍스트 합성 함수
def process_image(image, hooking_text, target_size, position):
    # 1) 피사체 중심 자동 크롭 및 리사이징
    resized_img = ImageOps.fit(image, target_size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    resized_img = resized_img.convert("RGBA")
    
    # 2) 반투명 배경 레이어 생성
    overlay = Image.new("RGBA", resized_img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    # 3) 폰트 로드 (GitHub에 올린 font.ttf 사용)
    font_size = 56
    font_paths = [
        "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumBarunGothicBold.ttf"
    ]
    font = None
    for path in font_paths:
        if os.path.exists(path):
            font = ImageFont.truetype(path, font_size)
            break
    if font is None:
        font = ImageFont.load_default()
    
    # 4) 긴 줄 자동 줄바꿈 처리
    lines = []
    for raw_line in hooking_text.split("\n"):
        wrapped = textwrap.wrap(raw_line.strip(), width=18)
        lines.extend(wrapped)
    final_text = "\n".join(lines[:3]) # 최대 3줄까지만 깔끔하게 표시

    # 5) 텍스트 영역 크기 계산
    bbox = draw.multiline_textbbox((0, 0), final_text, font=font, spacing=18, align="center")
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    
    W, H = target_size
    pad_x, pad_y = 60, 40
    box_w = text_w + pad_x * 2
    box_h = text_h + pad_y * 2
    
    box_x = (W - box_w) / 2
    if position == "상단 배치":
        box_y = 120
    elif position == "중앙 배치":
        box_y = (H - box_h) / 2
    else: # 하단 배치
        box_y = H - box_h - 140
        
    # 6) 둥근 반투명 검은색 배경 박스 그리기
    draw.rounded_rectangle(
        [box_x, box_y, box_x + box_w, box_y + box_h],
        radius=30,
        fill=(0, 0, 0, 175)
    )
    
    # 7) 흰색 텍스트 그리기
    text_x = (W - text_w) / 2
    text_y = box_y + pad_y
    draw.multiline_text((text_x, text_y), final_text, font=font, fill=(255, 255, 255, 255), spacing=18, align="center")
    
    # 원본과 텍스트 레이어 합성
    combined = Image.alpha_composite(resized_img, overlay).convert("RGB")
    return combined

# 3. 메인 화면: 파일 업로드 및 실행
uploaded_file = st.file_uploader("편집할 사진을 업로드하세요 (JPG, PNG, WEBP)", type=["jpg", "jpeg", "png", "webp"])

if uploaded_file is not None:
    original_image = Image.open(uploaded_file)
    st.image(original_image, caption="업로드된 원본 사진", width=300)
    
    if st.button("🚀 AI 후킹 문구 생성 및 자동 편집 실행", type="primary"):
        if not api_key:
            st.error("왼쪽 사이드바에 Google Gemini API 키를 먼저 입력해주세요!")
        else:
            with st.spinner("AI가 사진을 분석하고 인스타 규격으로 편집 중입니다..."):
                try:
                    # Gemini API 호출 (무료 Flash 모델)
                    client = genai.Client(api_key=api_key)
                    prompt = f"""
                    첨부된 이미지를 분석해서 인스타그램과 쓰레드 게시물 사진 위에 넣을 시선 집중 후킹 문구 2줄을 한국어로 작성해줘.
                    - 스타일: {tone_option}
                    - 조건 1: 한 줄당 공백 포함 15자 이내로 짧고 강렬하게 작성할 것
                    - 조건 2: 반드시 딱 2줄로만 줄바꿈해서 출력할 것
                    - 조건 3: 따옴표, 번호, 이모지, 부가 설명 없이 순수 텍스트 2줄만 출력할 것
                    """
                    
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[original_image, prompt]
                    )
                    generated_text = response.text.strip()
                    
                    # 세션 상태에 저장 (사용자가 문구를 직접 수정할 수 있도록)
                    st.session_state["hooking_text"] = generated_text
                    st.session_state["processed"] = True
                    
                except Exception as e:
                    st.error(f"AI 호출 중 오류가 발생했습니다: {e}")

# 4. 결과 확인 및 문구 미세 수정 기능
if st.session_state.get("processed"):
    st.divider()
    st.subheader("✏️ AI 추천 문구 확인 및 수정")
    edited_text = st.text_area("문구가 마음에 들지 않으면 여기서 직접 수정 후 바로 반영할 수 있습니다.", value=st.session_state["hooking_text"], height=80)
    
    target_size = get_target_size(ratio_option)
    final_image = process_image(original_image, edited_text, target_size, text_position)
    
    st.subheader("✅ 완성된 인스타그램 게시물")
    st.image(final_image, use_container_width=True)
    
    # 다운로드 버튼
    buf = io.BytesIO()
    final_image.save(buf, format="JPEG", quality=95)
    st.download_button(
        label="📥 완성된 사진 다운로드 (JPG)",
        data=buf.getvalue(),
        file_name="insta_edited_post.jpg",
        mime="image/jpeg",
        type="primary"
    )
