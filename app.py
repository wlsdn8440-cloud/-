import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
import numpy as np
import io, base64, json, tempfile, os, textwrap

Image.ANTIALIAS = Image.Resampling.LANCZOS

st.set_page_config(page_title="인스타/쓰레드 4종 후킹 에디터", page_icon="✨", layout="wide")

st.title("✨ 인스타/쓰레드 AI 4종 후킹 멘트 & 에디터")
st.caption("사진이나 움짤/짧은 영상을 올리면 AI가 1~4순위 맞춤형 후킹 멘트를 입힌 4가지 후보군을 만들어줍니다.")

GOOGLE_FONTS = {
    "1. 본고딕 굵게 (Noto Sans KR)": "Noto Sans KR", "2. 본명조 굵게 (Noto Serif KR)": "Noto Serif KR",
    "3. 검은고딕 제목체 (Black Han Sans)": "Black Han Sans", "4. 주아체 둥근감성 (Jua)": "Jua",
    "5. 도현체 각진제목 (Do Hyeon)": "Do Hyeon", "6. 나눔고딕 (Nanum Gothic)": "Nanum Gothic",
    "7. 나눔명조 (Nanum Myeongjo)": "Nanum Myeongjo", "8. 나눔펜 손글씨 (Nanum Pen Script)": "Nanum Pen Script",
    "9. 나눔붓글씨 (Nanum Brush Script)": "Nanum Brush Script", "10. 해바라기체 (Sunflower)": "Sunflower",
    "11. 감자꽃 손글씨 (Gamja Flower)": "Gamja Flower", "12. 하이멜로디 (Hi Melody)": "Hi Melody",
    "13. 귀여운폰트 (Cute Font)": "Cute Font", "14. 스타일리시 (Stylish)": "Stylish",
    "15. 송명조 (Song Myung)": "Song Myung", "16. 연성체 (Yeon Sung)": "Yeon Sung",
    "17. 기랑해랑 (Kirang Haerang)": "Kirang Haerang", "18. 동글체 (Dongle)": "Dongle",
    "19. 고운돋움 (Gowun Dodum)": "Gowun Dodum", "20. 고운바탕 (Gowun Batang)": "Gowun Batang"
}
PT_SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 26, 28, 32, 36, 40, 48, 56, 64, 72, 80, 96, 110, 130, 150]
N = "/usr/share/fonts/truetype/nanum/"

with st.sidebar:
    st.header("⚙️ 기본 설정")
    api_key = st.secrets["GEMINI_API_KEY"] if "GEMINI_API_KEY" in st.secrets else st.text_input("Gemini API 키", type="password")
    if "GEMINI_API_KEY" in st.secrets: st.success("✅ API 키 연결됨")
    ratio_opt = st.selectbox("출력 사이즈", ["4:5 세로형 피드 (1080x1350)", "9:16 릴스/쇼츠 (1080x1920)", "1:1 정사각형 피드 (1080x1080)"])
    tone_opt = st.selectbox("AI 문구 핵심 컨셉", ["초강력 자극 & 클릭 유도 (어그로/호기심)", "반전 스토리 & 궁금증 폭발", "감성 & 공감 자극형", "직설적 핵심 팩트 요약"])
    st.divider()
    st.header("🎨 공통 텍스트 스타일")
    font_label = st.selectbox("한글 폰트 (20종)", list(GOOGLE_FONTS.keys()))
    font_family = GOOGLE_FONTS[font_label]
    c1, c2 = st.columns(2)
    font_pt = c1.selectbox("글자 크기 (pt)", PT_SIZES, index=16)
    text_align = c2.selectbox("정렬", ["center", "left", "right"], format_func=lambda x: {"center":"가운데", "left":"왼쪽", "right":"오른쪽"}[x])
    c3, c4, c5 = st.columns(3)
    text_color = c3.color_picker("글자색", "#FFFFFF")
    stroke_color = c4.color_picker("테두리", "#000000")
    bg_box_color = c5.color_picker("배경색", "#000000")
    s1, s2, s3 = st.columns(3)
    is_bold = s1.checkbox("굵게(B)", value=True)
    is_italic = s2.checkbox("기울임(I)", value=False)
    is_underline = s3.checkbox("밑줄(U)", value=False)
    fill_bg = st.checkbox("텍스트 배경 채우기", value=False)
    stroke_width = st.slider("테두리 굵기", 0, 15, 6)

