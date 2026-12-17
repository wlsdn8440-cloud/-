import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
import numpy as np
import io, textwrap, tempfile, os

st.set_page_config(page_title="인스타/쓰레드 자동 편집 콘솔", page_icon="✨", layout="centered")
st.title("✨ 인스타/쓰레드 사진 & 릴스 자동 생성기")
st.caption("사진이나 짧은 영상(MP4)을 올리면 인스타 규격 자동 리사이징 + AI 2줄 후킹 자막을 무료로 합성합니다.")

with st.sidebar:
    st.header("⚙️ 기본 설정")
    if "GEMINI_API_KEY" in st.secrets:
        api_key = st.secrets["GEMINI_API_KEY"]
        st.success("✅ 서버 API 키가 자동 연결되었습니다.")
    else:
        api_key = st.text_input("Google Gemini API 키 입력", type="password")
    
    ratio_option = st.selectbox("출력 사이즈 (인스타그램 규격)", ["4:5 세로형 피드 (1080x1350)", "9:16 릴스/쇼츠 (1080x1920)", "1:1 정사각형 피드 (1080x1080)"])
    text_position = st.radio("후킹 문구 배치 위치", ["하단 배치", "상단 배치", "중앙 배치"])
    tone_option = st.selectbox("AI 문구 스타일", ["궁금증 유발 (클릭 유도)", "감성적이고 따뜻한 톤", "핵심 정보 요약 (꿀팁형)"])
    
    st.divider()
    st.header("🎨 자막 디자인 설정")
        font_choice = st.selectbox(
        "폰트 스타일 선택 (30종)",
        [
            "1. 둥근 고딕 (나눔스퀘어라운드 Bold)",
            "2. 둥근 고딕 극굵게 (나눔스퀘어라운드 ExtraBold)",
            "3. 둥근 고딕 기본 (나눔스퀘어라운드 Regular)",
            "4. 깔끔한 고딕 (나눔고딕 Bold)",
            "5. 깔끔한 고딕 극굵게 (나눔고딕 ExtraBold)",
            "6. 깔끔한 고딕 기본 (나눔고딕 Regular)",
            "7. 모던 고딕 (나눔바른고딕 Bold)",
            "8. 모던 고딕 기본 (나눔바른고딕 Regular)",
            "9. 각진 제목체 (나눔스퀘어 Bold)",
            "10. 각진 제목체 극굵게 (나눔스퀘어 ExtraBold)",
            "11. 각진 제목체 기본 (나눔스퀘어 Regular)",
            "12. 감성 명조 (나눔명조 Bold)",
            "13. 감성 명조 극굵게 (나눔명조 ExtraBold)",
            "14. 감성 명조 기본 (나눔명조 Regular)",
            "15. 손글씨 펜체 (나눔바른펜 Bold)",
            "16. 손글씨 펜체 기본 (나눔바른펜 Regular)",
            "17. 감성 붓글씨 (나눔손글씨 붓)",
            "18. 감성 펜글씨 (나눔손글씨 펜)",
            "19. 단정한 돋움 (은돋움 Bold)",
            "20. 클래식 바탕 (은바탕 Bold)",
            "21. 둥근 굴림 (은디나루 Bold)",
            "22. 레트로 궁서체 (은궁서)",
            "23. 그래픽 제목체 (은그래픽 Bold)",
            "24. 붓글씨 흘림체 (은필기)",
            "25. 신문 헤드라인 (은신문)",
            "26. 타자기 감성 (은타자)",
            "27. 포스터 헤드라인 (백묵 헤드라인)",
            "28. 기본 굴림체 (백묵 굴림)",
            "29. 구글 표준 고딕 (Noto Sans KR Bold)",
            "30. 구글 표준 명조 (Noto Serif KR Bold)"
        ]
    )
    color_choice = st.selectbox("폰트 색상 선택", ["자동 추천 (배경 밝기 분석)", "순백색 (검은 테두리)", "시선강탈 노랑 (검은 테두리)", "딥블랙 (흰색 테두리)", "핫핑크 포인트 (흰색 테두리)"])

def get_target_size(opt):
    return (1080, 1350) if "4:5" in opt else ((1080, 1080) if "1:1" in opt else (1080, 1920))

