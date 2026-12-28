import io
import zipfile
import numpy as np
import streamlit as st
from PIL import Image, ImageDraw, ImageOps, ImageStat

# Pillow 버전 호환성 처리
LANCZOS = getattr(Image, "Resampling", Image).LANCZOS

# 1. 사이트 설정
st.set_page_config(
    page_title="CGW 이미지 규격 변환기",
    page_icon="💫",
    layout="wide",
)

# --- 7가지 규격 설정 ---
SPECS = {
    "1_프로그램이미지": {"size": (1920, 1080), "format": "JPG", "margin": 0.7, "source": "logo"},
    "2_포스터이미지": {"size": (1164, 1674), "format": "JPG", "margin": 1.0, "source": "poster"},
    "3_커버이미지(SMR)": {"size": (1500, 2240), "format": "JPG", "margin": 1.05, "source": "poster"},
    "4_배너이미지": {"size": (1248, 300), "format": "JPG", "margin": 0.7, "source": "logo"},
    "5_썸네일이미지": {"size": (152, 152), "format": "JPG", "margin": 0.7, "source": "logo"},
    "6_서클이미지": {"size": (600, 600), "format": "PNG", "circle": True, "margin": 0.95, "source": "logo"},
    "7_로고이미지": {"size": (1120, 480), "format": "PNG", "transparent": True, "margin": 0.9, "source": "logo"},
}