def get_size(o): return (1080, 1350) if "4:5" in o else ((1080, 1080) if "1:1" in o else (1080, 1920))

def render_video_hook(v_path, text_val, W, H, y_pct=80, pt_val=56):
    clip = VideoFileClip(v_path)
    if clip.duration > 15: clip = clip.subclip(0, 15)
    if (clip.w / clip.h) > (W / H):
        c_res = clip.resize(height=H)
        c_crop = c_res.crop(x1=(c_res.w - W)/2, x2=(c_res.w + W)/2)
    else:
        c_res = clip.resize(width=W)
        c_crop = c_res.crop(y1=(c_res.h - H)/2, y2=(c_res.h + H)/2)
    
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ov)
    f_path = N + ("NanumMyeongjoBold.ttf" if "명조" in font_label or "Serif" in font_family else ("NanumPen.ttf" if "손글씨" in font_label or "Pen" in font_family else "NanumSquareRoundEB.ttf"))
    px_sz = max(20, int(pt_val * 1.45))
    font = ImageFont.truetype(f_path, px_sz) if os.path.exists(f_path) else ImageFont.load_default()
    lines = [w for l in text_val.split("\n") if l.strip() for w in textwrap.wrap(l.strip(), width=15)][:3]
    ft = "\n".join(lines)
    if ft:
        sp, sw = int(px_sz * 0.25), max(2, int(stroke_width * 2))
        bb = draw.multiline_textbbox((0, 0), ft, font=font, spacing=sp, align=text_align, stroke_width=sw)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (W - tw)/2 if text_align == "center" else (40 if text_align == "left" else W - tw - 40)
        ty = (H * (y_pct / 100.0)) - (th / 2)
        if fill_bg:
            draw.rectangle([tx - 24, ty - 16, tx + tw + 24, ty + th + 16], fill=bg_box_color)
        draw.multiline_text((tx, ty), ft, font=font, fill=text_color, spacing=sp, align=text_align, stroke_width=sw, stroke_fill=stroke_color)
        
    fv = CompositeVideoClip([c_crop, ImageClip(np.array(ov)).set_duration(c_crop.duration)])
    out_t = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    fv.write_videofile(out_t.name, codec="libx264", audio_codec="aac", fps=24, preset="ultrafast", logger=None)
    clip.close(); fv.close()
    return out_t.name

