import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
from streamlit_drawable_canvas import st_canvas
import numpy as np
import io, textwrap, tempfile, os

st.set_page_config(page_title="인스타/쓰레드 자동 편집 콘솔", page_icon="✨", layout="centered")
st.title("✨ 인스타/쓰레드 사진 & 릴스 자동 생성기")
st.caption("사진 위 원하는 곳에 마우스로 네모 박스를 드래그해 그리면 그 위치와 크기에 맞춰 자막이 자동 배치됩니다!")

N, U, B, O = "/usr/share/fonts/truetype/nanum/", "/usr/share/fonts/truetype/unfonts-", "/usr/share/fonts/truetype/baekmuk/", "/usr/share/fonts/opentype/noto/"
FONT_MAP = {
    "1. 둥근고딕 Bold": N+"NanumSquareRoundB.ttf", "2. 둥근고딕 극굵게": N+"NanumSquareRoundEB.ttf", "3. 둥근고딕 기본": N+"NanumSquareRoundR.ttf",
    "4. 나눔고딕 Bold": N+"NanumGothicBold.ttf", "5. 나눔고딕 극굵게": N+"NanumGothicExtraBold.ttf", "6. 나눔고딕 기본": N+"NanumGothic.ttf",
    "7. 바른고딕 Bold": N+"NanumBarunGothicBold.ttf", "8. 바른고딕 기본": N+"NanumBarunGothic.ttf",
    "9. 나눔스퀘어 Bold": N+"NanumSquareB.ttf", "10. 나눔스퀘어 극굵게": N+"NanumSquareEB.ttf", "11. 나눔스퀘어 기본": N+"NanumSquareR.ttf",
    "12. 나눔명조 Bold": N+"NanumMyeongjoBold.ttf", "13. 나눔명조 극굵게": N+"NanumMyeongjoExtraBold.ttf", "14. 나눔명조 기본": N+"NanumMyeongjo.ttf",
    "15. 바른펜 Bold": N+"NanumBarunpenB.ttf", "16. 바른펜 기본": N+"NanumBarunpenR.ttf",
    "17. 손글씨 붓": N+"NanumBrush.ttf", "18. 손글씨 펜": N+"NanumPen.ttf",
    "19. 은돋움 Bold": U+"core/UnDotumBold.ttf", "20. 은바탕 Bold": U+"core/UnBatangBold.ttf", "21. 은디나루 Bold": U+"core/UnDinaruBold.ttf",
    "22. 은궁서체": U+"core/UnGungseo.ttf", "23. 은그래픽 Bold": U+"core/UnGraphicBold.ttf", "24. 은필기체": U+"core/UnPilgiBold.ttf",
    "25. 은신문체": U+"extra/UnShinmun.ttf", "26. 은타자체": U+"extra/UnTaza.ttf",
    "27. 백묵 헤드라인": B+"hline.ttf", "28. 백묵 굴림": B+"gulim.ttf",
    "29. NotoSans KR": O+"NotoSansCJK-Bold.ttc", "30. NotoSerif KR": O+"NotoSerifCJK-Bold.ttc"
}

with st.sidebar:
    st.header("⚙️ 기본 설정")
    if "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
        st.success("✅ 서버 API 키가 자동 연결되었습니다.")
    else:
        api_key = st.text_input("Google Gemini API 키 입력", type="password")
    ratio_option = st.selectbox("출력 사이즈", ["4:5 세로형 피드 (1080x1350)", "9:16 릴스/쇼츠 (1080x1920)", "1:1 정사각형 피드 (1080x1080)"])
    tone_option = st.selectbox("AI 문구 스타일", ["궁금증 유발 (클릭 유도)", "감성적이고 따뜻한 톤", "핵심 정보 요약 (꿀팁형)"])
    st.divider()
    st.header("🎨 자막 디자인 설정")
    font_choice = st.selectbox("폰트 스타일 (30종)", list(FONT_MAP.keys()))
    color_choice = st.selectbox("폰트 색상", ["자동 추천 (배경 밝기 분석)", "순백색 (검은 테두리)", "시선강탈 노랑 (검은 테두리)", "딥블랙 (흰색 테두리)", "핫핑크 포인트 (흰색 테두리)"])
    font_pt = st.slider("기본 폰트 크기 (pt)", min_value=1, max_value=100, value=75, step=1)

