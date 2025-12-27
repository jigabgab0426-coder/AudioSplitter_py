"""
MDX-Net 다중 모델 오디오 프로세서
audio-separator 라이브러리 사용 (공식 UVR 구현)
"""

import os
import logging
import torch
import time
import sys
from pathlib import Path
from typing import Optional, Callable
from dataclasses import dataclass
from audio_separator.separator import Separator
from config import Config

logger = logging.getLogger(__name__)


class TqdmCapture:
    """tqdm 진행률을 캡처하는 클래스"""
    def __init__(self, progress_callback):
        self.progress_callback = progress_callback
        self.last_percentage = 0

    def write(self, s):
        # tqdm의 진행률 문자열에서 퍼센트 추출
        if '%' in s and '|' in s:
            try:
                parts = s.split('%')
                if len(parts) > 0:
                    percent_str = parts[0].strip().split()[-1]
                    percentage = int(percent_str)

                    if percentage > self.last_percentage:
                        self.last_percentage = percentage
                        if self.progress_callback:
                            self.progress_callback(percentage, f"음원 분리 중... ({percentage}%)")
            except (ValueError, IndexError):
                pass
        return len(s)

    def flush(self):
        pass

@dataclass
class SeparationResult:
    vocals_path: str
    instruments_path: str
    model_used: str
    duration: float


