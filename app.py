import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw, ImageFont, ImageOps
from google import genai
from google.genai import types
from moviepy.editor import VideoFileClip, ImageClip, CompositeVideoClip
import numpy as np
import io, base64, json, tempfile, os, textwrap, re, urllib.request

Image.ANTIALIAS = Image.Resampling.LANCZOS

st.set_page_config(page_title="인스타/쓰레드 4종 후킹 에디터 & 랭킹 보드", page_icon="✨", layout="wide")
st.title("✨ 인스타/쓰레드 AI 4종 후킹 에디터 & 트렌드 랭킹 보드")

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
PT_SIZES = [12, 16, 20, 24, 28, 32, 36, 40, 48, 56, 64, 72, 80, 96, 110, 130, 150]
N = "/usr/share/fonts/truetype/nanum/"

with st.sidebar:
    st.header("⚙️ 기본 설정")
    api_key = st.secrets["GEMINI_API_KEY"] if "GEMINI_API_KEY" in st.secrets else st.text_input("Google API 키 (Gemini/YouTube 공용)", type="password")
    if "GEMINI_API_KEY" in st.secrets: st.success("✅ API 키 연결됨")
    ratio_opt = st.selectbox("출력 사이즈", ["4:5 세로형 피드 (1080x1350)", "9:16 릴스/쇼츠 (1080x1920)", "1:1 정사각형 피드 (1080x1080)"])
    tone_opt = st.selectbox("AI 문구 핵심 컨셉", ["초강력 자극 & 클릭 유도 (어그로/호기심)", "반전 스토리 & 궁금증 폭발", "감성 & 공감 자극형", "직설적 핵심 팩트 요약"])
    st.divider()
    st.header("🧹 이미지 클린업")
    auto_clean_text = st.checkbox("기존 문구/낙서 자동 지우기", value=True, help="LaMa AI 지우개 모델로 사진 속 기존 자막·워터마크를 감쪽같이 제거합니다.")

@st.cache_resource
def load_lama_cpu():
    import torch, inspect
    import simple_lama_inpainting.models.model as lama_mod
    src = inspect.getsource(lama_mod)
    match = re.search(r'https://[^\s"\']+big-lama\.pt', src)
    url = match.group(0)
    model_dir = os.path.expanduser("~/.cache/simple_lama")
    os.makedirs(model_dir, exist_ok=True)
    model_path = os.path.join(model_dir, "big-lama.pt")
    if os.path.exists(model_path) and os.path.getsize(model_path) < 50_000_000:
        os.remove(model_path)
    if not os.path.exists(model_path):
        urllib.request.urlretrieve(url, model_path)
    model = torch.jit.load(model_path, map_location="cpu")
    model.eval()
    return model

def clean_existing_text(client, orig_img):
    import cv2, torch
    try:
        res = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                orig_img,
                "이 사진에 얹혀진 기존 자막, 문구, 워터마크(@아이디 등), 낙서가 있는 바운딩 박스를 모두 찾아 JSON 배열로만 출력해. "
                "형식: [[ymin, xmin, ymax, xmax], ...] (0~1000 정규화 좌표). 없으면 [] 출력. 설명 금지."
            ]
        )
        raw_txt = res.text.strip().replace("```json", "").replace("```", "").strip()
        boxes = json.loads(raw_txt)
        if not boxes or not isinstance(boxes, list):
            return orig_img, False

        img_rgb = orig_img.convert("RGB")
        orig_w, orig_h = img_rgb.size
        mask = np.zeros((orig_h, orig_w), dtype=np.uint8)
        pad_x, pad_y = int(orig_w * 0.015), int(orig_h * 0.015)

        for b in boxes:
            if len(b) == 4:
                ymin, xmin, ymax, xmax = b
                x1 = max(0, int((xmin / 1000.0) * orig_w) - pad_x)
                y1 = max(0, int((ymin / 1000.0) * orig_h) - pad_y)
                x2 = min(orig_w, int((xmax / 1000.0) * orig_w) + pad_x)
                y2 = min(orig_h, int((ymax / 1000.0) * orig_h) + pad_y)
                if x2 > x1 and y2 > y1:
                    cv2.rectangle(mask, (x1, y1), (x2, y2), 255, -1)

        if np.count_nonzero(mask) == 0:
            return orig_img, False

        pad_h = (8 - orig_h % 8) % 8
        pad_w = (8 - orig_w % 8) % 8
        img_np = np.pad(np.array(img_rgb), ((0, pad_h), (0, pad_w), (0, 0)), mode="reflect")
        mask_np = np.pad(mask, ((0, pad_h), (0, pad_w)), mode="constant", constant_values=0)

        img_t = torch.from_numpy(img_np).float().div(255.0).permute(2, 0, 1).unsqueeze(0)
        mask_t = (torch.from_numpy(mask_np).float().div(255.0) > 0.5).float().unsqueeze(0).unsqueeze(0)

        model = load_lama_cpu()
        with torch.no_grad():
            out_t = model(img_t, mask_t)

        out_np = out_t[0].permute(1, 2, 0).clamp(0, 1).mul(255.0).byte().numpy()
        out_np = out_np[:orig_h, :orig_w, :]
        return Image.fromarray(out_np), True
    except Exception as e:
        st.warning(f"⚠️ AI 지우개 실행 중 안내: {e}")
        return orig_img, False