def get_target_size(opt):
    return (1080, 1350) if "4:5" in opt else ((1080, 1080) if "1:1" in opt else (1080, 1920))

def get_font_path(choice):
    for p in [FONT_MAP.get(choice, ""), N+"NanumSquareRoundEB.ttf", N+"NanumGothicBold.ttf"]:
        if p and os.path.exists(p): return p
    return None

def determine_colors(base_img, y_pct, c_opt):
    presets = {"순백색 (검은 테두리)": ((255,255,255,255),(0,0,0,255)), "시선강탈 노랑 (검은 테두리)": ((255,230,0,255),(0,0,0,255)), "딥블랙 (흰색 테두리)": ((20,20,20,255),(255,255,255,255)), "핫핑크 포인트 (흰색 테두리)": ((255,50,130,255),(255,255,255,255))}
    if c_opt in presets: return presets[c_opt]
    W, H = base_img.size
    cy = int(H * (y_pct / 100.0))
    y1, y2 = max(0, cy - int(H*0.1)), min(H, cy + int(H*0.1))
    box = (int(W*0.1), y1, int(W*0.9), max(y1+10, y2))
    return ((15,15,15,255),(255,255,255,255)) if np.mean(np.array(base_img.crop(box).convert("L"))) > 145 else ((255,255,255,255),(0,0,0,255))

def create_text_overlay(base_img, text, size, y_pct, x_pct, f_pt, f_choice, c_choice):
    W, H = size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    lines = [w for line in text.split("\n") if line.strip() for w in textwrap.wrap(line.strip(), width=16)]
    final_text = "\n".join(lines[:3])
    if not final_text: return overlay
    f_path = get_font_path(f_choice)
    opt_size = max(10, int(f_pt * 1.45))
    font = ImageFont.truetype(f_path, opt_size) if f_path else ImageFont.load_default()
    sp, sw = int(opt_size * 0.25), max(2, int(opt_size * 0.08))
    bb = draw.multiline_textbbox((0, 0), final_text, font=font, spacing=sp, align="center", stroke_width=sw)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx, ty = (W * (x_pct / 100.0)) - (tw / 2), (H * (y_pct / 100.0)) - (th / 2)
    fill_c, stroke_c = determine_colors(base_img, y_pct, c_choice)
    draw.multiline_text((tx, ty), final_text, font=font, fill=fill_c, spacing=sp, align="center", stroke_width=sw, stroke_fill=stroke_c)
    return overlay

def process_image(img, text, size, y_pct, x_pct, f_pt, f_choice, c_choice):
    res = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    return Image.alpha_composite(res, create_text_overlay(res, text, size, y_pct, x_pct, f_pt, f_choice, c_choice)).convert("RGB")

