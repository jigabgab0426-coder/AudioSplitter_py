"""
MDX-Net 모델 다운로드 스크립트
사용자가 선택한 모델들을 자동으로 다운로드
"""
import requests
import os
from pathlib import Path
from tqdm import tqdm
from config import Config

def download_file(url: str, filepath: Path, description: str = ""):
    """
    파일 다운로드 (진행률 표시)
    """
    print(f"\n📥 다운로드 시작: {description}")
    print(f"   URL: {url}")
    print(f"   저장 위치: {filepath}")

    try:
        response = requests.get(url, stream=True, timeout=30)
        response.raise_for_status()

        total_size = int(response.headers.get('content-length', 0))

        filepath.parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, 'wb') as f, tqdm(
            desc=f"   진행률",
            total=total_size,
            unit='B',
            unit_scale=True,
            unit_divisor=1024,
        ) as pbar:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    pbar.update(len(chunk))

        print(f"✅ 다운로드 완료: {filepath.name} ({total_size / (1024*1024):.2f} MB)")
        return True

    except requests.exceptions.RequestException as e:
        print(f"❌ 다운로드 실패: {e}")
        if filepath.exists():
            filepath.unlink()
        return False

def download_models(model_names: list = None, download_all: bool = False, download_recommended: bool = False):
    """
    MDX-Net 모델 다운로드

    Args:
        model_names: 다운로드할 모델 이름 리스트
        download_all: 모든 모델 다운로드
        download_recommended: 추천 모델만 다운로드
    """
    print("=" * 80)
    print("🎵 MDX-Net 모델 다운로드 시스템")
    print("=" * 80)

    # 디렉토리 생성
    Config.create_directories()

    # 다운로드할 모델 선택
    if download_all:
        models_to_download = Config.MDX_MODELS
        print("\n📦 모드: 전체 모델 다운로드")
    elif download_recommended:
        models_to_download = Config.get_recommended_models()
        print("\n⭐ 모드: 추천 모델만 다운로드")
    elif model_names:
        models_to_download = {
            name: Config.MDX_MODELS[name]
            for name in model_names
            if name in Config.MDX_MODELS
        }
        print(f"\n🎯 모드: 선택 모델 다운로드 ({len(models_to_download)}개)")
    else:
        print("\n❌ 다운로드할 모델을 지정해주세요.")
        print("   예시: python download_models.py --recommended")
        return

    # 다운로드 정보 표시
    total_size = sum(info['size_mb'] for info in models_to_download.values())
    print(f"\n📊 다운로드 정보:")
    print(f"   모델 개수: {len(models_to_download)}개")
    print(f"   총 용량: {total_size:.1f} MB")
    print(f"   저장 위치: {Config.MODEL_FOLDER}")
    print("\n다운로드할 모델:")
    for i, (name, info) in enumerate(models_to_download.items(), 1):
        status = "⭐" if info.get('recommended') else "  "
        print(f"   {status} {i}. {name}")
        print(f"      - {info['description']} ({info['size_mb']} MB)")
        print(f"      - 카테고리: {info['category']}, 품질: {info['quality']}")

    # 사용자 확인
    print(f"\n⚠️  총 {total_size:.1f} MB를 다운로드합니다.")
    response = input("계속하시겠습니까? (y/n): ").strip().lower()

    if response != 'y':
        print("❌ 다운로드 취소됨")
        return

    print("\n" + "=" * 80)

    # 다운로드 시작
    success_count = 0
    fail_count = 0

    for i, (model_name, model_info) in enumerate(models_to_download.items(), 1):
        print(f"\n[{i}/{len(models_to_download)}] {model_name}")

        filepath = Config.get_model_path(model_name)

        # 이미 존재하는 파일 확인
        if filepath.exists():
            print(f"   ℹ️  파일이 이미 존재합니다: {filepath.name}")
            overwrite = input("   다시 다운로드하시겠습니까? (y/n): ").strip().lower()
            if overwrite != 'y':
                print("   ⏭️  건너뜀")
                success_count += 1
                continue

        # 다운로드
        if download_file(model_info['url'], filepath, model_info['description']):
            success_count += 1
        else:
            fail_count += 1

    # 결과 출력
    print("\n" + "=" * 80)
    print("📊 다운로드 결과")
    print("=" * 80)
    print(f"✅ 성공: {success_count}/{len(models_to_download)}개")
    if fail_count > 0:
        print(f"❌ 실패: {fail_count}개")

    print(f"\n📁 모델 저장 위치: {Config.MODEL_FOLDER}")
    print("\n🚀 다운로드가 완료되었습니다!")
    print("   이제 서버를 실행할 수 있습니다:")
    print("   python main.py")

def list_available_models():
    """다운로드 가능한 모델 목록 출력"""
    print("=" * 80)
    print("📚 다운로드 가능한 MDX-Net 모델")
    print("=" * 80)

    categories = {}
    for name, info in Config.MDX_MODELS.items():
        category = info['category']
        if category not in categories:
            categories[category] = []
        categories[category].append((name, info))

    for category, models in categories.items():
        print(f"\n🎵 {category.upper()}")
        print("-" * 80)
        for name, info in models:
            status = "⭐ [추천]" if info.get('recommended') else ""
            print(f"  • {name} {status}")
            print(f"    {info['description']}")
            print(f"    크기: {info['size_mb']} MB | 품질: {info['quality']}")
            print(f"    출력: {', '.join(info['stems'])}")

    print("\n" + "=" * 80)
    print("💡 사용 방법:")
    print("   1. 추천 모델 다운로드: python download_models.py --recommended")
    print("   2. 전체 모델 다운로드: python download_models.py --all")
    print("   3. 특정 모델 다운로드: python download_models.py UVR-MDX-NET-Inst_HQ_5 Kim_Vocal_2")
    print("=" * 80)

if __name__ == '__main__':
    import sys

    if len(sys.argv) == 1 or '--help' in sys.argv or '-h' in sys.argv:
        list_available_models()
    elif '--list' in sys.argv or '-l' in sys.argv:
        list_available_models()
    elif '--all' in sys.argv or '-a' in sys.argv:
        download_models(download_all=True)
    elif '--recommended' in sys.argv or '-r' in sys.argv:
        download_models(download_recommended=True)
    else:
        # 명령줄 인자로 모델 이름들 전달
        model_names = [arg for arg in sys.argv[1:] if not arg.startswith('-')]
        if model_names:
            download_models(model_names=model_names)
        else:
            list_available_models()

