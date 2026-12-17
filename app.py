import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
from streamlit_drawable_canvas import st_canvas
import numpy as np
import io, textwrap, tempfile, os

st.set_page_config(page_title="인스타/쓰레드 자동 편집 콘솔", page_icon="✨", layout="centered")
st.title("✨ 인스타/쓰레드 사진 & 릴스 자동 생성기")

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
    st.header("⚙️ 설정")
    api_key = st.secrets["GEMINI_API_KEY"] if "GEMINI_API_KEY" in st.secrets else st.text_input("Gemini API 키", type="password")
    if "GEMINI_API_KEY" in st.secrets: st.success("✅ API 키 연결됨")
    ratio_opt = st.selectbox("출력 사이즈", ["4:5 세로형 피드 (1080x1350)", "9:16 릴스/쇼츠 (1080x1920)", "1:1 정사각형 피드 (1080x1080)"])
    tone_opt = st.selectbox("AI 문구 스타일", ["궁금증 유발 (클릭 유도)", "감성적이고 따뜻한 톤", "핵심 정보 요약 (꿀팁형)"])
    font_choice = st.selectbox("폰트 (30종)", list(FONT_MAP.keys()))
    color_choice = st.selectbox("폰트 색상", ["자동 추천 (배경 밝기 분석)", "순백색 (검은 테두리)", "시선강탈 노랑 (검은 테두리)", "딥블랙 (흰색 테두리)", "핫핑크 포인트 (흰색 테두리)"])
    font_pt = st.slider("기본 폰트 크기 (pt)", 1, 100, 75, 1)

def get_size(o): return (1080, 1350) if "4:5" in o else ((1080, 1080) if "1:1" in o else (1080, 1920))
def get_font(c): return next((p for p in [FONT_MAP.get(c, ""), N+"NanumSquareRoundEB.ttf", N+"NanumGothicBold.ttf"] if p and os.path.exists(p)), None)

def get_colors(img, y_pct, c_opt):
    p = {"순백색 (검은 테두리)": ((255,255,255,255),(0,0,0,255)), "시선강탈 노랑 (검은 테두리)": ((255,230,0,255),(0,0,0,255)), "딥블랙 (흰색 테두리)": ((20,20,20,255),(255,255,255,255)), "핫핑크 포인트 (흰색 테두리)": ((255,50,130,255),(255,255,255,255))}
    if c_opt in p: return p[c_opt]
    W, H = img.size
    cy = int(H * (y_pct / 100.0))
    box = (int(W*0.1), max(0, cy - int(H*0.1)), int(W*0.9), max(max(0, cy - int(H*0.1))+10, min(H, cy + int(H*0.1))))
    return ((15,15,15,255),(255,255,255,255)) if np.mean(np.array(img.crop(box).convert("L"))) > 145 else ((255,255,255,255),(0,0,0,255))

def make_overlay(img, text, size, y_pct, x_pct, f_pt, f_c, c_c):
    W, H = size
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    ft = "\n".join([w for l in text.split("\n") if l.strip() for w in textwrap.wrap(l.strip(), width=16)][:3])
    if not ft: return ov
    fp = get_font(f_c)
    sz = max(10, int(f_pt * 1.45))
    font = ImageFont.truetype(fp, sz) if fp else ImageFont.load_default()
    sp, sw = int(sz * 0.25), max(2, int(sz * 0.08))
    bb = draw.multiline_textbbox((0, 0), ft, font=font, spacing=sp, align="center", stroke_width=sw)
    tx, ty = (W * (x_pct / 100.0)) - ((bb[2] - bb[0]) / 2), (H * (y_pct / 100.0)) - ((bb[3] - bb[1]) / 2)
    fc, sc = get_colors(img, y_pct, c_c)
    draw.multiline_text((tx, ty), ft, font=font, fill=fc, spacing=sp, align="center", stroke_width=sw, stroke_fill=sc)
    return ov

def proc_img(img, text, size, y_pct, x_pct, f_pt, f_c, c_c):
    res = ImageOps.fit(img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    return Image.alpha_composite(res, make_overlay(res, text, size, y_pct, x_pct, f_pt, f_c, c_c)).convert("RGB")

def proc_vid(vp, pi, text, size, y_pct, x_pct, f_pt, f_c, c_c):
    W, H = size
    clip = VideoFileClip(vp)
    if clip.duration > 20: clip = clip.subclip(0, 20)
    cc = clip.resize(height=H).crop(x1=(clip.resize(height=H).w - W)/2, x2=(clip.resize(height=H).w + W)/2) if (clip.w / clip.h) > (W / H) else clip.resize(width=W).crop(y1=(clip.resize(width=W).h - H)/2, y2=(clip.resize(width=W).h + H)/2)
    rp = ImageOps.fit(pi, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5)).convert("RGBA")
    fv = CompositeVideoClip([cc, ImageClip(np.array(make_overlay(rp, text, size, y_pct, x_pct, f_pt, f_c, c_c))).set_duration(cc.duration)])
    ot = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    fv.write_videofile(ot.name, codec="libx264", audio_codec="aac", fps=24, preset="ultrafast", logger=None)
    clip.close(); fv.close()
    return ot.name