def process_video(v_path, p_img, text, size, y_pct, x_pct, f_pt, f_choice, c_choice):
    W, H = size
    clip = VideoFileClip(v_path)
    if clip.duration > 20: clip = clip.subclip(0, 20)
    c_crop = clip.resize(height=H).crop(x1=(clip.resize(height=H).w - W)/2, x2=(clip.resize(height=H).w + W)/2) if (clip.w / clip.h) > (W / H) else clip.resize(width=W).crop(y1=(clip.resize(width=W).h - H)/2, y2=(clip.resize(width=W).h + H)/2)
    res_p = ImageOps.fit(p_img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    ov_np = np.array(create_text_overlay(res_p, text, size, y_pct, x_pct, f_pt, f_choice, c_choice))
    final_v = CompositeVideoClip([c_crop, ImageClip(ov_np).set_duration(c_crop.duration)])
    out_t = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    final_v.write_videofile(out_t.name, codec="libx264", audio_codec="aac", fps=24, preset="ultrafast", logger=None)
    clip.close(); final_v.close()
    return out_t.name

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
    else:
        st.image(st.session_state["preview_image"], caption="업로드된 원본 사진", width=300)

    if st.button("🚀 AI 후킹 문구 생성 및 자동 편집 실행", type="primary"):
        if not api_key:
            st.error("왼쪽 사이드바에 Google Gemini API 키를 먼저 입력해주세요!")
        else:
            with st.spinner("AI가 장면을 분석하고 2줄 후킹 문구를 작성 중입니다..."):
                try:
                    client = genai.Client(api_key=api_key)
                    prompt = f"첨부된 이미지를 분석해서 인스타그램과 쓰레드 게시물 위에 넣을 시선 집중 후킹 문구 2줄을 한국어로 작성해줘. 스타일: {tone_option}. 조건: 한 줄당 공백 포함 14자 이내, 반드시 딱 2줄로만 줄바꿈, 따옴표/번호/이모지/부가설명 없이 순수 텍스트 2줄만 출력."
                    res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=[st.session_state["preview_image"], prompt])
                    st.session_state["hooking_text"] = res.text.strip()
                    st.session_state["processed"] = True
                except Exception as e:
                    st.error(f"AI 호출 중 오류가 발생했습니다: {e}")

if st.session_state.get("processed"):
    st.divider()
    st.subheader("✏️ 1. 텍스트 수정 & 2. 마우스 드래그로 영역 지정")
    edited_text = st.text_area("문구를 수정하면 아래 편집창과 최종 결과물에 즉시 반영됩니다.", value=st.session_state["hooking_text"], height=75)
    t_size = get_target_size(ratio_option)
    canvas_w = 380
    canvas_h = int(canvas_w * (t_size[1] / t_size[0]))
    bg_resized = ImageOps.fit(st.session_state["preview_image"], (canvas_w, canvas_h), method=Image.Resampling.LANCZOS)
    
    col1, col2 = st.columns([1, 1])
    with col1:
        st.caption("🖱️ **영역 지정 캔버스:** 사진 위 원하는 곳에 마우스를 드래그해 보라색 사각형을 그리면 그 크기와 위치에 자막이 들어갑니다. (지우려면 캔버스 아래 휴지통 클릭)")
        canvas_res = st_canvas(
            fill_color="rgba(138, 43, 226, 0.2)",
            stroke_width=3,
            stroke_color="#8A2BE2",
            background_image=bg_resized,
            update_streamlit=True,
            height=canvas_h,
            width=canvas_w,
            drawing_mode="rect",
            key=f"canvas_{ratio_option}"
        )
        
    pos_x_pct, pos_y_pct, dynamic_pt = 50.0, 82.0, font_pt
    if canvas_res.json_data is not None and len(canvas_res.json_data["objects"]) > 0:
        obj = canvas_res.json_data["objects"][-1]
        cur_w = obj["width"] * obj.get("scaleX", 1.0)
        cur_h = obj["height"] * obj.get("scaleY", 1.0)
        if cur_w > 15:
            center_x = obj["left"] + (cur_w / 2)
            center_y = obj["top"] + (cur_h / 2)
            pos_x_pct = max(5.0, min(95.0, (center_x / canvas_w) * 100.0))
            pos_y_pct = max(5.0, min(95.0, (center_y / canvas_h) * 100.0))
            dynamic_pt = max(10, min(130, int(font_pt * (cur_w / (canvas_w * 0.86)))))

    with col2:
        st.caption("✅ **실시간 최종 결과물 미리보기**")
        if is_vid:
            if st.button("🎬 지정된 위치/크기로 영상 렌더링", type="primary") or "video_rendered" not in st.session_state:
                with st.spinner("영상을 인스타 규격으로 자르고 자막을 입히는 중입니다... (약 15~30초 소요)"):
