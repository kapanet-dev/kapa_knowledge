# 변경 기록 조각

PR마다 `changes/<slug>.md` 파일을 추가한다. `<slug>`는 `[a-z0-9][a-z0-9._-]{0,79}`에 맞는 고유한 이름이다(예: `codespaces-setup`).
각 줄에는 `- `로 시작하는 Markdown 목록 항목 하나만 쓴다. 예: `- Codespaces에서 저장소 검사를 실행하는 방법을 추가했다.`

CI는 조각 형식을 검사한다. 릴리스 담당자가 [변경 기록 수집 명령](../rules/knowledge-update-maintenance/SKILL.md#변경-기록-수집)을 실행하면 조각의 항목이 `CHANGELOG.md`의 `## [Unreleased]` 목록 끝에 추가되고 수집된 파일은 삭제된다.
