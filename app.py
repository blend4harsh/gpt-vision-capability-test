import streamlit as st
import requests
import base64
from PIL import Image
import io
import threading
import time

# ── Config ───────────────────────────────────────────────────────────────────
OPENAI_API_KEY = st.secrets["OPENAI_API_KEY"]
EDIT_URL = "https://api.openai.com/v1/images/edits"
HEADERS  = {"Authorization": f"Bearer {OPENAI_API_KEY}"}
MAX_DIM  = 1024

MODES = {
    "⚡ Fast":     {"quality": "low",  "size": "1024x1024"},
    "🎯 Accurate": {"quality": "high", "size": "1024x1024"},
}

# ── Helpers ──────────────────────────────────────────────────────────────────

def resize_to_max(img: Image.Image, max_dim: int = MAX_DIM) -> Image.Image:
    if max(img.size) > max_dim:
        img = img.copy()
        img.thumbnail((max_dim, max_dim), Image.LANCZOS)
    return img

def img_to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()

def pil_to_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=92)
    return buf.getvalue()

def _run_generation(room_img, tile_img, surface, quality, size, extra, result_holder, session):
    """Background thread: calls OpenAI and writes result into result_holder."""
    prompt = f"""You are given two images: the FIRST is a photo of a room, the SECOND is a tile/material sample.

Task: Replace ONLY the {surface} surface in the room photo with the tile pattern shown in the second image, as if it were physically installed there.

Strict requirements:
- Keep everything else in the room exactly as it is: furniture, decor, other surfaces, windows, doors, lighting, shadows, camera angle, and perspective must stay identical to the original room photo.
- The tile pattern must follow the room's existing perspective, scale, and lighting realistically (correct vanishing point, shading, reflections).
- Do not place tile on top of furniture or objects — only on the visible bare {surface} area.
- The output must be photorealistic, not a flat overlay or collage.
{extra.strip()}

Output one photorealistic image of the same room with the new {surface} material installed."""

    files = [
        ("image[]", ("room.png", img_to_png_bytes(room_img), "image/png")),
        ("image[]", ("tile.png", img_to_png_bytes(tile_img), "image/png")),
    ]
    data = {
        "model": "gpt-image-2",
        "prompt": prompt,
        "size": size,
        "quality": quality,
        "n": "1",
    }
    try:
        resp = session.post(EDIT_URL, headers=HEADERS, data=data, files=files, timeout=120)
        if resp.status_code != 200:
            result_holder["error"] = f"{resp.status_code}: {resp.text[:400]}"
            return
        b64 = resp.json()["data"][0]["b64_json"]
        result_holder["image"] = Image.open(io.BytesIO(base64.b64decode(b64)))
    except Exception as e:
        result_holder["error"] = str(e)

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(page_title="Tile Visualizer", page_icon="🏠", layout="wide")

st.markdown("""
<style>
/* ── Layout ── */
.block-container {
    padding: 1rem 1rem 3rem 1rem !important;
    max-width: 1100px;
}

/* ── Mobile: stack the two upload columns vertically ── */
@media (max-width: 768px) {
    [data-testid="stHorizontalBlock"] {
        flex-wrap: wrap;
        gap: 0 !important;
    }
    [data-testid="stHorizontalBlock"] > [data-testid="column"] {
        width: 100% !important;
        flex: 1 1 100% !important;
        min-width: 100% !important;
    }
}

/* ── Buttons ── */
.stButton > button {
    width: 100%;
    min-height: 48px;
    font-size: 1rem;
    border-radius: 12px;
    font-weight: 600;
    transition: transform 0.1s ease, box-shadow 0.1s ease;
}
.stButton > button:active { transform: scale(0.98); }

[data-testid="baseButton-primary"] {
    min-height: 56px;
    font-size: 1.1rem;
    letter-spacing: 0.01em;
}

/* Cancel button — red */
.cancel-wrap .stButton > button {
    background: #ff4b4b !important;
    color: white !important;
    border: none !important;
}
.cancel-wrap .stButton > button:hover {
    background: #e03c3c !important;
}

/* ── Upload placeholder boxes ── */
.upload-placeholder {
    border: 2px dashed #cccccc;
    border-radius: 14px;
    padding: 50px 20px;
    text-align: center;
    color: #aaaaaa;
    font-size: 0.95rem;
    margin-top: 8px;
}

/* ── Progress timer badge ── */
.timer-badge {
    display: inline-block;
    background: #f0f2f6;
    border-radius: 20px;
    padding: 6px 16px;
    font-size: 0.9rem;
    font-weight: 500;
    color: #444;
    margin-bottom: 8px;
}

/* ── Result captions ── */
.result-caption {
    text-align: center;
    color: #888;
    font-size: 0.82rem;
    margin-top: 4px;
}

/* ── Section headers ── */
h1 { font-size: 1.9rem !important; margin-bottom: 0 !important; }
h2, h3 { margin-top: 0.5rem !important; }

/* ── Download button ── */
[data-testid="stDownloadButton"] > button {
    min-height: 48px;
    border-radius: 12px;
    font-weight: 600;
}
</style>
""", unsafe_allow_html=True)

