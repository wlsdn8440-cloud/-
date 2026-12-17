import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageOps
from google import genai
from moviepy.editor import VideoFileClip
import io, base64, json, tempfile

st.set_page_config(page_title="인스타/쓰레드 그림판 에디터", page_icon="✨", layout="centered")
st.title("✨ 인스타/쓰레드 사진 & 릴스 직접 편집기")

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

with st.sidebar:
    st.header("⚙️ 기본 설정")
    api_key = st.secrets["GEMINI_API_KEY"] if "GEMINI_API_KEY" in st.secrets else st.text_input("Gemini API 키", type="password")
    if "GEMINI_API_KEY" in st.secrets: st.success("✅ API 키 연결됨")
    ratio_opt = st.selectbox("출력 사이즈", ["4:5 세로형 피드 (1080x1350)", "9:16 릴스/쇼츠 (1080x1920)", "1:1 정사각형 피드 (1080x1080)"])
    tone_opt = st.selectbox("AI 문구 스타일", ["궁금증 유발 (클릭 유도)", "감성적이고 따뜻한 톤", "핵심 정보 요약 (꿀팁형)"])
    
    st.divider()
    st.header("🎨 텍스트 스타일")
    font_label = st.selectbox("한글 폰트 (20종)", list(GOOGLE_FONTS.keys()))
    font_family = GOOGLE_FONTS[font_label]
    
    c1, c2 = st.columns(2)
    font_pt = c1.selectbox("글자 크기 (pt)", PT_SIZES, index=17) # 기본 56pt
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

up = st.file_uploader("사진 또는 짧은 영상 업로드 (JPG, PNG, MP4, MOV)", type=["jpg", "jpeg", "png", "webp", "mp4", "mov"])
if up:
    ext = up.name.split(".")[-1].lower()
    is_vid = ext in ["mp4", "mov"]
    if st.session_state.get("lf") != up.name:
        st.session_state.update({"proc": False, "lf": up.name})
        if is_vid:
            tf = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}")
            tf.write(up.read())
            clip = VideoFileClip(tf.name)
            st.session_state["pi"] = Image.fromarray(clip.get_frame(min(1.0, clip.duration / 2)))
            clip.close()
        else:
            st.session_state["pi"] = Image.open(up)
    st.image(st.session_state["pi"], caption="원본 미리보기", width=240)

    if st.button("🚀 AI 후킹 문구 생성 및 그림판 에디터 열기", type="primary"):
        if not api_key: st.error("API 키를 입력하세요.")
        else:
            with st.spinner("AI가 문구를 생성하고 에디터를 준비 중입니다..."):
                try:
                    client = genai.Client(api_key=api_key)
                    res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=[st.session_state["pi"], f"인스타/쓰레드용 2줄 후킹 문구를 한국어로 작성. 스타일:{tone_opt}. 한줄 14자이내, 딱 2줄 줄바꿈, 순수 텍스트만 출력."])
                    st.session_state.update({"ht": res.text.strip(), "proc": True})
                except Exception as e:
                    st.error(f"오류: {e}")