def get_size(o): return (1080, 1350) if "4:5" in o else ((1080, 1080) if "1:1" in o else (1080, 1920))

def render_mp4_video(v_path, text_val, W, H, x_pct, y_pct, pt_val, f_label, t_col, s_col, b_col, fill_b, s_wid):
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
    f_path = N + ("NanumMyeongjoBold.ttf" if "명조" in f_label else ("NanumPen.ttf" if "손글씨" in f_label or "펜" in f_label or "붓" in f_label else "NanumSquareRoundEB.ttf"))
    px_sz = max(16, int(pt_val * 1.45))
    font = ImageFont.truetype(f_path, px_sz) if os.path.exists(f_path) else ImageFont.load_default()
    lines = [w for l in text_val.split("\n") if l.strip() for w in textwrap.wrap(l.strip(), width=16)][:4]
    ft = "\n".join(lines)
    if ft:
        sp, sw = int(px_sz * 0.25), max(0, int(s_wid * 2))
        bb = draw.multiline_textbbox((0, 0), ft, font=font, spacing=sp, align="center", stroke_width=sw)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = (W * (x_pct / 100.0)) - (tw / 2)
        ty = (H * (y_pct / 100.0)) - (th / 2)
        if fill_b:
            draw.rectangle([tx - 24, ty - 16, tx + tw + 24, ty + th + 16], fill=b_col)
        draw.multiline_text((tx, ty), ft, font=font, fill=t_col, spacing=sp, align="center", stroke_width=sw, stroke_fill=s_col)

    fv = CompositeVideoClip([c_crop, ImageClip(np.array(ov)).set_duration(c_crop.duration)])
    out_t = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    fv.write_videofile(out_t.name, codec="libx264", audio_codec="aac", fps=24, preset="ultrafast", logger=None)
    clip.close(); fv.close()
    with open(out_t.name, "rb") as f:
        return f.read()