# ── Header ────────────────────────────────────────────────────────────────────
st.title("🏠 Tile Visualizer")
st.caption("See how any tile looks installed in your room — powered by AI.")

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.header("⚙️ Settings")

    mode = st.radio(
        "Generation speed",
        list(MODES.keys()),
        help="Fast uses low quality (quicker & cheaper). Accurate uses high quality for best photorealism.",
    )
    quality = MODES[mode]["quality"]
    size    = MODES[mode]["size"]

    st.markdown("---")
    extra = st.text_area(
        "Extra instructions (optional)",
        placeholder="e.g. glossy finish, visible grout lines, matte look, herringbone pattern…",
        height=90,
    )

    st.markdown("---")
    st.info("💡 **Tips for best results:**\n- Use a clear, well-lit room photo\n- Tile sample should be flat & evenly lit\n- Avoid blurry or dark images")

# ── Upload row ────────────────────────────────────────────────────────────────
c1, c2 = st.columns(2, gap="medium")

with c1:
    st.subheader("1️⃣ Room Photo")
    room_file = st.file_uploader("Upload room image", type=["jpg", "jpeg", "png"], key="room",
                                  label_visibility="collapsed")
    if room_file:
        room_img = resize_to_max(Image.open(room_file))
        st.image(room_img, use_container_width=True)
    else:
        room_img = None
        st.markdown(
            '<div class="upload-placeholder">📷<br>Upload a room photo<br><small>JPG / PNG</small></div>',
            unsafe_allow_html=True,
        )

with c2:
    st.subheader("2️⃣ Tile Sample")
    tile_file = st.file_uploader("Upload tile image", type=["jpg", "jpeg", "png"], key="tile",
                                  label_visibility="collapsed")
    if tile_file:
        tile_img = Image.open(tile_file)
        tile_img = resize_to_max(tile_img, 768)
        st.image(tile_img, use_container_width=True)
    else:
        tile_img = None
        st.markdown(
            '<div class="upload-placeholder">🪟<br>Upload a tile sample<br><small>JPG / PNG</small></div>',
            unsafe_allow_html=True,
        )

st.markdown("---")

# ── Surface picker & Generate / Cancel ───────────────────────────────────────
st.subheader("3️⃣ Choose Surface & Generate")

surface = st.radio(
    "Which surface to tile?",
    ["Floor", "Wall", "Ceiling"],
    horizontal=True,
    label_visibility="collapsed",
)
st.caption(f"Surface: **{surface}**  ·  Mode: **{mode}**")

generating = st.session_state.get("generating", False)

if room_img is None or tile_img is None:
    st.info("⬆️ Upload both a room photo and a tile sample above to continue.")

elif generating:
    # ── Generating: show live timer + cancel button ───────────────────────
    thread        = st.session_state.get("gen_thread")
    result_holder = st.session_state.get("result_holder", {})

    if thread and not thread.is_alive():
        # Done — commit result to session state and re-enter idle branch
        st.session_state.generating = False
        if "image" in result_holder:
            st.session_state["result"]         = result_holder["image"]
            st.session_state["result_room"]    = st.session_state.get("gen_room")
            st.session_state["result_surface"] = st.session_state.get("gen_surface")
        elif "error" in result_holder:
            st.session_state["gen_error"] = result_holder["error"]
        st.rerun()
    else:
        elapsed = int(time.time() - st.session_state.get("gen_start", time.time()))
        st.markdown(
            f'<div class="timer-badge">⏳ Generating… {elapsed}s</div>',
            unsafe_allow_html=True,
        )
        st.progress(min(elapsed / 40, 0.95))  # rough progress bar (caps at 95%)

        st.markdown('<div class="cancel-wrap">', unsafe_allow_html=True)
        if st.button("❌ Cancel Generation", use_container_width=True):
            req_session = st.session_state.get("req_session")
            if req_session:
                req_session.close()           # aborts the in-flight HTTP request
            st.session_state.generating = False
            st.session_state.pop("result", None)
            st.session_state.pop("gen_error", None)
            st.warning("Generation cancelled.")
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

        time.sleep(1)
        st.rerun()

else:
    # ── Idle: show any previous error then the generate button ────────────
    if st.session_state.get("gen_error"):
        err = st.session_state.pop("gen_error")
        st.error(f"Generation failed: {err}")
        if "organization" in err or "verified" in err:
            st.caption("Your OpenAI account may need identity verification — visit platform.openai.com/settings/organization/general.")

    if st.button(f"✨ Generate — {surface} with selected tile", type="primary", use_container_width=True):
        req_session   = requests.Session()
        result_holder = {}
        thread = threading.Thread(
            target=_run_generation,
            args=(room_img, tile_img, surface.lower(), quality, size, extra or "",
                  result_holder, req_session),
            daemon=True,
        )
        st.session_state.update({
            "generating":    True,
            "gen_thread":    thread,
            "result_holder": result_holder,
            "req_session":   req_session,
            "gen_start":     time.time(),
            "gen_room":      room_img,
            "gen_surface":   surface,
        })
        thread.start()
        st.rerun()

# ── Result ────────────────────────────────────────────────────────────────────
if not generating and "result" in st.session_state:
    st.markdown("---")
    st.subheader("✅ Result")

    r1, r2 = st.columns(2, gap="medium")
    with r1:
        st.image(st.session_state["result_room"], use_container_width=True)
        st.markdown('<p class="result-caption">Original room</p>', unsafe_allow_html=True)
    with r2:
        st.image(st.session_state["result"], use_container_width=True)
        st.markdown(
            f'<p class="result-caption">{st.session_state["result_surface"]} tiled ✅</p>',
            unsafe_allow_html=True,
        )

    st.download_button(
        label="⬇️ Download Result",
        data=pil_to_bytes(st.session_state["result"]),
        file_name="tiled_room.jpg",
        mime="image/jpeg",
        use_container_width=True,
    )