def get_font_path(choice):
    font_map = {
        "1. 둥근 고딕 (나눔스퀘어라운드 Bold)": "/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf",
        "2. 둥근 고딕 극굵게 (나눔스퀘어라운드 ExtraBold)": "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf",
        "3. 둥근 고딕 기본 (나눔스퀘어라운드 Regular)": "/usr/share/fonts/truetype/nanum/NanumSquareRoundR.ttf",
        "4. 깔끔한 고딕 (나눔고딕 Bold)": "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf",
        "5. 깔끔한 고딕 극굵게 (나눔고딕 ExtraBold)": "/usr/share/fonts/truetype/nanum/NanumGothicExtraBold.ttf",
        "6. 깔끔한 고딕 기본 (나눔고딕 Regular)": "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
        "7. 모던 고딕 (나눔바른고딕 Bold)": "/usr/share/fonts/truetype/nanum/NanumBarunGothicBold.ttf",
        "8. 모던 고딕 기본 (나눔바른고딕 Regular)": "/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf",
        "9. 각진 제목체 (나눔스퀘어 Bold)": "/usr/share/fonts/truetype/nanum/NanumSquareB.ttf",
        "10. 각진 제목체 극굵게 (나눔스퀘어 ExtraBold)": "/usr/share/fonts/truetype/nanum/NanumSquareEB.ttf",
        "11. 각진 제목체 기본 (나눔스퀘어 Regular)": "/usr/share/fonts/truetype/nanum/NanumSquareR.ttf",
        "12. 감성 명조 (나눔명조 Bold)": "/usr/share/fonts/truetype/nanum/NanumMyeongjoBold.ttf",
        "13. 감성 명조 극굵게 (나눔명조 ExtraBold)": "/usr/share/fonts/truetype/nanum/NanumMyeongjoExtraBold.ttf",
        "14. 감성 명조 기본 (나눔명조 Regular)": "/usr/share/fonts/truetype/nanum/NanumMyeongjo.ttf",
        "15. 손글씨 펜체 (나눔바른펜 Bold)": "/usr/share/fonts/truetype/nanum/NanumBarunpenB.ttf",
        "16. 손글씨 펜체 기본 (나눔바른펜 Regular)": "/usr/share/fonts/truetype/nanum/NanumBarunpenR.ttf",
        "17. 감성 붓글씨 (나눔손글씨 붓)": "/usr/share/fonts/truetype/nanum/NanumBrush.ttf",
        "18. 감성 펜글씨 (나눔손글씨 펜)": "/usr/share/fonts/truetype/nanum/NanumPen.ttf",
        "19. 단정한 돋움 (은돋움 Bold)": "/usr/share/fonts/truetype/unfonts-core/UnDotumBold.ttf",
        "20. 클래식 바탕 (은바탕 Bold)": "/usr/share/fonts/truetype/unfonts-core/UnBatangBold.ttf",
        "21. 둥근 굴림 (은디나루 Bold)": "/usr/share/fonts/truetype/unfonts-core/UnDinaruBold.ttf",
        "22. 레트로 궁서체 (은궁서)": "/usr/share/fonts/truetype/unfonts-core/UnGungseo.ttf",
        "23. 그래픽 제목체 (은그래픽 Bold)": "/usr/share/fonts/truetype/unfonts-core/UnGraphicBold.ttf",
        "24. 붓글씨 흘림체 (은필기)": "/usr/share/fonts/truetype/unfonts-core/UnPilgiBold.ttf",
        "25. 신문 헤드라인 (은신문)": "/usr/share/fonts/truetype/unfonts-extra/UnShinmun.ttf",
        "26. 타자기 감성 (은타자)": "/usr/share/fonts/truetype/unfonts-extra/UnTaza.ttf",
        "27. 포스터 헤드라인 (백묵 헤드라인)": "/usr/share/fonts/truetype/baekmuk/hline.ttf",
        "28. 기본 굴림체 (백묵 굴림)": "/usr/share/fonts/truetype/baekmuk/gulim.ttf",
        "29. 구글 표준 고딕 (Noto Sans KR Bold)": "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "30. 구글 표준 명조 (Noto Serif KR Bold)": "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
    }
    for p in [font_map.get(choice, ""), "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"]:
        if p and os.path.exists(p):
            return p
    return None

    for p in [font_map.get(choice, ""), "/usr/share/fonts/truetype/nanum/NanumSquareRoundEB.ttf", "/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf"]:
        if p and os.path.exists(p): return p
    return None

def determine_colors(base_img, pos, c_opt):
    presets = {
        "순백색 (검은 테두리)": ((255, 255, 255, 255), (0, 0, 0, 255)),
        "시선강탈 노랑 (검은 테두리)": ((255, 230, 0, 255), (0, 0, 0, 255)),
        "딥블랙 (흰색 테두리)": ((20, 20, 20, 255), (255, 255, 255, 255)),
        "핫핑크 포인트 (흰색 테두리)": ((255, 50, 130, 255), (255, 255, 255, 255))
    }
    if c_opt in presets: return presets[c_opt]
    W, H = base_img.size
    box = (int(W*0.1), int(H*0.08), int(W*0.9), int(H*0.28)) if pos == "상단 배치" else ((int(W*0.1), int(H*0.4), int(W*0.9), int(H*0.6)) if pos == "중앙 배치" else (int(W*0.1), int(H*0.72), int(W*0.9), int(H*0.92)))
    avg_b = np.mean(np.array(base_img.crop(box).convert("L")))
    return ((15, 15, 15, 255), (255, 255, 255, 255)) if avg_b > 145 else ((255, 255, 255, 255), (0, 0, 0, 255))