@st.dialog("✏️ 폰트 & 문구 직접 수정")
def edit_text_modal(current_text, cur_font, cur_color, cur_pt, cur_x, cur_y):
    new_text = st.text_area("문구 수정", value=current_text, height=90)
    f_keys = list(FONT_MAP.keys())
    new_font = st.selectbox("폰트 선택", f_keys, index=f_keys.index(cur_font) if cur_font in f_keys else 0)
    c_opts = ["자동 추천 (배경 밝기 분석)", "순백색 (검은 테두리)", "시선강탈 노랑 (검은 테두리)", "딥블랙 (흰색 테두리)", "핫핑크 포인트 (흰색 테두리)"]
    new_color = st.selectbox("폰트 색상", c_opts, index=c_opts.index(cur_color) if cur_color in c_opts else 0)
    new_pt = st.slider("폰트 크기 (pt)", 10, 140, int(cur_pt), 1)
    c_a, c_b = st.columns(2)
    new_x = c_a.slider("가로 위치 (%)", 5, 95, int(cur_x), 1)
    new_y = c_b.slider("세로 위치 (%)", 5, 95, int(cur_y), 1)
    if st.button("✅ 수정 완료 및 적용", type="primary", use_container_width=True):
        st.session_state.update({"ht": new_text, "fc": new_font, "cc": new_color, "dpt": new_pt, "px": float(new_x), "py": float(new_y)})
        st.rerun()

up = st.file_uploader("사진 또는 짧은 영상 업로드 (JPG, PNG, MP4, MOV)", type=["jpg", "jpeg", "png", "webp", "mp4", "mov"])
if up:
    ext = up.name.split(".")[-1].lower()
    is_vid = ext in ["mp4", "mov"]
    if st.session_state.get("lf") != up.name:
        st.session_state.update({"proc": False, "lf": up.name, "px": 50.0, "py": 82.0, "dpt": font_pt, "fc": font_choice, "cc": color_choice, "obj_cnt": 0})
        st.session_state.pop("vr", None)
        if is_vid:
            tf = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}")
            tf.write(up.read())
            st.session_state["vp"] = tf.name
            clip = VideoFileClip(tf.name)
            st.session_state["pi"] = Image.fromarray(clip.get_frame(min(1.0, clip.duration / 2)))
            clip.close()
        else:
            st.session_state["pi"] = Image.open(up)
    if is_vid: st.video(st.session_state["vp"])
    else: st.image(st.session_state["pi"], width=300)

    if st.button("🚀 AI 후킹 문구 생성 및 자동 편집 실행", type="primary"):
        if not api_key: st.error("API 키를 입력하세요.")
        else:
            with st.spinner("생성 중..."):
                try:
                    client = genai.Client(api_key=api_key)
                    res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=[st.session_state["pi"], f"인스타/쓰레드용 2줄 후킹 문구를 한국어로 작성. 스타일:{tone_opt}. 한줄 14자이내, 딱 2줄 줄바꿈, 순수 텍스트만 출력."])
                    st.session_state.update({"ht": res.text.strip(), "proc": True, "px": 50.0, "py": 82.0, "dpt": font_pt, "fc": font_choice, "cc": color_choice})
                except Exception as e:
                    st.error(f"오류: {e}")

if st.session_state.get("proc"):
    st.divider()
    ts = get_size(ratio_opt)
    cw, ch = 540, int(540 * (ts[1] / ts[0]))
    cur_fc = st.session_state.get("fc", font_choice)
    cur_cc = st.session_state.get("cc", color_choice)
    
    st.caption("🖱️ **사진 위 자막을 클릭하면 직접 수정창이 열리고, 드래그해서 박스를 그리면 크기·위치가 바뀝니다!**")
    preview_bg = proc_img(st.session_state["pi"], st.session_state["ht"], (cw, ch), st.session_state["py"], st.session_state["px"], int(st.session_state["dpt"] * (cw / 1080)), cur_fc, cur_cc)
    cr = st_canvas(fill_color="rgba(138,43,226,0.2)", stroke_width=3, stroke_color="#8A2BE2", background_image=preview_bg, update_streamlit=True, height=ch, width=cw, drawing_mode="rect", key=f"c_{ratio_opt}_{st.session_state.get('obj_cnt', 0)}")
    
    if cr.json_data and len(cr.json_data["objects"]) > 0:
        o = cr.json_data["objects"][-1]
        w, h = o["width"] * o.get("scaleX", 1.0), o["height"] * o.get("scaleY", 1.0)
        st.session_state["obj_cnt"] = st.session_state.get("obj_cnt", 0) + 1
        if w <= 15 and h <= 15:
            edit_text_modal(st.session_state["ht"], cur_fc, cur_cc, st.session_state["dpt"], st.session_state["px"], st.session_state["py"])
        else:
            st.session_state["px"] = max(5.0, min(95.0, ((o["left"] + w/2)/cw)*100))
            st.session_state["py"] = max(5.0, min(95.0, ((o["top"] + h/2)/ch)*100))
            st.session_state["dpt"] = max(10, min(140, int(font_pt * (w / (cw * 0.86)))))
            st.rerun()

    if is_vid:
        if st.button("🎬 지정된 위치/크기로 영상 렌더링", type="primary") or "vr" not in st.session_state:
            with st.spinner("렌더링 중..."):
                st.session_state["ovp"] = proc_vid(st.session_state["vp"], st.session_state["pi"], st.session_state["ht"], ts, st.session_state["py"], st.session_state["px"], st.session_state["dpt"], cur_fc, cur_cc)
                st.session_state["vr"] = True
                st.video(st.session_state["ovp"])
            with open(st.session_state["ovp"], "rb") as f:
                st.download_button("📥 영상 다운로드 (MP4)", f.read(), "insta_reels.mp4", "video/mp4", type="primary")
            else:
                fi = proc_img(st.session_state["pi"], st.session_state["ht"], ts, st.session_state["py"], st.session_state["px"], st.session_state["dpt"], cur_fc, cur_cc)
                buf = io.BytesIO()
                fi.save(buf, format="JPEG", quality=95)
                st.download_button("📥 고화질 완성 사진 다운로드 (JPG)", buf.getvalue(), "insta_post.jpg", "image/jpeg", type="primary")
