# Rendezvous 접이식 벤치 (Blender)

크기: 3086(W) x 900(H) x 350(D) mm — 원안(3500)에서 우측 날씨 디스플레이를 빼고 그만큼 프레임을 줄임.
스틸 외곽 프레임 + 플라스틱 접이식 좌판 11개 + 힌지 브라켓, 좌판 양쪽 옆면 LED 라인(좌판과 함께 접힘).
백패널은 좌판 영역에만 있고 좌판 아래는 외곽 프레임(다리)만 남김. 주변 환경은 바닥·조명·카메라만 포함.

- `rendezvous_bench.py` : 모델을 생성하는 스크립트 (Blender 4.x / 5.x)
- `rendezvous_bench.blend` : 생성된 결과 파일
- `preview.png`, `preview_right_end.png` : Cycles 렌더 미리보기

## 실행
Blender > Scripting 탭에서 `rendezvous_bench.py` 열고 **Run Script**, 또는

```bash
blender -b -P rendezvous_bench.py -- --save bench.blend --render preview.png
```

## 좌판 접기/펴기
`Hinge_01` ~ `Hinge_11` 엠프티의 X 회전: `0°` = 펼침, `-90°` = 접힘.
스크립트 상단의 `WIDTH`, `SEAT_STATES`, `SEAT_H`, `N_SEATS` 등으로 치수 조정 가능.
