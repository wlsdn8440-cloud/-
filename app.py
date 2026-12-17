import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
import numpy as np
import io
import textwrap
import tempfile
import os

# 1. 웹페이지 기본 설정
st.set_page_config(page_title="인스타/쓰레드 자동 편집 콘솔", page_icon="✨", layout="centered")
st.title("✨ 인스타/쓰레드 사진 & 릴스 자동 생성기")
st.caption("사진이나 짧은 영상(MP4)을 올리면 인스타 규격 자동 리사이징 + AI 2줄 후킹 자막을 무료로 합성합니다.")

# 2. 사이드바 설정
with st.sidebar:
    st.header("⚙️ 기본 설정")
    if "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
        st.success("✅ 서버 API 키가 자동 연결되었습니다.")
    else:
        api_key = st.text_input("Google Gemini API 키 입력", type="password", help="Google AI Studio에서 발급받은 키를 입력하세요.")
    
    ratio_option = st.selectbox(
        "출력 사이즈 (인스타그램 규격)",
        ["4:5 세로형 피드 (1080x1350)", "9:16 릴스/쇼츠 (1080x1920)", "1:1 정사각형 피드 (1080x1080)"]
    )
    
    text_position = st.radio("후킹 문구 배치 위치", ["하단 배치", "상단 배치", "중앙 배치"])
    tone_option = st.selectbox("AI 문구 스타일", ["궁금증 유발 (클릭 유도)", "감성적이고 따뜻한 톤", "핵심 정보 요약 (꿀팁형)"])
    
    st.divider()
    st.header("🎨 자막 디자인 설정")
    font_choice = st.selectbox(
        "폰트 스타일 선택",
        ["둥근 고딕 (나눔스퀘어라운드 Bold)", "깔끔한 고딕 (나눔고딕 Bold)", "모던 고딕 (나눔바른고딕 Bold)", "감성 명조 (나눔명조 Bold)"]
    )
    color_choice = st.selectbox(
        "폰트 색상 선택",
        ["자동 추천 (배경 밝기 분석)", "순백색 (검은 테두리)", "시선강탈 노랑 (검은 테두리)", "딥블랙 (흰색 테두리)", "핫핑크 포인트 (흰색 테두리)"]
    )

def get_target_size(option):
    if "4:5" in option:
        return (1080, 1350)
    elif "1:1" in option:
        return (1080, 1080)
    else:
        return (1080, 1920)

# 선택된 폰트 경로 반환 함수
def get_font_path(choice):
    font_map = {
        "둥근 고딕 (나눔스퀘어라운드 Bold)": "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf",
        "깔끔한 고딕 (나눔고딕 Bold)": "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "모던 고딕 (나눔바른고딕 Bold)": "/usr/share/fonts/truetype/nanum/NanumBarunGothicBold.ttf",
        "감성 명조 (나눔명조 Bold)": "/usr/share/fonts/truetype/nanum/NanumMyeongjoBold.ttf"
    }
    selected_path = font_map.get(choice, "")
    fallback_paths = [
        selected_path,
        "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf",
        "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "/usr/share/fonts/truetype/nanum/NanumBarunGothicBold.ttf"
    ]
    for path in fallback_paths:
        if path and os.path.exists(path):
            return path
    return None

# 배경 밝기를 분석해 겹치지 않는 글자색/외곽선색 결정 함수
def determine_colors(base_image, position, color_option):
    if color_option == "순백색 (검은 테두리)":
        return (255, 255, 255, 255), (0, 0, 0, 255)
    elif color_option == "시선강탈 노랑 (검은 테두리)":
        return (255, 230, 0, 255), (0, 0, 0, 255)
    elif color_option == "딥블랙 (흰색 테두리)":
        return (20, 20, 20, 255), (255, 255, 255, 255)
    elif color_option == "핫핑크 포인트 (흰색 테두리)":
        return (255, 50, 130, 255), (255, 255, 255, 255)
    
    # '자동 추천' 선택 시 자막 위치 영역의 평균 밝기 계산
    W, H = base_image.size
    if position == "상단 배치":
        crop_area = base_image.crop((int(W*0.1), int(H*0.08), int(W*0.9), int(H*0.28)))
    elif position == "중앙 배치":
        crop_area = base_image.crop((int(W*0.1), int(H*0.4), int(W*0.9), int(H*0.6)))
    else:
        crop_area = base_image.crop((int(W*0.1), int(H*0.72), int(W*0.9), int(H*0.92)))
        
    gray = crop_area.convert("L")
    avg_brightness = np.mean(np.array(gray))
    
    # 배경이 밝으면(145 이상) 짙은 검은색 글씨 + 흰색 외곽선, 어두우면 흰색 글씨 + 검은색 외곽선
    if avg_brightness > 145:
        return (15, 15, 15, 255), (255, 255, 255, 255)
    else:
        return (255, 255, 255, 255), (0, 0, 0, 255)

