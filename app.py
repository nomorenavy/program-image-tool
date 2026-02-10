import streamlit as st
from PIL import Image, ImageOps, ImageDraw
import io
import zipfile

# 1. 사이트 설정
st.set_page_config(
    page_title="CGW 이미지 규격 변환기",
    page_icon="💫", 
    layout="wide"
)

# --- 7가지 규격 설정 ---
SPECS = {
    "1_프로그램이미지": {"size": (1920, 1080), "format": "JPG", "margin": 1.0, "source": "logo"},
    "2_포스터이미지": {"size": (1164, 1674), "format": "JPG", "margin": 1.0, "source": "poster"},
    "3_커버이미지(SMR)": {"size": (1500, 2240), "format": "JPG", "margin": 1.05, "source": "poster"},
    "4_배너이미지": {"size": (1248, 300), "format": "JPG", "margin": 0.7, "source": "logo"},
    "5_썸네일이미지": {"size": (152, 152), "format": "JPG", "margin": 0.7, "source": "logo"},
    "6_서클이미지": {"size": (600, 600), "format": "PNG", "circle": True, "margin": 0.95, "source": "logo"},
    "7_로고이미지": {"size": (1120, 480), "format": "PNG", "transparent": True, "margin": 0.9, "source": "logo"}
}

def process_image(img, spec, name=""):
    target_size = spec["size"]
    margin_ratio = spec.get("margin", 0.9)
    img_copy = img.copy()

    if spec["source"] == "logo" and img_copy.mode == 'RGBA':
        bbox = img_copy.getbbox()
        if bbox:
            img_copy = img_copy.crop(bbox)

    if "1_프로그램이미지" in name:
        ratio_w = target_size[0] * margin_ratio / img_copy.size[0]
        ratio_h = target_size[1] * margin_ratio / img_copy.size[1]
        final_ratio = min(ratio_w, ratio_h)
        new_size = (int(img_copy.size[0] * final_ratio), int(img_copy.size[1] * final_ratio))
        img_copy = img_copy.resize(new_size, Image.LANCZOS)
    elif spec["source"] == "poster" and margin_ratio >= 1.0:
        img_copy = ImageOps.fit(img_copy, target_size, Image.LANCZOS)
    else:
        max_w = int(target_size[0] * margin_ratio)
        max_h = int(target_size[1] * margin_ratio)
        img_copy.thumbnail((max_w, max_h), Image.LANCZOS)
    
    bg_color = (255, 255, 255, 0) if spec.get("transparent") else (255, 255, 255, 255)
    new_img = Image.new("RGBA", target_size, bg_color)
    paste_pos = ((target_size[0] - img_copy.size[0]) // 2, (target_size[1] - img_copy.size[1]) // 2)
    
    if img_copy.mode == 'RGBA':
        new_img.paste(img_copy, paste_pos, mask=img_copy)
    else:
        new_img.paste(img_copy, paste_pos)
    
    if spec.get("circle"):
        output_circle = Image.new("RGBA", target_size, (255, 255, 255, 0))
        mask = Image.new('L', target_size, 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0) + target_size, fill=255)
        output_circle.paste(new_img, (0, 0), mask=mask)
        return output_circle
    return new_img

# --- UI 스타일링 ---
st.markdown("""
    <style>
    img { border-radius: 0px !important; }
    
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
    
    .upload-text {
        font-size: 1.1rem !important;
        font-weight: 800 !important;
        color: #1E3A8A;
        margin-bottom: 5px;
    }

    .upload-subtext {
        font-size: 0.85rem !important;
        color: #444444;
        margin-bottom: 15px;
        line-height: 1.6;
        font-weight: 500;
    }

    div.stDownloadButton > button {
        background-color: #1E3A8A !important;
        color: white !important;
        font-size: 1.2rem !important;
        font-weight: bold !important;
        padding: 16px 30px !important;
        border-radius: 12px !important;
        border: none !important;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1) !important;
        transition: all 0.3s ease !important;
        width: 100% !important;
        margin-top: 20px;
    }
    
    div.stDownloadButton > button:hover {
        background-color: #172554 !important;
        transform: translateY(-2px) !important;
        box-shadow: 0 6px 12px rgba(0, 0, 0, 0.2) !important;
    }
    </style>
    """, unsafe_allow_html=True)

with st.sidebar:
    st.title("⚙️ 설정 및 업로드")
    st.info("💡 로고만 올리거나, 로고와 포스터를 함께 올려서 변환할 수 있습니다.")
    st.markdown("---")
    
    # [수정] 요청하신 문구와 줄 바꿈 적용
    st.markdown('<p class="upload-text">📤 이미지를 업로드하세요</p>', unsafe_allow_html=True)
    st.markdown('''
        <p class="upload-subtext">
        로고 이미지 (PNG) 1개 파일<br>
        또는 로고 (PNG) + 포스터 (JPG) 2개 파일
        </p>
        ''', unsafe_allow_html=True)
    
    uploaded_files = st.file_uploader("", type=['jpg', 'jpeg', 'png'], accept_multiple_files=True, label_visibility="collapsed")
    st.markdown("---")
    st.write("v1.3 - 콘텐츠제작팀")

st.title("💫 CGW 프로그램 이미지 자동 생성기")

if uploaded_files:
    logo_img = None
    poster_img = None

    for file in uploaded_files:
        if file.type == "image/png":
            logo_img = Image.open(file).convert("RGBA")
        else:
            poster_img = Image.open(file).convert("RGBA")

    if len(uploaded_files) == 1:
        single_img = Image.open(uploaded_files[0]).convert("RGBA")
        logo_img = single_img
        poster_img = single_img

    st.subheader("🌠 변환 미리보기")
    processed_images = {}
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "a", zipfile.ZIP_DEFLATED, False) as zip_file:
        for name, spec in SPECS.items():
            source_img = poster_img if (poster_img and spec["source"] == "poster") else logo_img
            res_img = process_image(source_img, spec, name=name)
            processed_images[name] = res_img
            
            img_byte_arr = io.BytesIO()
            if spec["format"] == "JPG":
                res_img.convert("RGB").save(img_byte_arr, format="JPEG", quality=95)
                file_ext = "jpg"
            else:
                res_img.save(img_byte_arr, format="PNG")
                file_ext = "png"
            zip_file.writestr(f"{name}.{file_ext}", img_byte_arr.getvalue())

    names = list(SPECS.keys())
    row1 = st.columns(3)
    for idx in range(3):
        with row1[idx]:
            st.markdown(f'<div class="img-label">{names[idx]}</div>', unsafe_allow_html=True)
            st.image(processed_images[names[idx]], use_container_width=True)
    st.divider()
    
    row2 = st.columns(3)
    for idx in range(3, 6):
        with row2[idx-3]:
            st.markdown(f'<div class="img-label">{names[idx]}</div>', unsafe_allow_html=True)
            st.image(processed_images[names[idx]], use_container_width=True)
    st.divider()
    
    row3 = st.columns([1, 1, 1])
    with row3[1]:
        st.markdown(f'<div class="img-label">{names[6]}</div>', unsafe_allow_html=True)
        st.image(processed_images[names[6]], use_container_width=True)

    st.divider()
    st.download_button(
        label="📥 [최종] 이미지 패키지 다운로드 (ZIP)",
        data=zip_buffer.getvalue(),
        file_name="CGW_Image_Pack.zip",
        mime="application/zip"
    )
else:
    st.warning("왼쪽 사이드바에서 이미지를 업로드해 주세요.")