if st.session_state.get("proc"):
    st.divider()
    W, H = get_size(ratio_opt)
    disp_w = 500
    disp_h = int(disp_w * (H / W))
    
    bg_img = ImageOps.fit(st.session_state["pi"], (W, H), method=Image.Resampling.LANCZOS).convert("RGB")
    buf = io.BytesIO()
    bg_img.save(buf, format="JPEG", quality=92)
    b64_img = base64.b64encode(buf.getvalue()).decode()
    safe_text = json.dumps(st.session_state["ht"])
    
    font_style_str = f"{'italic ' if is_italic else ''}{'bold ' if is_bold else 'normal '}"
    
    editor_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
      @import url('https://googleapis.com{font_family.replace(" ", "+")}:wght@400;700&display=swap');
      body {{ margin:0; padding:0; display:flex; flex-direction:column; align-items:center; background:transparent; font-family:sans-serif; user-select:none; }}
      .tip {{ color:#DDD; font-size:13px; margin-bottom:8px; text-align:center; }}
      .wrap {{ position:relative; width:{disp_w}px; height:{disp_h}px; border:2px solid #8A2BE2; border-radius:8px; overflow:hidden; background:#111; }}
      canvas {{ display:block; width:100%; height:100%; cursor:default; }}
      #inlineEditor {{ position:absolute; display:none; background:rgba(0,0,0,0.75); color:{text_color}; border:2px dashed #00A8FF; outline:none; text-align:{text_align}; font-weight:{'bold' if is_bold else 'normal'}; font-style:{'italic' if is_italic else 'normal'}; resize:none; overflow:hidden; z-index:10; line-height:1.25; padding:4px; }}
      .btn-bar {{ margin-top:12px; }}
      button {{ background:#FF4B4B; color:#fff; border:none; padding:11px 22px; border-radius:6px; font-size:15px; font-weight:bold; cursor:pointer; }}
      button:hover {{ background:#E03E3E; }}
    </style>
    </head>
    <body>
      <div class="tip">💡 <b>글씨 드래그:</b> 위치 이동 &nbsp;|&nbsp; <b>모서리 점:</b> 박스 크기 조절 &nbsp;|&nbsp; <b>더블클릭:</b> 글자 직접 수정</div>
      <div class="wrap">
        <canvas id="cv" width="{W}" height="{H}"></canvas>
        <textarea id="inlineEditor"></textarea>
      </div>
      <div class="btn-bar">
        <button onclick="saveImg()">📥 편집 완료된 고화질 사진 다운로드 (JPG)</button>
      </div>
      <script>
        const cv = document.getElementById('cv');
        const ctx = cv.getContext('2d');
        const ed = document.getElementById('inlineEditor');
        const W = {W}, H = {H}, scaleRatio = {disp_w} / W;
        
        let text = {safe_text};
        let box = {{ x: W*0.08, y: H*0.72, w: W*0.84, h: H*0.18 }};
        let selected = true, mode = null, startX = 0, startY = 0, origBox = null;
        const basePt = {font_pt};
        let userScale = 1.0;
        
        const bg = new Image();
        bg.onload = () => draw();
        bg.src = 'data:image/jpeg;base64,{b64_img}';
        
        function getFontSize() {{
          return Math.max(12, basePt * 1.45 * userScale);
        }}
        
        function draw(hideBox=false) {{
          ctx.clearRect(0, 0, W, H);
          if (bg.complete) ctx.drawImage(bg, 0, 0, W, H);
          
          if ({'true' if fill_bg else 'false'}) {{
            ctx.fillStyle = '{bg_box_color}';
            ctx.fillRect(box.x, box.y, box.w, box.h);
          }}
          
          const fs = getFontSize();
          ctx.font = `{font_style_str} ${{fs}}px "{font_family}", sans-serif`;
          ctx.textAlign = '{text_align}';
          ctx.textBaseline = 'middle';
          ctx.lineJoin = 'round';
          ctx.lineWidth = {stroke_width} * 2;
          ctx.strokeStyle = '{stroke_color}';
          ctx.fillStyle = '{text_color}';
          
          const lines = text.split('\\n');
          const lh = fs * 1.25;
          const totalH = lines.length * lh;
          const startTy = box.y + (box.h - totalH)/2 + lh/2;
          
          let tx = box.x + box.w/2;
          if ('{text_align}' === 'left') tx = box.x + 20;
          if ('{text_align}' === 'right') tx = box.x + box.w - 20;
          
          lines.forEach((line, i) => {{
            const ty = startTy + i * lh;
            if ({stroke_width} > 0) ctx.strokeText(line, tx, ty);
            ctx.fillText(line, tx, ty);
            
            if ({'true' if is_underline else 'false'}) {{
              const mw = ctx.measureText(line).width;
              let ux = tx - mw/2;
              if ('{text_align}' === 'left') ux = tx;
              if ('{text_align}' === 'right') ux = tx - mw;
              ctx.fillRect(ux, ty + fs*0.48, mw, Math.max(3, fs*0.06));
            }}
          }});
          
          if (selected && !hideBox && ed.style.display !== 'block') {{
            ctx.save();
            ctx.strokeStyle = '#00A8FF';
            ctx.lineWidth = 4;
            ctx.setLineDash([12, 8]);
            ctx.strokeRect(box.x, box.y, box.w, box.h);
            ctx.setLineDash([]);
            
            const hs = 22;
            const pts = [
              [box.x, box.y], [box.x+box.w/2, box.y], [box.x+box.w, box.y],
              [box.x, box.y+box.h/2], [box.x+box.w, box.y+box.h/2],
              [box.x, box.y+box.h], [box.x+box.w/2, box.y+box.h], [box.x+box.w, box.y+box.h]
            ];
            pts.forEach(([px, py]) => {{
              ctx.fillStyle = '#FFFFFF';
              ctx.fillRect(px - hs/2, py - hs/2, hs, hs);
              ctx.strokeRect(px - hs/2, py - hs/2, hs, hs);
            }});
            ctx.restore();
          }}
        }}
        
        function getPos(e) {{
          const r = cv.getBoundingClientRect();
          return {{ x: (e.clientX - r.left) * (W / r.width), y: (e.clientY - r.top) * (H / r.height) }};
        }}
        
        function hitTest(p) {{
          const hs = 36;
          const handles = {{
            nw: [box.x, box.y], n: [box.x+box.w/2, box.y], ne: [box.x+box.w, box.y],
            w: [box.x, box.y+box.h/2], e: [box.x+box.w, box.y+box.h/2],
            sw: [box.x, box.y+box.h], s: [box.x+box.w/2, box.y+box.h], se: [box.x+box.w, box.y+box.h]
          }};
          for (const [k, [hx, hy]] of Object.entries(handles)) {{
            if (Math.abs(p.x - hx) <= hs && Math.abs(p.y - hy) <= hs) return k;
          }}
          if (p.x >= box.x && p.x <= box.x+box.w && p.y >= box.y && p.y <= box.y+box.h) return 'move';
          return null;
        }}
        
        cv.addEventListener('mousedown', e => {{
          if (ed.style.display === 'block') finishEdit();
          const p = getPos(e);
          const hit = hitTest(p);
          if (hit) {{ selected = true; mode = hit; startX = p.x; startY = p.y; origBox = {{...box}}; }}
          else selected = false;
          draw();
        }});
        
        window.addEventListener('mousemove', e => {{
          const p = getPos(e);
          if (!mode) {{
            const h = hitTest(p);
            cv.style.cursor = h === 'move' ? 'move' : (h ? 'nwse-resize' : 'default');
            return;
          }}
          const dx = p.x - startX, dy = p.y - startY;
          if (mode === 'move') {{ box.x = origBox.x + dx; box.y = origBox.y + dy; }}
          else {{
            if (mode.includes('e')) box.w = Math.max(120, origBox.w + dx);
            if (mode.includes('s')) box.h = Math.max(80, origBox.h + dy);
            if (mode.includes('w')) {{ const nw = Math.max(120, origBox.w - dx); box.x = origBox.x + (origBox.w - nw); box.w = nw; }}
            if (mode.includes('n')) {{ const nh = Math.max(80, origBox.h - dy); box.y = origBox.y + (origBox.h - nh); box.h = nh; }}
            userScale = box.w / (W * 0.84);
          }}
          draw();
        }});
        
        window.addEventListener('mouseup', () => mode = null);
        
        cv.addEventListener('dblclick', e => {{
          const p = getPos(e);
          if (hitTest(p)) {{
            ed.style.left = (box.x * scaleRatio) + 'px';
            ed.style.top = (box.y * scaleRatio) + 'px';
            ed.style.width = (box.w * scaleRatio) + 'px';
            ed.style.height = (box.h * scaleRatio) + 'px';
            ed.style.fontSize = (getFontSize() * scaleRatio) + 'px';
            ed.style.fontFamily = `"{font_family}", sans-serif`;
            ed.value = text;
            ed.style.display = 'block';
            draw(true);
            ed.focus();
          }}
        }});
        
        function finishEdit() {{
          text = ed.value;
          ed.style.display = 'none';
          selected = true;
          draw();
        }}
        ed.addEventListener('keydown', e => {{ if (e.key === 'Escape') finishEdit(); }});
        
        function saveImg() {{
          if (ed.style.display === 'block') finishEdit();
          draw(true);
          const a = document.createElement('a');
          a.download = 'insta_edited_post.jpg';
          a.href = cv.toDataURL('image/jpeg', 0.95);
          a.click();
          draw(false);
        }}
        document.fonts.ready.then(() => draw());
      </script>
    </body>
    </html>
    """
    components.html(editor_html, height=disp_h + 95)
