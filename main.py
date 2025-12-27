"""
MDX-Net 다중 모델 음원 분리 API 서버
"""

from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from flask_socketio import SocketIO, emit
import os
import threading
import time
import psutil
import zipfile
import logging
import sys
from datetime import datetime
from pathlib import Path
from werkzeug.utils import secure_filename
from typing import Dict
import torch

from utils.audio_processor import MDXNetSeparator
from utils.file_manager import FileManager
from config import Config

# Flask 앱 설정
app = Flask(__name__)
app.config['SECRET_KEY'] = Config.SECRET_KEY
CORS(app, origins=Config.CORS_ORIGINS)
socketio = SocketIO(app, cors_allowed_origins="*")

# 로깅 설정
Config.create_directories()
logging.basicConfig(
    level=logging.INFO,
    handlers=[
        logging.FileHandler(Config.LOG_FOLDER / 'server.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ],
    format=Config.LOG_FORMAT
)
logger = logging.getLogger(__name__)

# 전역 변수
jobs: Dict[str, Dict] = {}
separator = MDXNetSeparator(device='auto')
file_manager = FileManager()



# ======================================
# API 엔드포인트
# ======================================

@app.route('/health', methods=['GET'])
def health_check():
    """서버 상태 확인"""
    active_jobs = len([j for j in jobs.values() if j.get('status') == 'processing'])
    available_models = separator.get_available_models()

    return jsonify({
        'status': 'healthy',
        'active_jobs': active_jobs,
        'max_concurrent': Config.MAX_CONCURRENT_JOBS,
        'memory_usage': f"{psutil.virtual_memory().percent}%",
        'gpu_enabled': torch.cuda.is_available(),
        'device': 'cuda' if torch.cuda.is_available() else 'cpu',
        'models_available': len(available_models),
        'models_list': available_models,
        'disk_space': f"{psutil.disk_usage('/').free / (1024**3):.1f}GB",
        'storage': file_manager.get_storage_info(),
        'uptime': time.time() - app.start_time if hasattr(app, 'start_time') else 0,
        'message': 'MDX-Net 다중 모델 서버가 정상 동작 중입니다'
    }), 200


@app.route('/models', methods=['GET'])
def list_models():
    """사용 가능한 모델 목록 조회"""
    category = request.args.get('category', None)
    recommended_only = request.args.get('recommended', 'false').lower() == 'true'

    if recommended_only:
        models = Config.get_recommended_models()
    elif category:
        models = Config.get_models_by_category(category)
    else:
        models = Config.MDX_MODELS

    # 다운로드 상태 추가
    available_models = separator.get_available_models()

    model_list = []
    for name, info in models.items():
        model_data = {
            'name': name,
            'description': info['description'],
            'category': info['category'],
            'quality': info['quality'],
            'stems': info['stems'],
            'size_mb': info['size_mb'],
            'recommended': info.get('recommended', False),
            'downloaded': name in available_models
        }
        model_list.append(model_data)

    return jsonify({
        'models': model_list,
        'total': len(model_list),
        'downloaded': len(available_models),
        'categories': list(set(m['category'] for m in model_list))
    }), 200


@app.route('/models/<model_name>', methods=['GET'])
def get_model_info(model_name: str):
    """특정 모델 정보 조회"""
    if model_name not in Config.MDX_MODELS:
        return jsonify({'error': f'알 수 없는 모델: {model_name}'}), 404

    model_info = Config.MDX_MODELS[model_name]
    model_path = Config.get_model_path(model_name)

    return jsonify({
        'name': model_name,
        'description': model_info['description'],
        'category': model_info['category'],
        'quality': model_info['quality'],
        'stems': model_info['stems'],
        'size_mb': model_info['size_mb'],
        'recommended': model_info.get('recommended', False),
        'downloaded': model_path.exists(),
        'path': str(model_path) if model_path.exists() else None
    }), 200


@app.route('/separate', methods=['POST'])
def separate_audio():
    """음원 분리 요청"""
    # 파일 확인
    if 'file' not in request.files:
        return jsonify({'error': '파일이 제공되지 않았습니다'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': '파일 이름이 비어있습니다'}), 400

    # 모델 선택 (선택 사항)
    model_name = request.form.get('model', Config.DEFAULT_MODEL)

    # 모델 유효성 검사
    if model_name not in separator.get_available_models():
        available = separator.get_available_models()
        return jsonify({
            'error': f'사용 불가능한 모델: {model_name}',
            'available_models': available,
            'hint': f'모델을 다운로드하세요: python download_models.py {model_name}'
        }), 400

    # Job ID 생성 (간소화)
    job_id = request.form.get('jobId', f"job-{int(time.time())}-{hash(file.filename) % 10000:04d}")

    # 동시 작업 수 체크
    active_jobs = len([j for j in jobs.values() if j.get('status') == 'processing'])
    if active_jobs >= Config.MAX_CONCURRENT_JOBS:
        return jsonify({
            'error': '최대 동시 작업 수 초과',
            'active_jobs': active_jobs,
            'max_concurrent': Config.MAX_CONCURRENT_JOBS
        }), 429

    # 파일 저장
    filename = secure_filename(file.filename)
    upload_path = Config.UPLOAD_FOLDER / f"{job_id}_{filename}"
    file.save(upload_path)

    logger.info(f"파일 업로드 완료: {upload_path}")

    # Job 생성
    jobs[job_id] = {
        'job_id': job_id,
        'status': 'pending',
        'progress': 0,
        'message': '대기 중...',
        'model_name': model_name,
        'file_path': str(upload_path),
        'created_at': time.time()
    }

    # 백그라운드 처리 시작
    threading.Thread(
        target=process_separation_job,
        args=(job_id, str(upload_path), model_name),
        daemon=True
    ).start()

    model_info = Config.MDX_MODELS[model_name]

    return jsonify({
        'job_id': job_id,
        'status': 'pending',
        'message': '작업이 시작되었습니다',
        'model': {
            'name': model_name,
            'description': model_info['description'],
            'category': model_info['category']
        }
    }), 202


@app.route('/status', methods=['GET'])
def get_status():
    """작업 상태 조회"""
    job_id = request.args.get('jobId')

    if not job_id:
        return jsonify({'error': 'jobId가 필요합니다'}), 400

    if job_id not in jobs:
        return jsonify({'error': '작업을 찾을 수 없습니다'}), 404

    return jsonify(jobs[job_id]), 200


@app.route('/download', methods=['GET'])
def download_zip():
    """전체 ZIP 다운로드"""
    job_id = request.args.get('jobId')

    if not job_id or job_id not in jobs:
        return jsonify({'error': '작업을 찾을 수 없습니다'}), 404

    job = jobs[job_id]

    if job['status'] != 'completed':
        return jsonify({'error': '작업이 완료되지 않았습니다'}), 400

    zip_path = job.get('zip_path')
    if not zip_path or not os.path.exists(zip_path):
        return jsonify({'error': 'ZIP 파일을 찾을 수 없습니다'}), 404

    return send_file(
        zip_path,
        as_attachment=True,
        download_name=f"{job_id}.zip"
    )


@app.route('/download/vocals', methods=['GET'])
def download_vocals():
    """보컬 트랙 다운로드"""
    job_id = request.args.get('jobId')

    if not job_id or job_id not in jobs:
        return jsonify({'error': '작업을 찾을 수 없습니다'}), 404

    job = jobs[job_id]
    vocals_path = job.get('vocals_path')

    if not vocals_path or not os.path.exists(vocals_path):
        return jsonify({'error': '보컬 파일을 찾을 수 없습니다'}), 404

    return send_file(vocals_path, as_attachment=True)


@app.route('/download/instruments', methods=['GET'])
def download_instruments():
    """악기 트랙 다운로드"""
    job_id = request.args.get('jobId')

    if not job_id or job_id not in jobs:
        return jsonify({'error': '작업을 찾을 수 없습니다'}), 404

    job = jobs[job_id]
    instruments_path = job.get('instruments_path')

    if not instruments_path or not os.path.exists(instruments_path):
        return jsonify({'error': '악기 파일을 찾을 수 없습니다'}), 404

    return send_file(instruments_path, as_attachment=True)


# ======================================
# 백그라운드 처리
# ======================================

def process_separation_job(job_id: str, audio_path: str, model_name: str):
    """음원 분리 작업 처리"""
    try:
        logger.info(f"작업 시작: {job_id} (모델: {model_name})")

        jobs[job_id]['status'] = 'processing'
        jobs[job_id]['progress'] = 0
        jobs[job_id]['message'] = '처리 시작...'

        # 진행률 콜백
        def update_progress(progress: float, message: str):
            jobs[job_id]['progress'] = int(progress)
            jobs[job_id]['message'] = message
            jobs[job_id]['last_update'] = datetime.now().isoformat()

            # 웹소켓으로 실시간 진행률 전송
            socketio.emit('progress', {
                'job_id': job_id,
                'progress': int(progress),
                'message': message,
                'timestamp': datetime.now().isoformat(),
                'model': model_name,
                'status': 'processing'
            })

            # 로그에도 기록
            logger.info(f"Job {job_id}: {progress}% - {message}")

        # 출력 디렉토리
        output_dir = Config.OUTPUT_FOLDER / job_id
        output_dir.mkdir(parents=True, exist_ok=True)

        # 음원 분리 실행
        result = separator.separate(
            audio_path=audio_path,
            output_dir=str(output_dir),
            job_id=job_id,
            model_name=model_name,
            progress_callback=update_progress
        )

        # ZIP 생성
        zip_path = output_dir / f"{job_id}.zip"
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            zipf.write(result.vocals_path, Path(result.vocals_path).name)
            zipf.write(result.instruments_path, Path(result.instruments_path).name)

        # Job 완료
        jobs[job_id].update({
            'status': 'completed',
            'progress': 100,
            'message': '완료!',
            'vocals_path': result.vocals_path,
            'instruments_path': result.instruments_path,
            'zip_path': str(zip_path),
            'completed_at': time.time(),
            'duration': result.duration
        })

        logger.info(f"[완료] 작업 완료: {job_id} (소요 시간: {result.duration:.1f}초)")

        socketio.emit('completed', {
            'job_id': job_id,
            'vocals_path': result.vocals_path,
            'instruments_path': result.instruments_path
        })

    except Exception as e:
        logger.error(f"[실패] 작업 실패: {job_id} - {e}", exc_info=True)

        jobs[job_id].update({
            'status': 'error',
            'progress': 0,
            'message': f'오류 발생: {str(e)}',
            'error_details': str(e)
        })

        socketio.emit('error', {
            'job_id': job_id,
            'error': str(e)
        })


# ======================================
# 웹소켓 이벤트 핸들러
# ======================================

@socketio.on('connect')
def handle_connect():
    """클라이언트 연결"""
    logger.info(f"클라이언트 연결됨: {request.sid}")
    emit('connected', {'status': 'connected', 'sid': request.sid})

@socketio.on('disconnect')
def handle_disconnect():
    """클라이언트 연결 해제"""
    logger.info(f"클라이언트 연결 해제됨: {request.sid}")

@socketio.on('subscribe_progress')
def handle_subscribe_progress(data):
    """진행률 구독"""
    job_id = data.get('job_id')
    if job_id and job_id in jobs:
        job = jobs[job_id]
        emit('progress', {
            'job_id': job_id,
            'progress': job.get('progress', 0),
            'message': job.get('message', '대기 중...'),
            'timestamp': datetime.now().isoformat(),
            'status': job.get('status', 'pending')
        })
        logger.info(f"진행률 구독: {job_id} (클라이언트: {request.sid})")
    else:
        emit('error', {'message': f'작업을 찾을 수 없습니다: {job_id}'})


# ======================================
# 서버 시작
# ======================================

if __name__ == '__main__':
    app.start_time = time.time()

    print("\n" + "=" * 80)
    print("MDX-Net Multi-Model Audio Separation API Server")
    print("=" * 80)
    print(f"[Models] Available: {len(separator.get_available_models())} models")
    print(f"   {', '.join(separator.get_available_models()[:3])}...")
    print(f"\n[API Endpoints]:")
    print(f"  GET  /health                    - Server status")
    print(f"  GET  /models                    - Model list")
    print(f"  GET  /models/<name>             - Model details")
    print(f"  POST /separate                  - Audio separation (select model)")
    print(f"  GET  /status?jobId=xxx          - Job status")
    print(f"  GET  /download?jobId=xxx        - Download ZIP")
    print(f"  GET  /download/vocals?jobId=xxx - Download vocals")
    print(f"  GET  /download/instruments?jobId=xxx - Download instruments")
    print("=" * 80)
    print(f"[Server] http://localhost:{Config.PORT}")
    print(f"[WebSocket] Real-time progress updates")
    print(f"[Info] Download models: python download_models.py --recommended")
    print("=" * 80 + "\n")

    socketio.run(
        app,
        host=Config.HOST,
        port=Config.PORT,
        debug=Config.DEBUG,
        allow_unsafe_werkzeug=True
    )