def make_unified_editor(idx, is_vid, media_b64, text_val, W, H, disp_w, f_fam, f_pt, t_col, s_col, b_col, fill_b, s_wid):
    safe_text = json.dumps(text_val)
    font_url = f"https://googleapis.com{f_fam.replace(' ', '+')}:wght@400;700&display=swap"
    m_tag = f'<video id="bg_{idx}" src="data:video/mp4;base64,{media_b64}" autoplay loop muted playsinline style="display:none;"></video>' if is_vid else f'<img id="bg_{idx}" src="data:image/jpeg;base64,{media_b64}" style="display:none;">'
    btn_html = '' if is_vid else f'<button class="dl-btn" onclick="expJpg_{idx}()">📥 #{idx+1} 사진 다운로드 (JPG)</button>'
    return f"""
    <!DOCTYPE html><html><head><meta charset="utf-8"><link href="{font_url}" rel="stylesheet"><style>
      body {{ margin:0; padding:0; display:flex; flex-direction:column; align-items:center; background:transparent; font-family:sans-serif; user-select:none; }}
      .wrap {{ position:relative; width:100%; max-width:{disp_w}px; aspect-ratio:{W}/{H}; border:2px solid #8A2BE2; border-radius:8px; overflow:hidden; background:#111; }}
      canvas {{ display:block; width:100%; height:100%; cursor:default; }}
      #tb_{idx} {{ position:absolute; display:none; top:8px; left:50%; transform:translateX(-50%); background:rgba(20,20,25,0.92); border:1px solid #00A8FF; border-radius:20px; padding:4px 10px; z-index:20; align-items:center; gap:6px; box-shadow:0 4px 12px rgba(0,0,0,0.5); }}
      #tb_{idx} button {{ width:24px; height:24px; padding:0; background:#333; color:#fff; border:none; border-radius:50%; font-size:14px; cursor:pointer; }}
      #tb_{idx} button:hover {{ background:#00A8FF; }}
      #pt_{idx} {{ width:48px; background:#222; color:#fff; border:1px solid #555; border-radius:4px; text-align:center; font-size:13px; font-weight:bold; padding:2px; }}
      #ed_{idx} {{ position:absolute; display:none; background:rgba(0,0,0,0.65); color:{t_col}; border:none; outline:none; text-align:center; font-weight:bold; resize:none; overflow:hidden; z-index:5; line-height:1.25; padding:4px; box-sizing:border-box; }}
      .dl-btn {{ margin-top:8px; width:100%; background:#FF4B4B; color:#fff; border:none; padding:10px; border-radius:6px; font-size:13px; font-weight:bold; cursor:pointer; }}
      .dl-btn:hover {{ background:#E03E3E; }}
      #info_{idx} {{ font-size:11px; color:#AAA; margin-top:4px; text-align:center; }}
    </style></head><body>
      {m_tag}
      <div class="wrap">
        <div id="tb_{idx}">
          <span style="color:#aaa;font-size:11px;">크기</span>
          <button onclick="chgPt_{idx}(-4)">-</button>
          <input id="pt_{idx}" type="number" min="10" max="200" value="{f_pt}" oninput="setPt_{idx}(this.value)">
          <span style="color:#aaa;font-size:11px;">pt</span>
          <button onclick="chgPt_{idx}(4)">+</button>
        </div>
              const lines = text.split('\\n'), lh = fs*1.25, sty = box.y + (box.h - lines.length*lh)/2 + lh/2;
              lines.forEach((l, i) => {{
                const ty = sty + i*lh;
                if ({s_wid} > 0) ctx.strokeText(l, box.x+box.w/2, ty);
                ctx.fillText(l, box.x+box.w/2, ty);
              }});
            }}
            if (sel && !hide) {{
              ctx.save(); ctx.strokeStyle = '#00A8FF'; ctx.lineWidth = 5; ctx.setLineDash([12, 8]);
              ctx.strokeRect(box.x, box.y, box.w, box.h); ctx.setLineDash([]);
              const hs = 28, pts = [[box.x,box.y],[box.x+box.w/2,box.y],[box.x+box.w,box.y],[box.x,box.y+box.h/2],[box.x+box.w,box.y+box.h/2],[box.x,box.y+box.h],[box.x+box.w/2,box.y+box.h],[box.x+box.w,box.y+box.h]];
              pts.forEach(([px, py]) => {{ ctx.fillStyle = '#FFF'; ctx.fillRect(px-hs/2, py-hs/2, hs, hs); ctx.strokeRect(px-hs/2, py-hs/2, hs, hs); }});
              ctx.restore();
            }}
          }}

          if (isVid) {{ mEl.play().catch(()=>{{}}); (function loop() {{ draw(); requestAnimationFrame(loop); }})(); }}
          else {{ mEl.onload = () => draw(); document.fonts.ready.then(() => draw()); }}
          updateInfo();

          function pos(e) {{ const r = cv.getBoundingClientRect(); return {{ x: (e.clientX-r.left)*(W/r.width), y: (e.clientY-r.top)*(H/r.height) }}; }}
          function hit(p) {{
            const hs = 45, hds = {{ nw:[box.x,box.y], n:[box.x+box.w/2,box.y], ne:[box.x+box.w,box.y], w:[box.x,box.y+box.h/2], e:[box.x+box.w,box.y+box.h/2], sw:[box.x,box.y+box.h], s:[box.x+box.w/2,box.y+box.h], se:[box.x+box.w,box.y+box.h] }};
            for (const [k, [hx, hy]] of Object.entries(hds)) if (Math.abs(p.x-hx)<=hs && Math.abs(p.y-hy)<=hs) return k;
            return (p.x>=box.x && p.x<=box.x+box.w && p.y>=box.y && p.y<=box.y+box.h) ? 'move' : null;
          }}

          cv.addEventListener('mousedown', e => {{
            const p = pos(e), h = hit(p);
            if (h) {{
              sel = true; mode = h; sx = p.x; sy = p.y; oBox = {{...box, pt: curPt}};
              if (h === 'move' && ed.style.display !== 'block') openEd();
            }} else closeEd();
            if (!isVid) draw();
          }});
          ed.addEventListener('input', () => {{ text = ed.value; }});
          ed.addEventListener('keydown', e => {{ if (e.key === 'Escape') closeEd(); }});

          window.addEventListener('mousemove', e => {{
            const p = pos(e);
            if (!mode) {{ const h = hit(p); cv.style.cursor = h==='move'?'move':(h?'nwse-resize':'default'); return; }}
            const dx = p.x - sx, dy = p.y - sy;
            if (mode === 'move') {{ box.x = oBox.x + dx; box.y = oBox.y + dy; }}
            else {{
              if (mode.includes('e')) box.w = Math.max(120, oBox.w + dx);
              if (mode.includes('s')) box.h = Math.max(80, oBox.h + dy);
              if (mode.includes('w')) {{ const nw = Math.max(120, oBox.w - dx); box.x = oBox.x + (oBox.w - nw); box.w = nw; }}
              if (mode.includes('n')) {{ const nh = Math.max(80, oBox.h - dy); box.y = oBox.y + (oBox.h - nh); box.h = nh; }}
              curPt = Math.max(10, Math.min(200, Math.round(oBox.pt * (box.w / oBox.w))));
              ptIn.value = curPt;
            }}
            syncEd(); updateInfo(); if (!isVid) draw();
          }});
          window.addEventListener('mouseup', () => mode = null);

          window.expJpg_{idx} = function() {{
            closeEd(); draw(true);
            const a = document.createElement('a'); a.download = 'insta_hook_{idx+1}.jpg'; a.href = cv.toDataURL('image/jpeg', 0.95); a.click();
            draw(false);
          }};
        }})();
      </script>
    </body></html>
    """

