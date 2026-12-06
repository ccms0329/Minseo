# Rendezvous 접이식 벤치 (Blender)

설계 기준: 3500(W) x 900(H) x 350(D) mm, 스틸 프레임 + 플라스틱 접이식 좌판 + 힌지 브라켓, LED 라인, 날씨 디스플레이.

- `rendezvous_bench.py` : 모델을 생성하는 스크립트 (Blender 4.x / 5.x)
- `rendezvous_bench.blend` : 생성된 결과 파일
- `preview.png`, `preview_display.png` : Cycles 렌더 미리보기

## 실행
Blender > Scripting 탭에서 `rendezvous_bench.py` 열고 **Run Script**, 또는

```bash
blender -b -P rendezvous_bench.py -- --save bench.blend --render preview.png
```

## 좌판 접기/펴기
`Hinge_01` ~ `Hinge_11` 엠프티의 X 회전: `0°` = 펼침, `-90°` = 접힘.
스크립트 상단의 `SEAT_STATES`, `SEAT_H`, `N_SEATS`, `DISPLAY_BAY` 등으로 치수 조정 가능.
