# Python 전체 검사

저장소 루트에서 Python 3.12와 Bash를 사용한다. 가상환경은 저장소 밖에 둔다.
다음 명령은 CI와 같은 버전을 사용하며 파일을 수정하지 않는다.

```bash
python -I -B -m pip --isolated install --no-cache-dir --no-deps ruff==0.14.10
bash .github/ci/ruff.sh
```

Git 인덱스에서 모든 하위 경로의 `*.py`와 `*.pyi`를 매번 찾는다.
새 파일은 먼저 스테이징한다. 변경 이력이나 무시 규칙으로 범위를 좁히지 않는다.
`sources/`는 생성된 원문 자료이고 `vendor/`는 외부 판본과 해시로 고정한 자료라 제외한다.
두 경로에는 도입 시점에 추적 Python 파일이 없다. 생성기와 마이그레이션 도구, 테스트, CI 자체는 검사한다.
원문과 동결 자료는 포맷하지 않는다. 기존 검증기가 판본과 무결성을 확인한다.

두 검사 모두 `--isolated --target-version py312 --no-cache`를 사용한다.
개별 파일을 수정할 때는 같은 옵션으로 `ruff format`을 실행하고 변경 내용을 검토한다.