class MDXNetSeparator:
    """
    MDX-Net 다중 모델 음원 분리 프로세서

    audio-separator 라이브러리를 사용하여 고품질 분리 제공

    지원 모델:
    - UVR-MDX-NET-Inst_HQ 시리즈
    - Kim Vocal/Inst 시리즈
    - Reverb 제거 모델
    - 카라오케 모델 등
    """

    def __init__(self, device: str = 'auto'):
        """
        MDX-Net 분리기 초기화

        Args:
            device: 'auto', 'cuda', 또는 'cpu'
                   'auto': GPU 사용 가능하면 GPU, 아니면 CPU (기본값)
        """
        # GPU 자동 감지 및 fallback
        if device == 'auto':
            if torch.cuda.is_available():
                self.device = 'cuda'
                self.use_cuda = True
                self.use_cpu = False
                gpu_name = torch.cuda.get_device_name(0)
                logger.info(f"🚀 GPU 감지됨: {gpu_name}")
                logger.info(f"   CUDA 버전: {torch.version.cuda}")
            else:
                self.device = 'cpu'
                self.use_cuda = False
                self.use_cpu = True
                logger.warning("⚠️ GPU를 사용할 수 없습니다. CPU 모드로 실행합니다.")
        elif device == 'cuda':
            if torch.cuda.is_available():
                self.device = 'cuda'
                self.use_cuda = True
                self.use_cpu = False
                logger.info(f"🚀 GPU 모드 강제 활성화: {torch.cuda.get_device_name(0)}")
            else:
                logger.error("❌ GPU 모드가 요청되었지만 CUDA를 사용할 수 없습니다.")
                raise RuntimeError("CUDA is not available")
        else:
            self.device = 'cpu'
            self.use_cuda = False
            self.use_cpu = True
            logger.info("💻 CPU 모드로 실행")

        self.model_configs = {}

        logger.info(f"MDXNetSeparator 초기화 - 디바이스: {self.device}")
        logger.info("audio-separator 라이브러리 사용 (공식 UVR 구현)")

        Config.create_directories()
        self._discover_models()

    def _discover_models(self):
        """다운로드된 모델 검색"""
        model_dir = Config.MODEL_FOLDER

        if not model_dir.exists():
            logger.warning(f"모델 폴더가 없습니다: {model_dir}")
            return

        downloaded_count = 0
        for model_name, model_info in Config.MDX_MODELS.items():
            model_path = Config.get_model_path(model_name)
            if model_path.exists():
                self.model_configs[model_name] = model_info
                downloaded_count += 1

        logger.info(f"MDX-Net 모델 검색 완료: {downloaded_count}/{len(Config.MDX_MODELS)}개")

    def get_available_models(self):
        """사용 가능한 모델 목록 반환"""
        return list(self.model_configs.keys())

    def get_model_info(self, model_name: str):
        """모델 정보 반환"""
        return self.model_configs.get(model_name, None)

    def separate(
        self,
        audio_path: str,
        output_dir: str,
        job_id: str,
        model_name: str = None,
        progress_callback: Optional[Callable[[float, str], None]] = None
    ) -> SeparationResult:
        """
        오디오 파일 분리 (audio-separator 사용)

        Args:
            audio_path: 입력 오디오 파일 경로
            output_dir: 출력 디렉토리
            job_id: 작업 ID
            model_name: 사용할 모델 이름 (None이면 기본 모델)
            progress_callback: 진행률 콜백 함수

        Returns:
            SeparationResult
        """
        import time
        start_time = time.time()

        # 모델 선택
        if model_name is None:
            model_name = Config.DEFAULT_MODEL

        if model_name not in self.model_configs:
            raise ValueError(f"알 수 없는 모델: {model_name}")

        logger.info(f"음원 분리 시작: {audio_path}")
        logger.info(f"사용 모델: {model_name}")
        logger.info("audio-separator 라이브러리 사용")

        # 진행률 업데이트
        if progress_callback:
            progress_callback(5, f"모델 로딩 중: {model_name}")

        # 모델 파일 경로
        model_path = Config.get_model_path(model_name)
        if not model_path.exists():
            raise FileNotFoundError(
                f"모델 파일을 찾을 수 없습니다: {model_path}\n"
                f"다음 명령어로 모델을 다운로드하세요:\n"
                f"  python download_models.py {model_name}"
            )

        # 출력 디렉토리 생성
        output_dir_path = Path(output_dir)
        output_dir_path.mkdir(parents=True, exist_ok=True)

        if progress_callback:
            progress_callback(10, "Separator 초기화 중...")

        try:
            # 모델별 최적 파라미터 가져오기 (config.py에서 로드)
            model_info = self.model_configs[model_name]
            mdx_params = model_info.get('mdx_params', {
                'segment_size': 4096,  # 극한 품질 기본값
                'overlap': 0.9,        # 90% 오버랩
                'hop_length': 1024     # 고정값
            })

            # audio-separator Separator 생성
            # 공식 문서: https://github.com/nomadkaraoke/python-audio-separator
            # config.py의 모델별 최적 파라미터 사용
            # ONNX Runtime이 자동으로 GPU를 감지하여 사용합니다
            separator = Separator(
                log_level=logging.INFO,
                model_file_dir=str(Config.MODEL_FOLDER),
                output_dir=str(output_dir_path),
                output_format='WAV',
                normalization_threshold=0.95,  # 다이나믹 레인지 보존
                output_single_stem=None,
                invert_using_spec=True,        # 스펙트럼 반전 활성화
                sample_rate=48000,             # 고주파 보존
                mdx_params={
                    'hop_length': mdx_params.get('hop_length', 1024),
                    'segment_size': mdx_params.get('segment_size', 4096),
                    'overlap': mdx_params.get('overlap', 0.9),
                    'batch_size': 1,
                    'enable_denoise': False    # 원본 보존
                }
            )

            logger.info(f"[Separator 설정] {model_name} - config.py 파라미터 사용")
            logger.info(f"  - 디바이스: {self.device} (GPU 자동 감지)")
            logger.info(f"  - hop_length: {mdx_params.get('hop_length', 1024)}")
            logger.info(f"  - segment_size: {mdx_params.get('segment_size', 4096)}")
            logger.info(f"  - overlap: {mdx_params.get('overlap', 0.9)}")
            logger.info(f"  - normalization_threshold: 0.95")
            logger.info(f"  - sample_rate: 48000")
            logger.info(f"  - invert_using_spec: True")

            if progress_callback:
                progress_callback(20, "모델 로드 중...")

            # 모델 로드 - 로컬 ONNX 파일 사용
            # audio-separator는 model_file_dir에서 .onnx 파일을 자동으로 찾음
            logger.info(f"모델 로드: {model_path.name} (경로: {model_path})")
            separator.load_model(model_filename=model_path.name)
            logger.info(f"[완료] 모델 로드 성공: {model_path.name}")

            if progress_callback:
                progress_callback(30, "음원 분리 시작...")

            # tqdm 진행률 캡처 설정
            tqdm_capture = TqdmCapture(progress_callback)
            original_stderr = sys.stderr

            try:
                # stderr를 캡처하여 tqdm 진행률 가져오기
                sys.stderr = tqdm_capture

                # 음원 분리 실행
                logger.info(f"audio-separator로 음원 분리 실행 중... (입력: {audio_path})")
                output_files = separator.separate(audio_path)

                logger.info(f"separator.separate() 반환값: {output_files}")
                logger.info(f"반환값 타입: {type(output_files)}")

            finally:
                # stderr 복원
                sys.stderr = original_stderr

            if progress_callback:
                progress_callback(90, "결과 파일 정리 중...")

            # output_files 처리
            # audio-separator는 분리된 파일의 이름을 리스트로 반환 (경로 포함 여부 확인 필요)
            if not output_files or len(output_files) < 2:
                # 반환값이 없으면 출력 디렉토리에서 직접 찾기
                logger.warning(f"separator.separate()가 파일 경로를 반환하지 않음. 디렉토리에서 직접 검색...")
                all_wav_files = list(output_dir_path.glob("*.wav"))
                logger.info(f"출력 디렉토리의 WAV 파일: {[f.name for f in all_wav_files]}")
            else:
                # 반환된 파일 경로 처리
                # audio-separator가 파일 이름만 반환하는 경우 output_dir와 결합
                all_wav_files = []
                for f in output_files:
                    file_path = Path(f)
                    # 절대 경로가 아니면 output_dir와 결합
                    if not file_path.is_absolute():
                        file_path = output_dir_path / f
                    all_wav_files.append(file_path)

                logger.info(f"반환된 파일 (전체 경로): {[str(f) for f in all_wav_files]}")
                logger.info(f"파일 존재 확인: {[f.exists() for f in all_wav_files]}")

            # 파일 식별
            model_info = self.model_configs[model_name]
            stem_names = model_info['stems']

            vocals_path = None
            instruments_path = None

            for wav_file in all_wav_files:
                # Path 객체가 실제로 존재하는지 확인
                if not wav_file.exists():
                    logger.warning(f"파일이 존재하지 않음: {wav_file}")
                    continue

                file_name = wav_file.name
                file_name_lower = file_name.lower()
                logger.info(f"파일 검사: {file_name}")

                # Instrumental을 먼저 체크 (instrumental에 vocal이 포함되어 있어서)
                instrument_keywords = [
                    '(instrumental)', '(instrument)',
                    '_instrumental_', '_instrument_',
                    'instrumental', 'accompaniment',
                    'no_vocal', 'no_vocals', 'no-vocal'
                ]
                if any(keyword in file_name_lower for keyword in instrument_keywords):
                    instruments_path = wav_file
                    logger.info(f"  -> 악기 파일로 식별")
                    continue

                # Vocals/Voice 관련 키워드
                vocal_keywords = [
                    '(vocals)', '(vocal)',
                    '_vocals_', '_vocal_',
                    'vocals', 'vocal', 'voice'
                ]
                if any(keyword in file_name_lower for keyword in vocal_keywords):
                    vocals_path = wav_file
                    logger.info(f"  -> 보컬 파일로 식별")
                    continue

            # 찾지 못한 경우 에러
            if not vocals_path or not instruments_path:
                error_msg = f"분리된 파일을 찾을 수 없습니다.\n"
                error_msg += f"출력 디렉토리: {output_dir_path}\n"
                error_msg += f"찾은 파일: {[f.name for f in all_wav_files]}\n"
                error_msg += f"보컬 파일: {vocals_path}\n"
                error_msg += f"악기 파일: {instruments_path}"
                logger.error(error_msg)
                raise FileNotFoundError(error_msg)

            # 파일 이름을 표준화 (vocals.wav, instruments.wav)
            final_vocals_path = output_dir_path / f"{stem_names[0]}.wav"
            final_instruments_path = output_dir_path / f"{stem_names[1]}.wav"

            logger.info(f"파일 이름 표준화:")
            logger.info(f"  원본 보컬: {vocals_path} (존재: {vocals_path.exists()})")
            logger.info(f"  목표 보컬: {final_vocals_path}")
            logger.info(f"  원본 악기: {instruments_path} (존재: {instruments_path.exists()})")
            logger.info(f"  목표 악기: {final_instruments_path}")

            # Rename (문자열 경로 비교로 변경)
            vocals_path_str = str(vocals_path.resolve())
            final_vocals_path_str = str(final_vocals_path.resolve())

            if vocals_path_str != final_vocals_path_str:
                if not vocals_path.exists():
                    raise FileNotFoundError(f"보컬 파일이 존재하지 않음: {vocals_path}")
                if final_vocals_path.exists():
                    logger.info(f"기존 파일 삭제: {final_vocals_path}")
                    final_vocals_path.unlink()
                logger.info(f"보컬 파일 rename: {vocals_path.name} -> {final_vocals_path.name}")
                vocals_path.rename(final_vocals_path)
            else:
                logger.info(f"보컬 파일 이미 올바른 이름: {vocals_path.name}")

            instruments_path_str = str(instruments_path.resolve())
            final_instruments_path_str = str(final_instruments_path.resolve())

            if instruments_path_str != final_instruments_path_str:
                if not instruments_path.exists():
                    raise FileNotFoundError(f"악기 파일이 존재하지 않음: {instruments_path}")
                if final_instruments_path.exists():
                    logger.info(f"기존 파일 삭제: {final_instruments_path}")
                    final_instruments_path.unlink()
                logger.info(f"악기 파일 rename: {instruments_path.name} -> {final_instruments_path.name}")
                instruments_path.rename(final_instruments_path)
            else:
                logger.info(f"악기 파일 이미 올바른 이름: {instruments_path.name}")

            logger.info(f"[완료] 분리 완료: {final_vocals_path.name}, {final_instruments_path.name}")

            duration = time.time() - start_time

            if progress_callback:
                progress_callback(100, "완료!")

            return SeparationResult(
                vocals_path=str(final_vocals_path),
                instruments_path=str(final_instruments_path),
                model_used=model_name,
                duration=duration
            )

        except Exception as e:
            logger.error(f"[실패] 음원 분리 실패: {e}", exc_info=True)
            raise

