# MDX-Net 다중 모델 음원 분리 API 서버

고품질 AI 기반 음원 분리 서버입니다. 여러 MDX-Net 모델을 지원하며 실시간 진행률 모니터링을 제공합니다.

## 주요 기능

- **다중 모델 지원**: UVR-MDX-NET 고품질 모델들
- **실시간 진행률**: WebSocket을 통한 실시간 모니터링  
- **GPU 가속**: CUDA 자동 감지 및 최적화
- **REST API**: 완전한 RESTful API 인터페이스

## 시스템 요구사항

- Python 3.8+
- NVIDIA GPU (권장, CPU 지원)
- 8GB+ RAM
- 충분한 디스크 공간

## 설치

```bash
# 저장소 클론
git clone <repository-url>
cd ai_sound_track_2_pyy

# 가상환경 생성
python -m venv .venv
.venv\Scripts\activate  # Windows

# 의존성 설치
pip install -r requirements.txt

# 모델 다운로드
python download_models.py --recommended
```

## 사용법

```bash
# 서버 시작
python main.py
```

서버가 http://localhost:5000 에서 실행됩니다.

## API 엔드포인트

| 메소드 | 엔드포인트 | 설명 |
|--------|-----------|------|
| GET | `/health` | 서버 상태 확인 |
| GET | `/models` | 사용 가능한 모델 목록 |
| POST | `/separate` | 음원 분리 요청 |
| GET | `/status?jobId=xxx` | 작업 상태 조회 |
| GET | `/download/vocals?jobId=xxx` | 보컬 파일 다운로드 |
| GET | `/download/instruments?jobId=xxx` | 악기 파일 다운로드 |

## WebSocket

실시간 진행률 모니터링을 위한 WebSocket 이벤트:

```javascript
// 연결
socket.on('connected', (data) => console.log('Connected:', data))

// 진행률 구독
socket.emit('subscribe_progress', { job_id: 'your-job-id' })

// 실시간 진행률 수신
socket.on('progress', (data) => {
  console.log(`${data.progress}% - ${data.message}`)
})
```

## 지원 모델

- **UVR-MDX-NET-Inst_HQ_5**: 최고 품질 악기 분리
- **UVR-MDX-NET-Voc_FT**: 파인튜닝된 보컬 분리
- **Kim_Vocal_2**: Kim 보컬 분리 v2
- **Reverb_HQ_By_FoxJoy**: 고품질 리버브 제거

## 라이선스

MIT License
