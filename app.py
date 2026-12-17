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

# 2. 서버 내장 30종 무료 한글 폰트 경로 매핑
N = "/usr/share/fonts/truetype/nanum/"
U = "/usr/share/fonts/truetype/unfonts-"
B = "/usr/share/fonts/truetype/baekmuk/"
O = "/usr/share/fonts/opentype/noto/"

FONT_MAP = {
    "1. 둥근고딕 Bold (나눔스퀘어라운드)": N + "NanumSquareRoundB.ttf",
    "2. 둥근고딕 극굵게 (나눔스퀘어라운드 EB)": N + "NanumSquareRoundEB.ttf",
    "3. 둥근고딕 기본 (나눔스퀘어라운드 R)": N + "NanumSquareRoundR.ttf",
    "4. 나눔고딕 Bold": N + "NanumGothicBold.ttf",
    "5. 나눔고딕 극굵게 (ExtraBold)": N + "NanumGothicExtraBold.ttf",
    "6. 나눔고딕 기본": N + "NanumGothic.ttf",
    "7. 나눔바른고딕 Bold": N + "NanumBarunGothicBold.ttf",
    "8. 나눔바른고딕 기본": N + "NanumBarunGothic.ttf",
    "9. 나눔스퀘어 Bold": N + "NanumSquareB.ttf",
    "10. 나눔스퀘어 극굵게 (ExtraBold)": N + "NanumSquareEB.ttf",
    "11. 나눔스퀘어 기본": N + "NanumSquareR.ttf",
    "12. 나눔명조 Bold": N + "NanumMyeongjoBold.ttf",
    "13. 나눔명조 극굵게 (ExtraBold)": N + "NanumMyeongjoExtraBold.ttf",
    "14. 나눔명조 기본": N + "NanumMyeongjo.ttf",
    "15. 나눔바른펜 Bold": N + "NanumBarunpenB.ttf",
    "16. 나눔바른펜 기본": N + "NanumBarunpenR.ttf",
    "17. 감성 붓글씨 (나눔손글씨 붓)": N + "NanumBrush.ttf",
    "18. 감성 펜글씨 (나눔손글씨 펜)": N + "NanumPen.ttf",
    "19. 단정한 돋움 (은돋움 Bold)": U + "core/UnDotumBold.ttf",
    "20. 클래식 바탕 (은바탕 Bold)": U + "core/UnBatangBold.ttf",
    "21. 둥근 굴림 (은디나루 Bold)": U + "core/UnDinaruBold.ttf",
    "22. 레트로 궁서체 (은궁서)": U + "core/UnGungseo.ttf",
    "23. 그래픽 제목체 (은그래픽 Bold)": U + "core/UnGraphicBold.ttf",
    "24. 붓글씨 흘림체 (은필기)": U + "core/UnPilgiBold.ttf",
    "25. 신문 헤드라인 (은신문)": U + "extra/UnShinmun.ttf",
    "26. 타자기 감성 (은타자)": U + "extra/UnTaza.ttf",
    "27. 포스터 헤드라인 (백묵 헤드라인)": B + "hline.ttf",
    "28. 기본 굴림체 (백묵 굴림)": B + "gulim.ttf",
    "29. 구글 표준 고딕 (Noto Sans KR)": O + "NotoSansCJK-Bold.ttc",
    "30. 구글 표준 명조 (Noto Serif KR)": O + "NotoSerifCJK-Bold.ttc"
}

# 3. 사이드바 설정 (API 키, 규격, 폰트, 색상, 크기, 위치)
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
    tone_option = st.selectbox(
        "AI 문구 스타일",
        ["궁금증 유발 (클릭 유도)", "감성적이고 따뜻한 톤", "핵심 정보 요약 (꿀팁형)"]
    )
    
    st.divider()
    st.header("🎨 자막 디자인 & 위치 조절")
    font_choice = st.selectbox("폰트 스타일 (30종)", list(FONT_MAP.keys()))
    color_choice = st.selectbox(
        "폰트 색상",
        ["자동 추천 (배경 밝기 분석)", "순백색 (검은 테두리)", "시선강탈 노랑 (검은 테두리)", "딥블랙 (흰색 테두리)", "핫핑크 포인트 (흰색 테두리)"]
    )
    font_pt = st.slider("폰트 크기 조절 (pt)", min_value=1, max_value=100, value=75, step=1)
    pos_y_pct = st.slider("세로(위/아래) 위치 (%)", min_value=5, max_value=95, value=82, step=1)
    pos_x_pct = st.slider("가로(좌/우) 위치 (%)", min_value=10, max_value=90, value=50, step=1)

# 4. 유틸리티 및 렌더링 함수
def get_target_size(opt):
    if "4:5" in opt:
        return (1080, 1350)
    elif "1:1" in opt:
        return (1080, 1080)
    return (1080, 1920)