def create_text_overlay(base_img, text, size, pos, f_choice, c_choice):
    W, H = size
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    lines = [w for line in text.split("\n") if line.strip() for w in textwrap.wrap(line.strip(), width=16)]
    final_text = "\n".join(lines[:3])
    if not final_text: return overlay

    f_path = get_font_path(f_choice)
    opt_size = 50
    for sz in range(130, 35, -2):
        tf = ImageFont.truetype(f_path, sz) if f_path else ImageFont.load_default()
        bb = draw.multiline_textbbox((0, 0), final_text, font=tf, spacing=20, align="center")
        if (bb[2] - bb[0]) <= W * 0.86:
            opt_size = sz
            break
            
    font = ImageFont.truetype(f_path, opt_size) if f_path else ImageFont.load_default()
    sp, sw = int(opt_size * 0.25), max(4, int(opt_size * 0.08))
    bb = draw.multiline_textbbox((0, 0), final_text, font=font, spacing=sp, align="center", stroke_width=sw)
    tw, th = bb[2] - bb[0], bb[3] - bb[1]
    tx = (W - tw) / 2
    ty = int(H * 0.10) if pos == "상단 배치" else ((H - th) / 2 if pos == "중앙 배치" else H - th - int(H * 0.11))
    fill_c, stroke_c = determine_colors(base_img, pos, c_choice)
    draw.multiline_text((tx, ty), final_text, font=font, fill=fill_c, spacing=sp, align="center", stroke_width=sw, stroke_fill=stroke_c)
    return overlay

def process_image(img, text, size, pos, f_choice, c_choice):
    res = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    return Image.alpha_composite(res, create_text_overlay(res, text, size, pos, f_choice, c_choice)).convert("RGB")

def process_video(v_path, p_img, text, size, pos, f_choice, c_choice):
    W, H = size
    clip = VideoFileClip(v_path)
    if clip.duration > 20: clip = clip.subclip(0, 20)
    if (clip.w / clip.h) > (W / H):
        c_res = clip.resize(height=H)
        c_crop = c_res.crop(x1=(c_res.w - W)/2, x2=(c_res.w + W)/2)
    else:
        c_res = clip.resize(width=W)
        c_crop = c_res.crop(y1=(c_res.h - H)/2, y2=(c_res.h + H)/2)
    res_p = ImageOps.fit(p_img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    ov_np = np.array(create_text_overlay(res_p, text, size, pos, f_choice, c_choice))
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
    st.subheader("✏️ AI 추천 문구 확인 및 수정")
    edited_text = st.text_area("문구를 수정하거나 왼쪽에서 폰트·색상을 바꾸면 즉시 반영됩니다.", value=st.session_state["hooking_text"], height=80)
    t_size = get_target_size(ratio_option)
    if is_vid:
        if st.button("🎬 설정된 디자인으로 릴스/쇼츠 영상 렌더링하기", type="primary") or "video_rendered" not in st.session_state:
            with st.spinner("영상을 인스타 규격으로 자르고 자막을 입히는 중입니다... (약 15~30초 소요)"):
                st.session_state["out_video_path"] = process_video(st.session_state["temp_video_path"], st.session_state["preview_image"], edited_text, t_size, text_position, font_choice, color_choice)
                st.session_state["video_rendered"] = True
        st.subheader("✅ 완성된 릴스/쇼츠 영상")
        st.video(st.session_state["out_video_path"])
        with open(st.session_state["out_video_path"], "rb") as f:
            st.download_button("📥 완성된 영상 다운로드 (MP4)", data=f.read(), file_name="insta_reels_edited.mp4", mime="video/mp4", type="primary")
    else:
        final_img = process_image(st.session_state["preview_image"], edited_text, t_size, text_position, font_choice, color_choice)
        st.subheader("✅ 완성된 인스타그램 게시물")
        st.image(final_img, use_container_width=True)
        buf = io.BytesIO()
        final_img.save(buf, format="JPEG", quality=95)
        st.download_button("📥 완성된 사진 다운로드 (JPG)", data=buf.getvalue(), file_name="insta_edited_post.jpg", mime="image/jpeg", type="primary")