def make_editor_html(idx, b64_img, text_val, W, H, disp_w, disp_h):
    safe_text = json.dumps(text_val)
    font_style_str = f"{'italic ' if is_italic else ''}{'bold ' if is_bold else 'normal '}"
    font_url = f"https://googleapis.com{font_family.replace(' ', '+')}:wght@400;700&display=swap"
    return f"""
    <!DOCTYPE html><html><head><meta charset="utf-8">
    <link href="{font_url}" rel="stylesheet">
    <style>
      body {{ margin:0; padding:0; display:flex; flex-direction:column; align-items:center; background:transparent; font-family:sans-serif; user-select:none; }}
      .wrap {{ position:relative; width:100%; max-width:{disp_w}px; aspect-ratio:{W}/{H}; border:2px solid #8A2BE2; border-radius:8px; overflow:hidden; background:#111; }}
      canvas {{ display:block; width:100%; height:100%; cursor:default; }}
      #ed_{idx} {{ position:absolute; display:none; background:rgba(0,0,0,0.8); color:{text_color}; border:2px dashed #00A8FF; outline:none; text-align:{text_align}; font-weight:{'bold' if is_bold else 'normal'}; font-style:{'italic' if is_italic else 'normal'}; resize:none; overflow:hidden; z-index:10; line-height:1.25; padding:4px; }}
      .btn-bar {{ margin-top:8px; width:100%; }}
      button {{ width:100%; background:#FF4B4B; color:#fff; border:none; padding:9px 10px; border-radius:6px; font-size:13px; font-weight:bold; cursor:pointer; }}
      button:hover {{ background:#E03E3E; }}
    </style></head><body>
      <div class="wrap" id="wrap_{idx}">
        <canvas id="cv_{idx}" width="{W}" height="{H}"></canvas>
        <textarea id="ed_{idx}"></textarea>
      </div>
      <div class="btn-bar"><button onclick="saveImg_{idx}()">📥 #{idx+1} 고화질 다운로드</button></div>
      <script>
        (function() {{
          const cv = document.getElementById('cv_{idx}'), ctx = cv.getContext('2d'), ed = document.getElementById('ed_{idx}');
          const W = {W}, H = {H};
          let text = {safe_text}, box = {{ x: W*0.06, y: H*0.72, w: W*0.88, h: H*0.18 }};
          let selected = false, mode = null, startX = 0, startY = 0, origBox = null, userScale = 1.0;
          const bg = new Image(); bg.onload = () => draw(); bg.src = 'data:image/jpeg;base64,{b64_img}';
          function getFontSize() {{
            const lines = text.split('\\n');
            const maxLen = Math.max(...lines.map(l => l.length), 1);
            const maxFit = (box.w * 0.94) / (maxLen * 0.92);
            return Math.max(18, Math.min({font_pt} * 1.45 * userScale, maxFit));
          }}
          function draw(hideBox=false) {{
            ctx.clearRect(0, 0, W, H);
            if (bg.complete) ctx.drawImage(bg, 0, 0, W, H);
            if ({'true' if fill_bg else 'false'}) {{ ctx.fillStyle = '{bg_box_color}'; ctx.fillRect(box.x, box.y, box.w, box.h); }}
            const fs = getFontSize();
            ctx.font = `{font_style_str} ${{fs}}px "{font_family}", sans-serif`;
            ctx.textAlign = '{text_align}'; ctx.textBaseline = 'middle'; ctx.lineJoin = 'round';
            ctx.lineWidth = {stroke_width} * 2; ctx.strokeStyle = '{stroke_color}'; ctx.fillStyle = '{text_color}';
            const lines = text.split('\\n'), lh = fs * 1.25, startTy = box.y + (box.h - lines.length * lh)/2 + lh/2;
            let tx = box.x + box.w/2;
            if ('{text_align}' === 'left') tx = box.x + 20;
            if ('{text_align}' === 'right') tx = box.x + box.w - 20;
            lines.forEach((line, i) => {{
              const ty = startTy + i * lh;
              if ({stroke_width} > 0) ctx.strokeText(line, tx, ty);
              ctx.fillText(line, tx, ty);
              if ({'true' if is_underline else 'false'}) {{
                const mw = ctx.measureText(line).width;
                let ux = '{text_align}' === 'left' ? tx : ('{text_align}' === 'right' ? tx - mw : tx - mw/2);
                ctx.fillRect(ux, ty + fs*0.48, mw, Math.max(3, fs*0.06));
              }}
            }});
            if (selected && !hideBox && ed.style.display !== 'block') {{
              ctx.save(); ctx.strokeStyle = '#00A8FF'; ctx.lineWidth = 5; ctx.setLineDash([12, 8]);
              ctx.strokeRect(box.x, box.y, box.w, box.h); ctx.setLineDash([]);
              const hs = 26, pts = [[box.x,box.y],[box.x+box.w/2,box.y],[box.x+box.w,box.y],[box.x,box.y+box.h/2],[box.x+box.w,box.y+box.h/2],[box.x,box.y+box.h],[box.x+box.w/2,box.y+box.h],[box.x+box.w,box.y+box.h]];
              pts.forEach(([px, py]) => {{ ctx.fillStyle = '#FFF'; ctx.fillRect(px-hs/2, py-hs/2, hs, hs); ctx.strokeRect(px-hs/2, py-hs/2, hs, hs); }});
              ctx.restore();
            }}
          }}
          function getPos(e) {{ const r = cv.getBoundingClientRect(); return {{ x: (e.clientX - r.left)*(W/r.width), y: (e.clientY - r.top)*(H/r.height) }}; }}
          function hitTest(p) {{
            const hs = 45, hds = {{ nw:[box.x,box.y], n:[box.x+box.w/2,box.y], ne:[box.x+box.w,box.y], w:[box.x,box.y+box.h/2], e:[box.x+box.w,box.y+box.h/2], sw:[box.x,box.y+box.h], s:[box.x+box.w/2,box.y+box.h], se:[box.x+box.w,box.y+box.h] }};
            for (const [k, [hx, hy]] of Object.entries(hds)) if (Math.abs(p.x-hx)<=hs && Math.abs(p.y-hy)<=hs) return k;
            return (p.x>=box.x && p.x<=box.x+box.w && p.y>=box.y && p.y<=box.y+box.h) ? 'move' : null;
          }}
          cv.addEventListener('mousedown', e => {{
            if (ed.style.display === 'block') finishEdit();
            const p = getPos(e), hit = hitTest(p);
            if (hit) {{ selected = true; mode = hit; startX = p.x; startY = p.y; origBox = {{...box}}; }} else selected = false;
            draw();
          }});
          window.addEventListener('mousemove', e => {{
            const p = getPos(e);
            if (!mode) {{ const h = hitTest(p); cv.style.cursor = h==='move'?'move':(h?'nwse-resize':'default'); return; }}
            const dx = p.x - startX, dy = p.y - startY;
            if (mode === 'move') {{ box.x = origBox.x + dx; box.y = origBox.y + dy; }}
            else {{
              if (mode.includes('e')) box.w = Math.max(120, origBox.w + dx);
              if (mode.includes('s')) box.h = Math.max(80, origBox.h + dy);
              if (mode.includes('w')) {{ const nw = Math.max(120, origBox.w - dx); box.x = origBox.x + (origBox.w - nw); box.w = nw; }}
              if (mode.includes('n')) {{ const nh = Math.max(80, origBox.h - dy); box.y = origBox.y + (origBox.h - nh); box.h = nh; }}
              userScale = box.w / (W * 0.88);
            }}
            draw();
          }});
          window.addEventListener('mouseup', () => mode = null);
          cv.addEventListener('dblclick', e => {{
            if (hitTest(getPos(e))) {{
              const sr = cv.getBoundingClientRect().width / W;
              ed.style.left = (box.x*sr)+'px'; ed.style.top = (box.y*sr)+'px'; ed.style.width = (box.w*sr)+'px'; ed.style.height = (box.h*sr)+'px';
              ed.style.fontSize = (getFontSize()*sr)+'px'; ed.style.fontFamily = `"{font_family}", sans-serif`;
              ed.value = text; ed.style.display = 'block'; draw(true); ed.focus();
            }}
          }});
          function finishEdit() {{ text = ed.value; ed.style.display = 'none'; selected = true; draw(); }}
          ed.addEventListener('keydown', e => {{ if (e.key === 'Escape') finishEdit(); }});
          window.saveImg_{idx} = function() {{
            if (ed.style.display === 'block') finishEdit();
            draw(true);
            const a = document.createElement('a'); a.download = 'insta_hook_{idx+1}.jpg'; a.href = cv.toDataURL('image/jpeg', 0.95); a.click();
            draw(false);
          }};
          document.fonts.ready.then(() => draw());
        }})();
      </script>
    </body></html>
    """