def get_font_path(choice):
    candidates = [
        FONT_MAP.get(choice, ""),
        N + "NanumSquareRoundEB.ttf",
        N + "NanumGothicBold.ttf"
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    return None

def determine_colors(base_img, y_pct, c_opt):
    presets = {
        "순백색 (검은 테두리)": ((255, 255, 255, 255), (0, 0, 0, 255)),
        "시선강탈 노랑 (검은 테두리)": ((255, 230, 0, 255), (0, 0, 0, 255)),
        "딥블랙 (흰색 테두리)": ((20, 20, 20, 255), (255, 255, 255, 255)),
        "핫핑크 포인트 (흰색 테두리)": ((255, 50, 130, 255), (255, 255, 255, 255))
    }
    if c_opt in presets:
        return presets[c_opt]
        
    W, H = base_img.size
    cy = int(H * (y_pct / 100.0))
    y1 = max(0, cy - int(H * 0.1))
    y2 = min(H, cy + int(H * 0.1))
    crop_box = (int(W * 0.1), y1, int(W * 0.9), max(y1 + 10, y2))
    avg_brightness = np.mean(np.array(base_img.crop(crop_box).convert("L")))
    
    if avg_brightness > 145:
        return (15, 15, 15, 255), (255, 255, 255, 255)
    return (255, 255, 255, 255), (0, 0, 0, 255)

def create_text_overlay(base_img, text, size, y_pct, x_pct, f_pt, f_choice, c_choice):
    W, H = size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    lines = []
    for line in text.split("\n"):
        cleaned = line.strip()
        if cleaned:
            lines.extend(textwrap.wrap(cleaned, width=16))
    final_text = "\n".join(lines[:3])
    if not final_text:
        return overlay
        
    f_path = get_font_path(f_choice)
    pixel_size = max(10, int(f_pt * 1.45))
    font = ImageFont.truetype(f_path, pixel_size) if f_path else ImageFont.load_default()
    
    line_spacing = int(pixel_size * 0.25)
    stroke_w = max(2, int(pixel_size * 0.08))
    
    bbox = draw.multiline_textbbox((0, 0), final_text, font=font, spacing=line_spacing, align="center", stroke_width=stroke_w)
    text_w = bbox[2] - bbox[0]
    text_h = bbox[3] - bbox[1]
    
    tx = (W * (x_pct / 100.0)) - (text_w / 2)
    ty = (H * (y_pct / 100.0)) - (text_h / 2)
    
    fill_c, stroke_c = determine_colors(base_img, y_pct, c_choice)
    draw.multiline_text(
        (tx, ty),
        final_text,
        font=font,
        fill=fill_c,
        spacing=line_spacing,
        align="center",
        stroke_width=stroke_w,
        stroke_fill=stroke_c
    )
    return overlay

def process_image(img, text, size, y_pct, x_pct, f_pt, f_choice, c_choice):
    resized = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    overlay = create_text_overlay(resized, text, size, y_pct, x_pct, f_pt, f_choice, c_choice)
    return Image.alpha_composite(resized, overlay).convert("RGB")

def process_video(v_path, p_img, text, size, y_pct, x_pct, f_pt, f_choice, c_choice):
    W, H = size
    clip = VideoFileClip(v_path)
    if clip.duration > 20:
        clip = clip.subclip(0, 20)
        
    if (clip.w / clip.h) > (W / H):
        c_res = clip.resize(height=H)
        c_crop = c_res.crop(x1=(c_res.w - W) / 2, x2=(c_res.w + W) / 2)
    else:
        c_res = clip.resize(width=W)
        c_crop = c_res.crop(y1=(c_res.h - H) / 2, y2=(c_res.h + H) / 2)
        
    res_p = ImageOps.fit(p_img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    ov_np = np.array(create_text_overlay(res_p, text, size, y_pct, x_pct, f_pt, f_choice, c_choice))
    final_v = CompositeVideoClip([c_crop, ImageClip(ov_np).set_duration(c_crop.duration)])
    
    out_t = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    final_v.write_videofile(out_t.name, codec="libx264", audio_codec="aac", fps=24, preset="ultrafast", logger=None)
    clip.close()
    final_v.close()
    return out_t.name

# 5. 메인 화면: 업로드 및 AI 실행
uploaded_file = st.file_uploader("편집할 사진 또는 짧은 영상을 업로드하세요 (JPG, PNG, MP4, MOV)", type=["jpg", "jpeg", "png", "webp", "mp4", "mov"])

if uploaded_file is not None:
    ext = uploaded_file.name.split(".")[-1].lower()
    is_vid = ext in ["mp4", "mov"]
    
    if st.session_state.get("last_file") != uploaded_file.name:
        st.session_state["processed"] = False
        st.session_state["last_file"] = uploaded_file.name
        st.session_state.pop("video_rendered", None)
        
        if is_vid:
            tf = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}")
            tf.write(uploaded_file.read())
            st.session_state["temp_video_path"] = tf.name
            clip = VideoFileClip(tf.name)
            st.session_state["preview_image"] = Image.fromarray(clip.get_frame(min(1.0, clip.duration / 2)))
            clip.close()
        else:
            st.session_state["preview_image"] = Image.open(uploaded_file)
            
    if is_vid:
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
                    prompt = (
                        f"첨부된 이미지를 분석해서 인스타그램과 쓰레드 게시물 위에 넣을 시선 집중 후킹 문구 2줄을 한국어로 작성해줘. "
                        f"스타일: {tone_option}. "
                        f"조건: 한 줄당 공백 포함 14자 이내로 짧고 강렬하게 작성, 반드시 딱 2줄로만 줄바꿈, 따옴표·번호·이모지·부가설명 없이 순수 텍스트 2줄만 출력."
                    )
                    res = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=[st.session_state["preview_image"], prompt]
                    )
                    st.session_state["hooking_text"] = res.text.strip()
                    st.session_state["processed"] = True
                except Exception as e:
                    st.error(f"AI 호출 중 오류가 발생했습니다: {e}")

# 6. 결과 확인, 실시간 편집 및 다운로드
if st.session_state.get("processed"):
    st.divider()
    st.subheader("✏️ AI 추천 문구 확인 및 수정")
    edited_text = st.text_area("문구를 수정하거나 왼쪽 사이드바에서 폰트·크기·위치를 조절하면 즉시 반영됩니다.", value=st.session_state["hooking_text"], height=80)
    t_size = get_target_size(ratio_option)
    
    if is_vid:
