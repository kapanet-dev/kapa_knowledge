# 수집 당시 조문 대조

수집 이력은 현재 쟁점, 본문 인용, 관계 또는 판례의 적용판본 근거로 사용할 수 없다. 검증기는 수집 후보 파일의 전체 바이트와 사건별 found_via 배열만 대조한다. 당시 고정 색인에 정확한 조문 키가 있어야 한다.

1. 수집 자료가 처음 들어온 Knowledge 커밋의 deps.lock에서 Skills 저장소, commit, vendor.commit 및 docs/law-index.json 해시를 확인한다. 두 커밋이 같아야 한다.
2. 그 Knowledge 커밋의 vendor/kapa_skills/docs/law-index.json 원본을 catalogs/history 아래 SHA-256 파일명으로 보관한다. 새로 받은 현행 색인으로 덮어쓰지 않는다.
3. collections.json에 수집 커밋, 당시 저장소와 고정 커밋, 색인 해시, 정확한 article, 후보 파일 경로와 SHA-256, 원래 사건 ID별 found_via 배열을 기록한다. 최초 커밋과 현행 수집 기록이 같은지 확인한다.
4. 검토한 대장의 SHA-256을 tools/collection_history.py에 반영하고 tools/test_collection_history.py와 tools/validate.py를 실행한다. 과거 색인에 키가 없으면 추가하지 않는다.

첫 대장의 출처는 Knowledge 90fb7828fa4f3c5b1998fe959e8d1c004558a1bd에 보관한 pacappkor/kapa_skills 536356823d43e867d426ba5eb5c6407ca64199cd의 고정 색인이다.