up = st.file_uploader("사진 또는 움짤/짧은 영상 업로드 (JPG, PNG, GIF, MP4, MOV)", type=["jpg", "jpeg", "png", "webp", "gif", "mp4", "mov"])
if up:
    ext = up.name.split(".")[-1].lower()
    is_vid = ext in ["mp4", "mov", "gif"]
    if st.session_state.get("lf") != up.name:
        st.session_state.update({"proc": False, "lf": up.name, "is_vid": is_vid, "vid_paths": {}})
        if is_vid:
            tf = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}")
            tf.write(up.read())
            st.session_state["vp"] = tf.name
            clip = VideoFileClip(tf.name)
            st.session_state["pi"] = Image.fromarray(clip.get_frame(min(1.0, clip.duration / 2)))
            clip.close()
        else:
            st.session_state["pi"] = Image.open(up)

    col_top1, col_top2, col_top3 = st.columns([1, 2, 2])
    with col_top1:
        if is_vid:
            st.video(st.session_state["vp"])
        else:
            st.image(st.session_state["pi"], caption="원본 사진", width=160)
    with col_top2:
        topic_input = st.text_area(
            "📝 사진/영상 주제 / 핵심 키워드 입력",
            placeholder="예: 피부관리샵인데 마사지인지 고문인지, 성수동 웨이팅 맛집 등\n(비워두면 AI가 장면을 보고 추천합니다)",
            height=115
        )
    with col_top3:
        st.markdown("#### 👇 주제와 장면에 맞는 1~4순위 멘트 생성")
        if st.button("🚀 AI 후킹 멘트 4순위 생성 및 4종 후보 비교하기", type="primary", use_container_width=True):
            if not api_key:
                st.error("왼쪽 사이드바에 Gemini API 키를 입력하세요.")
            else:
                with st.spinner("AI가 장면을 분석해 4가지 후킹 멘트를 생성 중입니다..."):
                    try:
                        client = genai.Client(api_key=api_key)
                        topic_guide = f"사용자가 입력한 게시물 핵심 주제/키워드: '{topic_input.strip()}'. 반드시 이 주제와 장면의 분위기를 결합해서 작성할 것." if topic_input.strip() else "장면의 시각적 분위기와 상황을 분석해서 작성할 것."
                        prompt = (
                            f"첨부된 이미지를 분석해서 인스타그램과 쓰레드에서 스크롤을 멈추게 할 자극적이고 매력적인 2줄 후킹 문구 4세트를 한국어로 작성해줘. "
                            f"{topic_guide} "
                            f"핵심 컨셉: {tone_opt}. "
                            f"1순위(가장 강렬한 어그로/호기심 자극), 2순위(반전 스토리/궁금증 유발), 3순위(감성/공감 자극), 4순위(짧고 굵은 직설 팩트) 순서로 작성할 것. "
                            f"필수 조건: 각 문구는 한 줄당 공백 포함 13자 이내의 딱 2줄로 구성하고, 4개의 문구 세트는 반드시 '|||' 기호로만 구분해서 출력해. 번호(1., 2.), 따옴표, 부가 설명은 절대 쓰지 마."
                        )
                        res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=[st.session_state["pi"], prompt])
                        parts = [p.strip() for p in res.text.strip().split("|||") if p.strip()]
                        while len(parts) < 4:
                            parts.append("지금 확인 안 하면\n진짜 후회할 장면!")
                        st.session_state.update({"hooks": parts[:4], "proc": True, "vid_paths": {}})

                        if st.session_state["is_vid"]:
                            W, H = get_size(ratio_opt)
                            with st.spinner("움짤/영상 4종에 각각 다른 자막을 입혀 렌더링 중입니다... (약 15~30초 소요)"):
                                for i in range(4):
                                    st.session_state["vid_paths"][i] = render_video_hook(st.session_state["vp"], st.session_state["hooks"][i], W, H, 80, font_pt)
                    except Exception as e:
                        st.error(f"오류: {e}")

