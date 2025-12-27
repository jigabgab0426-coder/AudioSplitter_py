"""
파일 관리 유틸리티
업로드/출력 파일 자동 정리
"""
import os
import time
import threading
import logging
from pathlib import Path
from datetime import datetime, timedelta
from config import Config

logger = logging.getLogger(__name__)


class FileManager:
    """파일 생명주기 관리"""

    def __init__(self):
        self.cleanup_thread = None
        self.running = False
        Config.create_directories()

        logger.info(f"FileManager 초기화 - 정리 간격: {Config.CLEANUP_INTERVAL}초, 보존 시간: {Config.FILE_RETENTION_HOURS}시간")

        # 자동 정리 시작
        self.start_cleanup_thread()

    def start_cleanup_thread(self):
        """자동 정리 스레드 시작"""
        if self.cleanup_thread and self.cleanup_thread.is_alive():
            logger.warning("정리 스레드가 이미 실행 중입니다")
            return

        self.running = True
        self.cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)
        self.cleanup_thread.start()
        logger.info("파일 정리 스레드 시작됨")

    def stop_cleanup_thread(self):
        """정리 스레드 중지"""
        self.running = False
        if self.cleanup_thread:
            self.cleanup_thread.join(timeout=5)
        logger.info("파일 정리 스레드 중지됨")

    def _cleanup_loop(self):
        """정리 루프"""
        while self.running:
            try:
                self.cleanup_old_files()
            except Exception as e:
                logger.error(f"파일 정리 중 오류: {e}")

            # 다음 정리까지 대기
            time.sleep(Config.CLEANUP_INTERVAL)

    def cleanup_old_files(self):
        """오래된 파일 삭제"""
        current_time = time.time()
        retention_seconds = Config.FILE_RETENTION_HOURS * 3600

        deleted_count = 0

        # uploads 폴더 정리
        for folder in [Config.UPLOAD_FOLDER, Config.OUTPUT_FOLDER]:
            if not folder.exists():
                continue

            for item in folder.iterdir():
                try:
                    # 파일 생성 시간 확인
                    file_age = current_time - item.stat().st_mtime

                    if file_age > retention_seconds:
                        if item.is_file():
                            item.unlink()
                            deleted_count += 1
                        elif item.is_dir():
                            import shutil
                            shutil.rmtree(item)
                            deleted_count += 1

                        logger.info(f"오래된 파일 삭제: {item.name} (나이: {file_age/3600:.1f}시간)")

                except Exception as e:
                    logger.error(f"파일 삭제 실패 {item}: {e}")

        if deleted_count > 0:
            logger.info(f"파일 정리 완료: {deleted_count}개 삭제됨")

    def get_storage_info(self):
        """저장소 정보 반환"""
        def get_dir_size(path: Path) -> int:
            """디렉토리 크기 계산"""
            if not path.exists():
                return 0

            total = 0
            for item in path.rglob('*'):
                if item.is_file():
                    total += item.stat().st_size
            return total

        return {
            'uploads_size_mb': get_dir_size(Config.UPLOAD_FOLDER) / (1024 * 1024),
            'outputs_size_mb': get_dir_size(Config.OUTPUT_FOLDER) / (1024 * 1024),
            'uploads_count': len(list(Config.UPLOAD_FOLDER.glob('*'))) if Config.UPLOAD_FOLDER.exists() else 0,
            'outputs_count': len(list(Config.OUTPUT_FOLDER.glob('*'))) if Config.OUTPUT_FOLDER.exists() else 0,
        }