def fetch_youtube_shorts_ranking(yt_api_key, region="KR"):
    """YouTube Data API v3로 인기 급상승 중 쇼츠(60초 이하) 조회수 순위 수집"""
    def parse_sec(dur):
        m = re.match(r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', dur)
        if not m: return 999
        return int(m.group(1) or 0)*3600 + int(m.group(2) or 0)*60 + int(m.group(3) or 0)

    url = f"https://googleapis.com{region}&maxResults=50&key={yt_api_key}"
    req = urllib.request.urlopen(url, timeout=10)
    data = json.loads(req.read().decode("utf-8"))
    shorts = []
    for item in data.get("items", []):
        sec = parse_sec(item["contentDetails"]["duration"])
        if sec <= 65:
            views = int(item["statistics"].get("viewCount", 0))
            shorts.append({
                "title": item["snippet"]["title"],
                "channel": item["snippet"]["channelTitle"],
                "views": views,
                "url": f"https://youtube.com{item['id']}"
            })
    shorts.sort(key=lambda x: x["views"], reverse=True)
    return shorts[:15]

tab_editor, tab_ranking = st.tabs(["✨ 4종 후킹 에디터", "🔥 쇼츠 & 릴스 조회수 랭킹 보드"])

with tab_editor:
    up = st.file_uploader("사진 또는 움짤/짧은 영상 업로드 (JPG, PNG, GIF, MP4, MOV)", type=["jpg", "jpeg", "png", "webp", "gif", "mp4", "mov"])
    if up:
        ext = up.name.split(".")[-1].lower()
        is_vid = ext in ["mp4", "mov", "gif"]
        if st.session_state.get("lf") != up.name:
            raw = up.read()
            st.session_state.update({"proc": False, "lf": up.name, "is_vid": is_vid, "mp4_bytes": {}, "cleaned_done": False})
            if is_vid:
                tf = tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}")
                tf.write(raw)
                clip = VideoFileClip(tf.name)
                st.session_state["pi"] = Image.fromarray(clip.get_frame(min(1.0, clip.duration / 2)))
                if ext == "gif":
                    mt = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
                    clip.write_videofile(mt.name, codec="libx264", fps=24, preset="ultrafast", logger=None)
                    st.session_state["vp"] = mt.name
                    with open(mt.name, "rb") as f: st.session_state["mb64"] = base64.b64encode(f.read()).decode()
                else:
                    st.session_state["vp"] = tf.name
                    st.session_state["mb64"] = base64.b64encode(raw).decode()
                clip.close()
            else:
                im = Image.open(io.BytesIO(raw)).convert("RGB")
                st.session_state["orig_pi"] = im
                st.session_state["pi"] = im
                b = io.BytesIO()
                im.save(b, format="JPEG", quality=92)
                st.session_state["mb64"] = base64.b64encode(b.getvalue()).decode()

        c1, c2, c3 = st.columns([1, 2, 2])
        with c1:
            st.image(st.session_state["pi"], caption="클린업 완료 이미지" if st.session_state.get("cleaned_done") else "업로드된 미디어", width=160)
        with c2:
            topic = st.text_area("📝 사진/영상 주제 / 핵심 키워드 입력", placeholder="예: 피부관리샵인데 마사지인지 고문인지, 성수동 맛집 등", height=115)
        with c3:
            st.markdown("#### 👇 주제와 장면에 맞는 1~4순위 멘트 생성")
            if st.button("🚀 기존 문구 지우기 & AI 후킹 멘트 4순위 생성", type="primary", use_container_width=True):
                if not api_key:
                    st.error("왼쪽 사이드바에 API 키를 입력하세요.")
                else:
                    client = genai.Client(api_key=api_key)
                    if not st.session_state["is_vid"] and auto_clean_text:
                        with st.spinner("LaMa AI 지우개 모델이 기존 문구·워터마크를 감쪽같이 제거 중입니다..."):
                            cleaned_img, was_cleaned = clean_existing_text(client, st.session_state["orig_pi"])
                            st.session_state["pi"] = cleaned_img
                            st.session_state["cleaned_done"] = was_cleaned
                            b = io.BytesIO()
                            cleaned_img.save(b, format="JPEG", quality=92)
                            st.session_state["mb64"] = base64.b64encode(b.getvalue()).decode()

                    with st.spinner("AI가 장면을 분석해 4가지 후킹 멘트를 생성 중입니다..."):
                        try:
                            tg = f"핵심 주제: '{topic.strip()}'. 반드시 이 주제와 장면 분위기를 결합할 것." if topic.strip() else "장면 분위기를 분석할 것."
                            prompt = f"첨부된 이미지를 분석해 인스타/쓰레드에서 스크롤을 멈추게 할 자극적인 2줄 후킹 문구 4세트를 한국어로 작성해줘. {tg} 컨셉: {tone_opt}. 1순위(최고 어그로/호기심), 2순위(반전/궁금증), 3순위(공감/감성), 4순위(직설 팩트) 순으로 한 줄 13자 이내 딱 2줄씩 작성하고, 4세트는 반드시 '|||'로만 구분해 출력해. 번호/따옴표 금지."
                            res = client.models.generate_content(model="gemini-3.5-flash-lite", contents=[st.session_state["pi"], prompt])
                            parts = [p.strip() for p in res.text.strip().split("|||") if p.strip()]
                            while len(parts) < 4: parts.append("지금 확인 안 하면\n진짜 후회할 장면!")
                            st.session_state.update({"hooks": parts[:4], "proc": True, "mp4_bytes": {}})
                            st.rerun()
                        except Exception as e:
                            st.error(f"오류: {e}")

    if st.session_state.get("proc"):
        st.divider()
        if st.session_state.get("cleaned_done"):
            st.success("🧹 사진에 있던 기존 문구·낙서를 주변 배경과 자연스럽게 합성해 지운 뒤 에디터에 불러왔습니다.")
        st.info("💡 **사용 팁:** 사진은 **JPG**로 즉시 저장되며, 동영상/움짤은 화면 위에서 위치를 확인한 뒤 아래 **MP4 추출 패널**에서 표준 **MP4**로 저장할 수 있습니다.")
        W, H = get_size(ratio_opt)
        dw = 340
        dh = int(dw * (H / W))
        ranks = ["🥇 1순위 (최고 자극/클릭)", "🥈 2순위 (반전/궁금증)", "🥉 3순위 (공감/감성)", "🏅 4순위 (직설/임팩트)"]
        cols = st.columns(4)
        for idx in range(4):
            with cols[idx]:
                st.markdown(f"**{ranks[idx]}**")
                with st.expander(f"🎨 #{idx+1} 개별 폰트·크기·색상 설정", expanded=True):
                    fs = st.selectbox("폰트", list(GOOGLE_FONTS.keys()), key=f"f_{idx}")
                    r1a, r1b = st.columns(2)
                    pts = r1a.selectbox("기본크기(pt)", PT_SIZES, index=9, key=f"pt_{idx}")
                    sws = r1b.number_input("테두리굵기", 0, 15, 6, key=f"sw_{idx}")
                    r2a, r2b, r2c = st.columns(3)
                    tcs = r2a.color_picker("글자색", "#FFFFFF", key=f"tc_{idx}")
                    scs = r2b.color_picker("테두리", "#000000", key=f"sc_{idx}")
                    bcs = r2c.color_picker("배경색", "#000000", key=f"bc_{idx}")
                    fbs = st.checkbox("텍스트 배경 채우기", value=False, key=f"fb_{idx}")

                components.html(make_unified_editor(idx, st.session_state["is_vid"], st.session_state["mb64"], st.session_state["hooks"][idx], W, H, dw, GOOGLE_FONTS[fs], pts, tcs, scs, bcs, fbs, sws), height=dh + (45 if st.session_state["is_vid"] else 65))

                if st.session_state["is_vid"]:
                    with st.expander(f"🎬 #{idx+1} MP4 동영상 추출 설정", expanded=True):
                        v_txt = st.text_area("최종 MP4 문구", value=st.session_state["hooks"][idx], height=62, key=f"vt_{idx}")
                        vx_c, vy_c, vp_c = st.columns(3)
                        vx = vx_c.number_input("가로%", 5, 95, 50, key=f"vx_{idx}")
                        vy = vy_c.number_input("세로%", 5, 95, 81, key=f"vy_{idx}")
                        vpt = vp_c.number_input("크기pt", 10, 200, pts, key=f"vpt_{idx}")
                        if st.button(f"⚙️ #{idx+1} MP4 파일 만들기", key=f"mkmp4_{idx}", use_container_width=True):
                            with st.spinner("MP4 변환 중..."):
                                st.session_state["mp4_bytes"][idx] = render_mp4_video(st.session_state["vp"], v_txt, W, H, vx, vy, vpt, fs, tcs, scs, bcs, fbs, sws)
                        if idx in st.session_state.get("mp4_bytes", {}):
                            st.download_button(f"📥 #{idx+1} MP4 다운로드", data=st.session_state["mp4_bytes"][idx], file_name=f"insta_reels_{idx+1}.mp4", mime="video/mp4", type="primary", use_container_width=True, key=f"dlmp4_{idx}")