if st.session_state.get("proc"):
    st.divider()
    W, H = get_size(ratio_opt)
    ranks = ["🥇 1순위 (최고 자극/클릭)", "🥈 2순위 (반전/궁금증)", "🥉 3순위 (공감/감성)", "🏅 4순위 (직설/임팩트)"]
    cols = st.columns(4)

    if st.session_state.get("is_vid"):
        st.info("💡 **움짤/영상 모드:** 각 후보 아래에서 문구·위치·크기를 수정한 뒤 **[🔄 적용]** 버튼을 누르면 해당 영상에 즉시 반영됩니다.")
        for idx in range(4):
            with cols[idx]:
                st.markdown(f"**{ranks[idx]}**")
                st.video(st.session_state["vid_paths"][idx])
                new_t = st.text_area(f"#{idx+1} 멘트 수정", value=st.session_state["hooks"][idx], height=68, key=f"vt_{idx}")
                c_y, c_p = st.columns(2)
                vy = c_y.slider("세로위치", 10, 90, 80, key=f"vy_{idx}")
                vpt = c_p.slider("크기(pt)", 20, 120, font_pt, key=f"vp_{idx}")
                if st.button(f"🔄 #{idx+1} 적용", key=f"vbtn_{idx}", use_container_width=True):
                    with st.spinner("재렌더링 중..."):
                        st.session_state["hooks"][idx] = new_t
                        st.session_state["vid_paths"][idx] = render_video_hook(st.session_state["vp"], new_t, W, H, vy, vpt)
                        st.rerun()
                with open(st.session_state["vid_paths"][idx], "rb") as f:
                    st.download_button(f"📥 #{idx+1} MP4 다운로드", f.read(), f"insta_reels_{idx+1}.mp4", "video/mp4", type="primary", use_container_width=True, key=f"vdl_{idx}")
    else:
        st.info("💡 **사진 모드:** 각 사진 위의 글씨를 **클릭해 드래그(이동)**하거나 **모서리 점으로 크기 조절**, **더블클릭해 직접 수정**할 수 있습니다.")
        disp_w = 340
        disp_h = int(disp_w * (H / W))
        bg_img = ImageOps.fit(st.session_state["pi"], (W, H), method=Image.Resampling.LANCZOS).convert("RGB")
        buf = io.BytesIO()
        bg_img.save(buf, format="JPEG", quality=92)
        b64_img = base64.b64encode(buf.getvalue()).decode()
        for idx in range(4):
            with cols[idx]:
                st.markdown(f"**{ranks[idx]}**")
                html_code = make_editor_html(idx, b64_img, st.session_state["hooks"][idx], W, H, disp_w, disp_h)
                components.html(html_code, height=disp_h + 65)