def remove_solid_background_fast(img: Image.Image, tolerance: int = 45):
    """네 모서리 영역(5x5) 중앙값 색상을 기준으로 단색 배경을 제거하고 진단 정보를 반환"""
    arr = np.array(img.convert("RGBA"), dtype=np.int16)
    h, w = arr.shape[:2]
    p = max(1, min(5, h // 4, w // 4))

    corner_pixels = np.concatenate(
        [
            arr[:p, :p, :3].reshape(-1, 3),
            arr[:p, -p:, :3].reshape(-1, 3),
            arr[-p:, :p, :3].reshape(-1, 3),
            arr[-p:, -p:, :3].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_rgb = np.median(corner_pixels, axis=0)

    diff = np.abs(arr[:, :, :3] - bg_rgb)
    mask = (diff[:, :, 0] <= tolerance) & (diff[:, :, 1] <= tolerance) & (diff[:, :, 2] <= tolerance)
    total_pixels = h * w
    removed_ratio = (float(mask.sum()) / total_pixels * 100.0) if total_pixels > 0 else 0.0

    # R, G, B, A 모두 0으로 초기화
    arr[mask] = 0
    bg_hex = "#{:02X}{:02X}{:02X}".format(int(bg_rgb[0]), int(bg_rgb[1]), int(bg_rgb[2]))

    return Image.fromarray(arr.astype(np.uint8), mode="RGBA"), removed_ratio, bg_hex


def trim_transparent_margin(img: Image.Image) -> Image.Image:
    """단일 노이즈 점에 속지 않도록 유효 픽셀이 2개 이상인 행·열 기준으로 투명 여백 트리밍"""
    if img.mode != "RGBA":
        return img
    alpha = np.array(img.getchannel("A"))
    valid_y = np.where((alpha > 20).sum(axis=1) > 1)[0]
    valid_x = np.where((alpha > 20).sum(axis=0) > 1)[0]
    if len(valid_y) > 0 and len(valid_x) > 0:
        return img.crop((int(valid_x[0]), int(valid_y[0]), int(valid_x[-1]) + 1, int(valid_y[-1]) + 1))

    bbox = img.getbbox()
    return img.crop(bbox) if bbox else img


def get_mean_brightness(img: Image.Image) -> float:
    """알파 채널을 고려해 실제 보이는 영역의 평균 밝기 계산"""
    grayscale = img.convert("L")
    if img.mode == "RGBA":
        alpha = img.getchannel("A")
        stat = ImageStat.Stat(grayscale, mask=alpha)
        return float(stat.mean[0]) if stat.count[0] > 0 else 0.0
    stat = ImageStat.Stat(grayscale)
    return float(stat.mean[0])


def process_image(
    img: Image.Image,
    spec: dict,
    name: str = "",
    is_logo_only: bool = False,
    prog_margin: float = 0.7,
) -> Image.Image:
    target_w, target_h = spec["size"]
    margin_ratio = prog_margin if "1_프로그램이미지" in name else spec.get("margin", 0.9)
    is_logo_mode = (spec["source"] == "logo") or is_logo_only

    img_copy = img.copy()

    # 투명 여백 트리밍 (노이즈 보정)
    if is_logo_mode and img_copy.mode == "RGBA":
        img_copy = trim_transparent_margin(img_copy)

    is_white_logo = (get_mean_brightness(img_copy) > 190) if is_logo_mode else False

    # 규격별 리사이징
    if "1_프로그램이미지" in name:
        ratio = min(target_w * margin_ratio / img_copy.width, target_h * margin_ratio / img_copy.height)
        new_size = (max(1, int(img_copy.width * ratio)), max(1, int(img_copy.height * ratio)))
        img_copy = img_copy.resize(new_size, LANCZOS)
    elif spec["source"] == "poster":
        if is_logo_only:
            img_copy.thumbnail((int(target_w * 0.9), int(target_h * 0.9)), LANCZOS)
        else:
            img_copy = ImageOps.fit(img_copy, (target_w, target_h), LANCZOS)
    else:
        img_copy.thumbnail((int(target_w * margin_ratio), int(target_h * margin_ratio)), LANCZOS)

    # 배경색 결정
    if spec.get("transparent"):
        bg_color = (255, 255, 255, 0)
    elif is_white_logo:
        bg_color = (30, 30, 30, 255)
    else:
        bg_color = (255, 255, 255, 255)

    canvas = Image.new("RGBA", (target_w, target_h), bg_color)
    paste_pos = ((target_w - img_copy.width) // 2, (target_h - img_copy.height) // 2)

    if img_copy.mode == "RGBA":
        canvas.paste(img_copy, paste_pos, mask=img_copy)
    else:
        canvas.paste(img_copy, paste_pos)

    if spec.get("circle"):
        output_circle = Image.new("RGBA", (target_w, target_h), (255, 255, 255, 0))
        mask = Image.new("L", (target_w, target_h), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, target_w, target_h), fill=255)
        output_circle.paste(canvas, (0, 0), mask=mask)
        return output_circle

    return canvas


@st.cache_data(show_spinner=False)
def generate_all_assets(file_payloads: tuple, auto_remove_bg: bool, tolerance: int, prog_margin: float):
    """업로드된 바이트 데이터를 캐싱 처리하여 7종 이미지, ZIP 바이트, 진단 정보를 생성"""
    logo_img = None
    poster_img = None
    has_jpg_only = False

    for file_name, file_type, raw_bytes in file_payloads:
        opened = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        if file_name.endswith(".png") or file_type == "image/png":
            logo_img = opened
        else:
            poster_img = opened

    is_logo_only = len(file_payloads) == 1
    if is_logo_only:
        only_name, only_type, only_bytes = file_payloads[0]
        single_img = Image.open(io.BytesIO(only_bytes)).convert("RGBA")
        logo_img = single_img
        poster_img = single_img
        has_jpg_only = not (only_name.endswith(".png") or only_type == "image/png")
    elif logo_img is None and poster_img is not None:
        logo_img = poster_img
    elif poster_img is None and logo_img is not None:
        poster_img = logo_img

    orig_size = logo_img.size if logo_img is not None else (0, 0)
    removed_ratio = 0.0
    bg_hex = "-"

    if auto_remove_bg and logo_img is not None:
        logo_img, removed_ratio, bg_hex = remove_solid_background_fast(logo_img, tolerance=tolerance)
        if is_logo_only:
            poster_img = logo_img

    trimmed_logo = trim_transparent_margin(logo_img) if logo_img is not None else None
    trimmed_size = trimmed_logo.size if trimmed_logo is not None else (0, 0)
    brightness = get_mean_brightness(trimmed_logo) if trimmed_logo is not None else 0.0
    is_white = brightness > 190

    diag = {
        "orig_size": f"{orig_size[0]}x{orig_size[1]}",
        "trimmed_size": f"{trimmed_size[0]}x{trimmed_size[1]}",
        "removed_ratio": removed_ratio,
        "bg_hex": bg_hex,
        "brightness": brightness,
        "has_jpg_only": has_jpg_only,
    }

    preview_bytes = {}
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for name, spec in SPECS.items():
            source_img = poster_img if (poster_img and spec["source"] == "poster") else logo_img
            res_img = process_image(
                source_img,
                spec,
                name=name,
                is_logo_only=is_logo_only,
                prog_margin=prog_margin,
            )

            img_buf = io.BytesIO()
            if spec["format"] == "JPG":
                res_img.convert("RGB").save(img_buf, format="JPEG", quality=95)
                file_ext = "jpg"
            else:
                res_img.save(img_buf, format="PNG")
                file_ext = "png"

            data = img_buf.getvalue()
            preview_bytes[name] = data
            zip_file.writestr(f"{name}.{file_ext}", data)

    return preview_bytes, zip_buffer.getvalue(), is_white, diag


# --- UI 스타일링 ---
st.markdown(
    """
    <style>
    img { 
        border-radius: 0px !important; 
        box-shadow: 0px 4px 15px rgba(0, 0, 0, 0.1);
        border: 1px solid #eeeeee;
    }
    .img-label {
        background-color: #f0f2f6;
        padding: 4px 12px;
        border-radius: 8px;
        font-weight: bold;
        color: #31333F;
        font-size: 0.9rem;
        display: inline-block;
        margin-bottom: 8px;
    }
    div.stDownloadButton > button {
        background-color: #1E3A8A !important;
        color: white !important;
        font-size: 1.5rem !important;
        font-weight: 800 !important;
        padding: 25px 40px !important;
        border-radius: 15px !important;
        border: none !important;
        box-shadow: 0 8px 20px rgba(30, 58, 138, 0.3) !important;
        transition: all 0.3s ease !important;
        width: 100% !important;
        margin-top: 30px;
    }
    div.stDownloadButton > button:hover {
        background-color: #172554 !important;
        transform: translateY(-4px) !important;
        box-shadow: 0 12px 25px rgba(30, 58, 138, 0.5) !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# --- 사이드바 ---
with st.sidebar:
    st.title("⚙️ 설정 및 업로드")
    st.info("💡 로고만 올리거나, 로고와 포스터를 함께 올려서 변환할 수 있습니다.")
    st.markdown("---")
    st.markdown('<p style="font-size:1.1rem; font-weight:800; color:#1E3A8A;">📤 이미지를 업로드하세요</p>', unsafe_allow_html=True)
    st.markdown('<p style="font-size:0.85rem; color:#444444;">로고 이미지 (PNG/JPG) 1개 파일<br>또는 로고 (PNG) + 포스터 (JPG) 2개 파일</p>', unsafe_allow_html=True)
    uploaded_files = st.file_uploader(
        "이미지 업로드",
        type=["jpg", "jpeg", "png"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )

    st.markdown("---")
    st.markdown('<p style="font-size:1.0rem; font-weight:800; color:#1E3A8A;">✂️ 단색 배경 자동 제거 (누끼)</p>', unsafe_allow_html=True)
    auto_remove_bg = st.checkbox("JPG 로고 배경 투명하게 만들기", value=False)
    tolerance = st.slider(
        "배경 제거 강도 (허용 오차)",
        min_value=5,
        max_value=120,
        value=45,
        step=5,
        disabled=not auto_remove_bg,
        help="값이 클수록 배경과 비슷한 색상을 더 넓게 지웁니다.",
    )

    st.markdown("---")
    st.markdown('<p style="font-size:1.0rem; font-weight:800; color:#1E3A8A;">📐 1번 이미지 여백 조절</p>', unsafe_allow_html=True)
    prog_margin_pct = st.slider(
        "1번 프로그램 이미지 로고 크기 (%)",
        min_value=40,
        max_value=95,
        value=70,
        step=5,
        help="숫자를 낮출수록 1번 이미지의 좌우·상하 여백이 넓어집니다.",
    )
    prog_margin = prog_margin_pct / 100.0

    st.markdown("---")
    st.write("v2.0 - 콘텐츠제작팀")

# --- 메인 화면 ---
st.title("💫 CGW 프로그램 이미지 자동 생성기")

if uploaded_files:
    file_payloads = tuple((f.name.lower(), f.type, f.getvalue()) for f in uploaded_files)

    with st.spinner("7종 이미지를 생성하는 중..."):
        preview_bytes, zip_data, is_white, diag = generate_all_assets(
            file_payloads, auto_remove_bg, tolerance, prog_margin
        )

    st.subheader("🌠 변환 미리보기")
    if auto_remove_bg:
        st.caption(
            f"✂️ 배경 제거 적용 — 감지 배경색: {diag['bg_hex']} | 제거 비율: {diag['removed_ratio']:.1f}% | "
            f"크기 변화: {diag['orig_size']} → {diag['trimmed_size']} | 로고 밝기: {diag['brightness']:.0f}"
        )
    elif diag["has_jpg_only"]:
        st.caption("💡 단색 배경 JPG 로고라면 왼쪽에서 'JPG 로고 배경 투명하게 만들기'를 체크해 보세요.")

    if is_white:
        st.caption("✨ 화이트 로고가 감지되어 배경이 블랙으로 자동 전환되었습니다.")

    names = list(SPECS.keys())

    # 1행 (1~3번)
    row1 = st.columns(3)
    for idx in range(3):
        with row1[idx]:
            st.markdown(f'<div class="img-label">{names[idx]}</div>', unsafe_allow_html=True)
            st.image(preview_bytes[names[idx]], use_container_width=True)
    st.divider()

    # 2행 (4~6번)
    row2 = st.columns(3)
    for idx in range(3, 6):
        with row2[idx - 3]:
            st.markdown(f'<div class="img-label">{names[idx]}</div>', unsafe_allow_html=True)
            st.image(preview_bytes[names[idx]], use_container_width=True)
    st.divider()

    # 3행 (7번)
    row3 = st.columns([1, 1, 1])
    with row3[1]:
        st.markdown(f'<div class="img-label">{names[6]}</div>', unsafe_allow_html=True)
        st.image(preview_bytes[names[6]], use_container_width=True)

    st.divider()
    st.download_button(
        label="📥 [최종] 7종 이미지 패키지 다운로드",
        data=zip_data,
        file_name="CGW_Image_Pack.zip",
        mime="application/zip",
        use_container_width=True,
    )
else:
    st.warning("왼쪽 사이드바에서 이미지를 업로드해 주세요.")
