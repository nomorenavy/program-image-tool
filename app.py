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


def process_image(img
