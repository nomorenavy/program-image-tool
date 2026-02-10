import streamlit as st
from PIL import Image, ImageOps, ImageDraw
import io
import zipfile

# 사이트 설정 및 타이틀 (여기에 아이콘 설정을 추가합니다)
st.set_page_config(
    page_title="CGW 이미지 규격 변환기",
    page_icon="💫", # 여기에 원하는 이모지나 이미지 URL을 넣을 수 있어요!
    layout="wide"
)

# 사이트 설정 및 타이틀
st.set_page_config(page_title="CGW 이미지 규격 변환기", layout="wide")
st.title("💫 CGW 프로그램 이미지 자동 생성기")
# 요청하신 고정 문구
st.info("💡 로고만 올리거나, 로고와 포스터를 함께 올려서 변환할 수 있습니다.")

# --- 7가지 규격 설정 ---
SPECS = {
    "1_프로그램이미지": {"size": (1920, 1080), "format": "JPG", "margin": 1.0, "source": "logo"}, # 마진 1.0 적용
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

    # 1. 로고 소스인 경우 투명 여백을 바짝 깎아냄 (트리밍)
    if spec["source"] == "logo" and img_copy.mode == 'RGBA':
        bbox = img_copy.getbbox()
        if bbox:
            img_copy = img_copy.crop(bbox)

    # 2. 1번 프로그램이미지 전용: 비율을 유지하되 가로/세로 중 꽉 차는 쪽에 강제 맞춤
    if "1_프로그램이미지" in name:
        ratio_w = target_size[0] * margin_ratio / img_copy.size[0]
        ratio_h = target_size[1] * margin_ratio / img_copy.size[1]
        
        # 이미지가 잘리지 않는 선에서 최대 크기 비율 선택
        final_ratio = min(ratio_w, ratio_h)
        new_size = (int(img_copy.size[0] * final_ratio), int(img_copy.size[1] * final_ratio))
        img_copy = img_copy.resize(new_size, Image.LANCZOS)
    
    # 3. 포스터 소스(2, 3번) 대응
    elif spec["source"] == "poster" and margin_ratio >= 1.0:
        img_copy = ImageOps.fit(img_copy, target_size, Image.LANCZOS)
        
    # 4. 그 외 일반 로고 대응
    else:
        max_w = int(target_size[0] * margin_ratio)
        max_h = int(target_size[1] * margin_ratio)
        img_copy.thumbnail((max_w, max_h), Image.LANCZOS)
    
    # 배경 생성 (7번은 투명, 나머지는 흰색)
    bg_color = (255, 255, 255, 0) if spec.get("transparent") else (255, 255, 255, 255)
    new_img = Image.new("RGBA", target_size, bg_color)
    
    paste_pos = (
        (target_size[0] - img_copy.size[0]) // 2,
        (target_size[1] - img_copy.size[1]) // 2
    )
    
    if img_copy.mode == 'RGBA':
        new_img.paste(img_copy, paste_pos, mask=img_copy)
    else:
        new_img.paste(img_copy, paste_pos)
    
    # 서클 처리
    if spec.get("circle"):
        output_circle = Image.new("RGBA", target_size, (255, 255, 255, 0))
        mask = Image.new('L', target_size, 0)
        draw = ImageDraw.Draw(mask)
        draw.ellipse((0, 0) + target_size, fill=255)
        output_circle.paste(new_img, (0, 0), mask=mask)
        return output_circle
        
    return new_img

# --- UI 부분 ---
uploaded_files = st.file_uploader("이미지를 업로드하세요 (최대 2개)", type=['jpg', 'jpeg', 'png'], accept_multiple_files=True)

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

    st.subheader("🖼️ 변환 미리보기")
    processed_images = {}
    zip_buffer = io.BytesIO()

    with zipfile.ZipFile(zip_buffer, "a", zipfile.ZIP_DEFLATED, False) as zip_file:
        for name, spec in SPECS.items():
            source_img = poster_img if (poster_img and spec["source"] == "poster") else logo_img
            # 함수 호출 시 name 인자를 전달하여 1번 이미지를 특별 관리하도록 함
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

    # 레이아웃 출력 (3단 구성)
    names = list(SPECS.keys())
    row1 = st.columns(3)
    for idx in range(3):
        with row1[idx]:
            st.caption(names[idx])
            st.image(processed_images[names[idx]], use_container_width=True)
    st.divider()
    
    row2 = st.columns(3)
    for idx in range(3, 6):
        with row2[idx-3]:
            st.caption(names[idx])
            st.image(processed_images[names[idx]], use_container_width=True)
    st.divider()
    
    row3 = st.columns([1, 1, 1])
    with row3[1]:
        st.caption(names[6])
        st.image(processed_images[names[6]], use_container_width=True)

    st.divider()
    st.download_button(
        label="📥 [최종] 이미지 패키지 다운로드 (ZIP)",
        data=zip_buffer.getvalue(),
        file_name="CGW_Image_Pack.zip",
        mime="application/zip"
    )