# 배경 박스 없이 가로폭에 꽉 차는 투명 자막 오버레이 생성 함수
def create_text_overlay(base_image, hooking_text, target_size, position, font_choice, color_choice):
    W, H = target_size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    # 줄바꿈 정리 (최대 2~3줄)
    lines = []
    for raw_line in hooking_text.split("\n"):
        cleaned = raw_line.strip()
        if cleaned:
            wrapped = textwrap.wrap(cleaned, width=16)
            lines.extend(wrapped)
    final_text = "\n".join(lines[:3])
    if not final_text:
        return overlay

    font_path = get_font_path(font_choice)
    
    # 이미지 가로폭의 86%를 꽉 채우도록 최적의 폰트 크기 자동 탐색
    target_text_width = W * 0.86
    optimal_font_size = 50
    for test_size in range(130, 35, -2):
        test_font = ImageFont.truetype(font_path, test_size) if font_path else ImageFont.load_default()
        bbox = draw.multiline_textbbox((0, 0), final_text, font=test_font, spacing=20, align="center")
        if (bbox[2] - bbox[0]) <= target_text_width:
            optimal_font_size = test_size
            break
            
    font = ImageFont.truetype(font_path, optimal_font_size) if font_path else ImageFont.load_default()
    line_spacing = int(optimal_font_size * 0.25)
    stroke_w = max(4, int(optimal_font_size * 0.08)) # 글자 크기에 비례한 굵은 외곽선
    
    bbox = draw.multiline_textbbox((0, 0), final_text, font=font, spacing=line_spacing, align="center", stroke_width=stroke_w)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    
    text_x = (W - text_w) / 2
    if position == "상단 배치":
        text_y = int(H * 0.10)
    elif position == "중앙 배치":
        text_y = (H - text_h) / 2
    else:
        text_y = H - text_h - int(H * 0.11)
        
    fill_color, stroke_color = determine_colors(base_image, position, color_choice)
    
    # 배경 박스 없이 선명한 외곽선(stroke)이 적용된 텍스트 그리기
    draw.multiline_text(
        (text_x, text_y),
        final_text,
        font=font,
        fill=fill_color,
        spacing=line_spacing,
        align="center",
        stroke_width=stroke_w,
        stroke_fill=stroke_color
    )
    return overlay

# 사진 합성 함수
def process_image(image, hooking_text, target_size, position, font_choice, color_choice):
    resized_img = ImageOps.fit(image, target_size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    overlay = create_text_overlay(resized_img, hooking_text, target_size, position, font_choice, color_choice)
    return Image.alpha_composite(resized_img, overlay).convert("RGB")

# 영상 합성 함수
def process_video(video_path, preview_img, hooking_text, target_size, position, font_choice, color_choice):
    W, H = target_size
    clip = VideoFileClip(video_path)
    
    if clip.duration > 20:
        clip = clip.subclip(0, 20)
        
    target_ratio = W / H
    clip_ratio = clip.w / clip.h
    
    if clip_ratio > target_ratio:
        clip_resized = clip.resize(height=H)
        x_center = clip_resized.w / 2
        clip_cropped = clip_resized.crop(x1=x_center - W/2, x2=x_center + W/2)
    else:
        clip_resized = clip.resize(width=W)
        y_center = clip_resized.h / 2
        clip_cropped = clip_resized.crop(y1=y_center - H/2, y2=y_center + H/2)
        
    resized_preview = ImageOps.fit(preview_img, target_size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    overlay_pil = create_text_overlay(resized_preview, hooking_text, target_size, position, font_choice, color_choice)
    overlay_np = np.array(overlay_pil)
    txt_clip = ImageClip(overlay_np).set_duration(clip_cropped.duration)
    
    final_video = CompositeVideoClip([clip_cropped, txt_clip])
    
    out_temp = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    final_video.write_videofile(
        out_temp.name,
        codec="libx264",
        audio_codec="aac",
        fps=24,
        preset="ultrafast",
        logger=None
    )
    clip.close()
    final_video.close()
    return out_temp.name

# 3. 메인 화면: 파일 업로드
uploaded_file = st.file_uploader("편집할 사진 또는 짧은 영상을 업로드하세요 (JPG, PNG, MP4, MOV)", type=["jpg", "jpeg", "png", "webp", "mp4", "mov"])

if uploaded_file is not None:
    file_ext = uploaded_file.name.split(".")[-1].lower()
    is_video = file_ext in ["mp4", "mov"]
    
    if st.session_state.get("last_file") != uploaded_file.name:
        st.session_state["processed"] = False
        st.session_state["last_file"] = uploaded_file.name
        if "video_rendered" in st.session_state:
            del st.session_state["video_rendered"]
            
        if is_video:
            tfile = tempfile.NamedTemporaryFile(delete=False, suffix=f".{file_ext}")
            tfile.write(uploaded_file.read())
            st.session_state["temp_video_path"] = tfile.name
            
            clip = VideoFileClip(tfile.name)
            frame_time = min(1.0, clip.duration / 2)
            frame = clip.get_frame(frame_time)
            st.session_state["preview_image"] = Image.fromarray(frame)
            clip.close()
        else:
            st.session_state["preview_image"] = Image.open(uploaded_file)

    if is_video:
        st.video(st.session_state["temp_video_path"])
        st.info("💡 무료 서버 안정성을 위해 영상은 최대 20초 길이까지 자동 편집됩니다.")
    else:
        st.image(st.session_state["preview_image"], caption="업로드된 원본 사진", width=300)

    if st.button("🚀 AI 후킹 문구 생성 및 자동 편집 실행", type="primary"):
        if not api_key:
            st.error("왼쪽 사이드바에 Google Gemini API 키를 먼저 입력해주세요!")
        else:
            with st.spinner("AI가 장면을 분석하고 2줄 후킹 문구를 작성 중입니다..."):
                try:
                    client = genai.Client(api_key=api_key)
                    prompt = f"""
                    첨부된 이미지를 분석해서 인스타그램과 쓰레드 게시물 위에 넣을 시선 집중 후킹 문구 2줄을 한국어로 작성해줘.
                    - 스타일: {tone_option}
                    - 조건 1: 한 줄당 공백 포함 14자 이내로 짧고 강렬하게 작성할 것
                    - 조건 2: 반드시 딱 2줄로만 줄바꿈해서 출력할 것
                    - 조건 3: 따옴표, 번호, 이모지, 부가 설명 없이 순수 텍스트 2줄만 출력할 것
                    """
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[st.session_state["preview_image"], prompt]
                    )
                    st.session_state["hooking_text"] = response.text.strip()
