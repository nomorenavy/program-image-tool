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
    "1_프로그램이미지": {"size": (1920, 1080), "format": "JPG", "margin": 1.0, "source": "logo"},
    "2_포스터이미지": {"size": (1164, 1674), "format": "JPG", "margin": 1.0, "source": "poster"},
    "3_커버이미지(SMR)": {"size": (1500, 2240), "format": "JPG", "margin": 1.05, "source": "poster"},
    "4_배너이미지": {"size": (1248, 300), "format": "JPG", "margin": 0.7, "source": "logo"},
    "5_썸네일이미지": {"size": (152, 152), "format": "JPG", "margin": 0.7, "source": "logo"},
    "6_서클이미지": {"size": (600, 600), "format": "PNG", "circle": True, "margin": 0.95, "source": "logo"},
    "7_로고이미지": {"size": (1120, 480), "format": "PNG", "transparent": True, "margin": 0.9, "source": "logo"},
}


def remove_solid_background_fast(img: Image.Image, tolerance: int = 35) -> Image.Image:
    """NumPy 벡터 연산으로 네 모서리 평균 색상과 유사한 단색 배경을 고속 제거"""
    arr = np.array(img.convert("RGBA"), dtype=np.int16)
    # 네 모서리 픽셀의 평균 RGB 계산
    corners = np.array([arr[0, 0, :3], arr[0, -1, :3], arr[-1, 0, :3], arr[-1, -1, :3]])
    bg_rgb = corners.mean(axis=0)

    # 배경색과의 차이가 tolerance 이내인 픽셀 마스크 생성
    diff = np.abs(arr[:, :, :3] - bg_rgb)
    mask = (diff[:, :, 0] <= tolerance) & (diff[:, :, 1] <= tolerance) & (diff[:, :, 2] <= tolerance)
    arr[mask, 3] = 0

    return Image.fromarray(arr.astype(np.uint8), mode="RGBA")


def is_bright_image(img: Image.Image) -> bool:
    """알파 채널을 고려해 로고 영역의 평균 밝기가 200 초과인지 판별"""
    grayscale = img.convert("L")
    if img.mode == "RGBA":
        alpha = img.getchannel("A")
        stat = ImageStat.Stat(grayscale, mask=alpha)
        if stat.count[0] == 0:
            return False
    else:
        stat = ImageStat.Stat(grayscale)
    return stat.mean[0] > 200


def process_image(img: Image.Image, spec: dict, name: str = "", is_logo_only: bool = False) -> Image.Image:
    target_w, target_h = spec["size"]
    margin_ratio = spec.get("margin", 0.9)
    is_logo_mode = (spec["source"] == "logo") or is_logo_only

    img_copy = img.copy()

    # 투명 여백 트리밍
    if is_logo_mode and img_copy.mode == "RGBA":
        bbox = img_copy.getbbox()
        if bbox:
            img_copy = img_copy.crop(bbox)

    is_white_logo = is_bright_image(img_copy) if is_logo_mode else False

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
def generate_all_assets(file_payloads: tuple, auto_remove_bg: bool, tolerance: int):
    """업로드된 바이트 데이터를 캐싱 처리하여 7종 이미지와 ZIP 바이트를 생성"""
    logo_img = None
    poster_img = None

    for file_type, raw_bytes in file_payloads:
        opened = Image.open(io.BytesIO(raw_bytes)).convert("RGBA")
        if file_type == "image/png":
            logo_img = opened
        else:
            poster_img = opened

    is_logo_only = len(file_payloads) == 1
    if is_logo_only:
        single_img = Image.open(io.BytesIO(file_payloads[0][1])).convert("RGBA")
        logo_img = single_img
        poster_img = single_img
    elif logo_img is None and poster_img is not None:
        logo_img = poster_img
    elif poster_img is None and logo_img is not None:
        poster_img = logo_img

    if auto_remove_bg and logo_img is not None:
        logo_img = remove_solid_background_fast(logo_img, tolerance=tolerance)
        if is_logo_only:
            poster_img = logo_img

    is_white = bool(logo_img and is_bright_image(logo_img))

    preview_bytes = {}
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for name, spec in SPECS.items():
            source_img = poster_img if (poster_img and spec["source"] == "poster") else logo_img
            res_img = process_image(source_img, spec, name=name, is_logo_only=is_logo_only)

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

    return preview_bytes, zip_buffer.getvalue(), is_white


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
        max_value=100,
        value=35,
        step=5,
        disabled=not auto_remove_bg,
        help="값이 클수록 배경과 비슷한 색상을 더 넓게 지웁니다.",
    )

    st.markdown("---")
    st.write("v1.8 - 콘텐츠제작팀")

# --- 메인 화면 ---
st.title("💫 CGW 프로그램 이미지 자동 생성기")

if uploaded_files:
    # 캐싱을 위해 (파일타입, 바이트) 튜플로 변환
    file_payloads = tuple((f.type, f.getvalue()) for f in uploaded_files)

    with st.spinner("7종 이미지를 생성하는 중..."):
        preview_bytes, zip_data, is_white = generate_all_assets(
            file_payloads, auto_remove_bg, tolerance
        )

    st.subheader("🌠 변환 미리보기")
    if auto_remove_bg:
        st.caption(f"✂️ 단색 배경 자동 제거가 적용되었습니다. (허용 오차: {tolerance})")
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
