"""
MDX-Net 다중 모델 설정 파일
다양한 MDX-Net 모델을 관리하고 선택 가능하게 함
"""
import os
from pathlib import Path

class Config:
    # 서버 설정
    HOST = '0.0.0.0'
    PORT = 5000
    DEBUG = True
    SECRET_KEY = 'mdx-multi-model-secret-key'

    # 파일 경로 설정
    BASE_DIR = Path(__file__).parent
    UPLOAD_FOLDER = BASE_DIR / 'uploads'
    OUTPUT_FOLDER = BASE_DIR / 'outputs'
    MODEL_FOLDER = BASE_DIR / 'mdx_models'
    LOG_FOLDER = BASE_DIR / 'logs'

    # 파일 제한 설정
    MAX_FILE_SIZE = 200 * 1024 * 1024  # 200MB
    ALLOWED_EXTENSIONS = ['.mp3', '.wav', '.flac', '.m4a', '.aiff', '.ogg']
    MAX_AUDIO_DURATION = 1200  # 20분

    # 작업 설정
    MAX_CONCURRENT_JOBS = 3
    CLEANUP_INTERVAL = 3600  # 1시간
    FILE_RETENTION_HOURS = 24

    # CORS 설정
    CORS_ORIGINS = [
        'http://localhost:3000',
        'http://localhost:3001',
        'https://ai-sound-track-2.vercel.app'
    ]

    # 로깅 설정
    LOG_LEVEL = 'INFO'
    LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'

    # ============================================================
    # MDX-Net 모델 카탈로그
    # UVR 공식 모델 저장소: https://github.com/TRvlvr/model_repo
    #
    # 품질 설정: 모델별 mdx_params에서 정의
    # - segment_size: 4096 (극한 품질)
    # - overlap: 0.9 (90%)
    # - hop_length: 1024
    # ============================================================

    MDX_MODELS = {
        # 최고 품질 악기 분리
        'UVR-MDX-NET-Inst_HQ_5': {
            'url': 'https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Inst_HQ_5.onnx',
            'filename': 'UVR-MDX-NET-Inst_HQ_5.onnx',
            'size_mb': 56.3,
            'description': '최고 품질 악기 분리',
            'category': 'instruments',
            'stems': ['vocals', 'instruments'],
            'quality': 'excellent',
            'recommended': True,
            'mdx_params': {'segment_size': 4096, 'overlap': 0.95, 'hop_length': 1024}
        },

        # 고품질 보컬 분리
        'UVR-MDX-NET-Voc_FT': {
            'url': 'https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/UVR-MDX-NET-Voc_FT.onnx',
            'filename': 'UVR-MDX-NET-Voc_FT.onnx',
            'size_mb': 63.7,
            'description': '파인튜닝된 보컬 분리',
            'category': 'vocals',
            'stems': ['vocals', 'instruments'],
            'quality': 'excellent',
            'recommended': True,
            'mdx_params': {'segment_size': 4096, 'overlap': 0.95, 'hop_length': 1024}
        },

        # Kim 보컬 모델
        'Kim_Vocal_2': {
            'url': 'https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/Kim_Vocal_2.onnx',
            'filename': 'Kim_Vocal_2.onnx',
            'size_mb': 56.3,
            'description': 'Kim 보컬 분리 v2',
            'category': 'vocals',
            'stems': ['vocals', 'instruments'],
            'quality': 'excellent',
            'recommended': True,
            'mdx_params': {'segment_size': 4096, 'overlap': 0.95, 'hop_length': 1024}
        },

        # 리버브 제거
        'Reverb_HQ_By_FoxJoy': {
            'url': 'https://github.com/TRvlvr/model_repo/releases/download/all_public_uvr_models/Reverb_HQ_By_FoxJoy.onnx',
            'filename': 'Reverb_HQ_By_FoxJoy.onnx',
            'size_mb': 56.3,
            'description': '고품질 리버브 제거',
            'category': 'reverb',
            'stems': ['no_reverb', 'reverb'],
            'quality': 'excellent',
            'recommended': True,
            'mdx_params': {'segment_size': 4096, 'overlap': 0.95, 'hop_length': 1024}
        }
    }

    # 기본 모델 설정
    DEFAULT_MODEL = 'UVR-MDX-NET-Inst_HQ_5'

    @classmethod
    def create_directories(cls):
        """필요한 디렉토리들 생성"""
        for directory in [cls.UPLOAD_FOLDER, cls.OUTPUT_FOLDER, cls.MODEL_FOLDER, cls.LOG_FOLDER]:
            directory.mkdir(exist_ok=True, parents=True)

    @classmethod
    def get_model_path(cls, model_name: str) -> Path:
        """모델 파일 경로 반환"""
        if model_name in cls.MDX_MODELS:
            return cls.MODEL_FOLDER / cls.MDX_MODELS[model_name]['filename']
        raise ValueError(f"Unknown model: {model_name}")

    @classmethod
    def get_models_by_category(cls, category: str = None):
        """카테고리별 모델 필터링"""
        if category is None:
            return cls.MDX_MODELS
        return {name: info for name, info in cls.MDX_MODELS.items() if info['category'] == category}

    @classmethod
    def get_recommended_models(cls):
        """추천 모델만 반환"""
        return {name: info for name, info in cls.MDX_MODELS.items() if info.get('recommended', False)}