with tab_ranking:
    st.subheader("🔥 실시간 유튜브 쇼츠 & 인스타그램 릴스 조회수 랭킹 보드")
    st.caption("현재 조회수가 폭발하는 쇼츠/릴스 주소 리스트를 확인하고 후킹 멘트 레퍼런스로 활용하세요.")

    r_col1, r_col2 = st.columns([1.2, 1])

    with r_col1:
        st.markdown("### 📺 유튜브 쇼츠 조회수 TOP 랭킹 (URL 리스트)")
        rc1, rc2 = st.columns([1, 2])
        region_code = rc1.selectbox("국가 선택", ["KR (한국)", "US (미국)", "JP (일본)"], index=0)
        if rc2.button("🔄 실시간 유튜브 쇼츠 조회수 랭킹 불러오기", type="primary", use_container_width=True):
            if not api_key:
                st.error("왼쪽 사이드바에 Google API 키를 먼저 입력해주세요.")
            else:
                with st.spinner("유튜브 인기 급상승 쇼츠 조회수 순위를 수집 중입니다..."):
                    try:
                        st.session_state["yt_shorts_list"] = fetch_youtube_shorts_ranking(api_key, region_code.split()[0])
                    except Exception as e:
                        st.warning(f"⚠️ YouTube Data API v3 활성화가 필요합니다. 상세: {e}")

        if st.session_state.get("yt_shorts_list"):
            for rank_i, item in enumerate(st.session_state["yt_shorts_list"], 1):
                st.markdown(f"**{rank_i}위** | 👀 `{item['views']:,}회` | **{item['title']}** ({item['channel']}) — 👉 [쇼츠 바로보기]({item['url']})")
        else:
            st.info("위 버튼을 누르면 실시간 조회수 TOP 15 쇼츠 URL 리스트가 표시됩니다.")
            st.markdown("""
            * 🔗 **[유튜브 한국 인기 급상승 차트 바로가기](https://youtube.com)**
            * 🔗 **[유튜브 쇼츠(Shorts) 인기 피드 바로가기](https://youtube.com)**
            * 🔗 **[Google Cloud Console — YouTube Data API v3 무료 활성화](https://google.com)**
            """)

    with r_col2:
        st.markdown("### 📸 인스타그램 릴스 인기 랭킹 & 트렌드 사이트 리스트")
        st.markdown("""
        인스타그램은 외부 자동 수집이 제한되어 있어, 현재 조회수·인기 오디오·급상승 해시태그 랭킹을 바로 조회할 수 있는 핵심 사이트 리스트를 정리했습니다.

        * 🔥 **[인스타그램 공식 인기 릴스 탐색 피드](https://instagram.com)** — 현재 알고리즘 상단 노출 릴스 실시간 확인
        * 🎵 **[인스타그램 크리에이터 트렌드 리포트](https://instagram.com)** — 메타 공식 급상승 릴스 포맷 및 주간 트렌드
        * 📈 **[Social Blade — 인스타그램 인기 계정/조회수 랭킹](https://socialblade.com)** — 팔로워·조회수 급상승 크리에이터 순위표
        * 🏷️ **[Display Purposes — 인스타 급상승 해시태그 랭킹](https://displaypurposes.com)** — 키워드별 도달률 높은 태그 순위 조회
        * 🎬 **[TikTok Creative Center (릴스 선행 트렌드 랭킹)](https://tiktok.com)** — 1~2주 뒤 인스타 릴스로 넘어오는 숏폼 조회수 1위 영상·후킹 멘트 사전 포착
        """)

    st.divider()
    st.markdown("### 📌 나만의 레퍼런스 쇼츠/릴스 URL 저장 보드")
    if "saved_refs" not in st.session_state:
        st.session_state["saved_refs"] = [
            {"memo": "조회수 300만 뷰티/피부관리 후킹 레퍼런스", "url": "https://instagram.com"},
            {"memo": "유튜브 쇼츠 1위 반전 스토리 포맷", "url": "https://youtube.com"}
        ]
    ref_memo = st.text_input("메모 (예: 200만뷰 카페 후킹)", placeholder="영상 특징이나 후킹 멘트 메모")
    ref_url = st.text_input("영상 주소 (URL)", placeholder="https://instagram.com...")
    if st.button("➕ 레퍼런스 리스트에 추가", use_container_width=True):
        if ref_url.strip():
            st.session_state["saved_refs"].insert(0, {"memo": ref_memo.strip() or "저장된 숏폼 레퍼런스", "url": ref_url.strip()})
            st.rerun()
    for ref in st.session_state["saved_refs"]:
        st.markdown(f"- **{ref['memo']}** 👉 [링크 열기]({ref['url']})")
