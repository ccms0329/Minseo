"""
Rendezvous (랑데뷰) 접이식 벤치 - Blender 모델 생성 스크립트

설계 기준
  - 크기 : 3500(W) x 900(H) x 350(D) mm
  - 소재 : Steel(프레임/백패널), Plastic(좌판), Seat hinge bracket
  - 좌판은 뒤쪽 힌지를 축으로 위로 접혀 보행 공간을 확보한다.
  - 좌판 사이 LED 라인, 우측 끝에 날씨 디스플레이(강수량/미세먼지/기온/시간)

사용법
  1) Blender > Scripting 탭에서 이 파일을 열고 Run Script
  2) 또는 터미널:  blender -b -P rendezvous_bench.py -- --save bench.blend --render preview.png

좌판 접기/펴기
  각 좌판은 'Hinge_XX' 엠프티의 자식이다. 엠프티의 X 회전을
  0° (펼침, 앉는 상태) ~ -90° (접힘) 사이로 바꾸면 된다.
  아래 SEAT_STATES 리스트로 초기 상태를 정할 수 있다.

단위: 미터 (Blender 기본). 좌표계: X=길이, Y=깊이(-Y가 정면), Z=높이
"""

import math
import sys

import bpy
from mathutils import Matrix, Vector

# ---------------------------------------------------------------------------
# 파라미터 (mm 단위로 적고 미터로 변환)
# ---------------------------------------------------------------------------
MM = 0.001

WIDTH = 3500 * MM          # 전체 길이
HEIGHT = 900 * MM          # 전체 높이
DEPTH = 350 * MM           # 전체 깊이 (좌판 펼침 기준)

FRAME_W = 60 * MM          # 프레임 각관 정면 폭
FRAME_D = 60 * MM          # 프레임 각관 깊이
CORNER_R = 140 * MM        # 프레임 모서리 라운드 반경

BACK_T = 20 * MM           # 백패널 두께
SEAT_H = 580 * MM          # 좌판 상면 높이 (펼친 상태)
SEAT_D = 290 * MM          # 좌판 깊이 (접으면 이 길이만큼 위로 올라감)
SEAT_T = 28 * MM           # 좌판 두께
LED_W = 14 * MM            # 좌판 사이 LED 라인 폭

N_SEATS = 11               # 좌판 개수
DISPLAY_BAY = 400 * MM     # 우측 디스플레이 모듈 폭 (0 이면 디스플레이 없음)

# 좌판 상태: True = 펼침(앉음), False = 접힘. 길이가 모자라면 접힘으로 처리.
SEAT_STATES = [False, False, False, False, False, False, False, True, False, False, False]

ADD_ENVIRONMENT = True     # 바닥/화단/조명/카메라 추가 여부


# ---------------------------------------------------------------------------
# 유틸
# ---------------------------------------------------------------------------
def clear_scene():
    if bpy.context.object and bpy.context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for coll in (bpy.data.meshes, bpy.data.curves, bpy.data.materials,
                 bpy.data.lights, bpy.data.cameras):
        for block in list(coll):
            if block.users == 0:
                coll.remove(block)


def get_collection(name):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
    return coll


def link(obj, coll):
    for c in obj.users_collection:
        c.objects.unlink(obj)
    coll.objects.link(obj)
    return obj


def set_input(node, names, value):
    """Principled BSDF 입력 이름이 버전마다 달라서 후보 이름 중 있는 것에 설정."""
    if isinstance(names, str):
        names = [names]
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return


def make_material(name, color, metallic=0.0, roughness=0.5,
                  emission=None, emission_strength=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    set_input(bsdf, "Base Color", (*color, 1.0))
    set_input(bsdf, "Metallic", metallic)
    set_input(bsdf, "Roughness", roughness)
    if emission is not None:
        set_input(bsdf, ["Emission Color", "Emission"], (*emission, 1.0))
        set_input(bsdf, "Emission Strength", emission_strength)
    mat.diffuse_color = (*color, 1.0)  # 뷰포트 Solid 모드 색
    return mat


def box(name, size, location, material, coll, bevel=0.0, parent=None):
    """size=(x,y,z) 미터, location=중심."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=location)
    obj = bpy.context.active_object
    obj.name = name
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel > 0:
        mod = obj.modifiers.new("Bevel", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        mod.limit_method = "ANGLE"
    obj.data.materials.append(material)
    for poly in obj.data.polygons:
        poly.use_smooth = False
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
    return link(obj, coll)


def rounded_rect_path(w, h, r, segs=10):
    """바닥에서 시작해 위로 올라가 모서리를 둥글게 돌아 내려오는 ㄇ자 경로 (XZ 평면)."""
    pts = []
    x0, x1 = -w / 2, w / 2
    pts.append((x0, 0.0))
    # 왼쪽 위 모서리
    cx, cz = x0 + r, h - r
    for i in range(segs + 1):
        a = math.pi - (math.pi / 2) * i / segs
        pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    # 오른쪽 위 모서리
    cx = x1 - r
    for i in range(segs + 1):
        a = math.pi / 2 - (math.pi / 2) * i / segs
        pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    pts.append((x1, 0.0))
    return pts


def sweep_frame(name, path_xz, y, prof_w, prof_d, material, coll):
    """ㄇ자 경로를 따라 사각 단면(prof_w x prof_d)을 스윕한 메쉬 생성."""
    # 각 점의 법선(경로 평면 내) 계산
    n = len(path_xz)
    normals = []
    for i in range(n):
        p_prev = Vector(path_xz[max(i - 1, 0)])
        p_next = Vector(path_xz[min(i + 1, n - 1)])
        t = (p_next - p_prev).normalized()
        normals.append(Vector((-t.y, t.x)))  # 경로 진행방향의 왼쪽(바깥쪽)

    hw, hd = prof_w / 2, prof_d / 2
    verts, faces = [], []
    for (px, pz), nrm in zip(path_xz, normals):
        for s_n, s_y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            off = nrm * (hw * s_n)
            verts.append((px + off.x, y + hd * s_y, pz + off.y))
    for i in range(n - 1):
        a, b = i * 4, (i + 1) * 4
        for k in range(4):
            k2 = (k + 1) % 4
            faces.append((a + k, a + k2, b + k2, b + k))
    faces.append((3, 2, 1, 0))
    last = (n - 1) * 4
    faces.append((last, last + 1, last + 2, last + 3))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    obj.data.materials.append(material)
    for poly in mesh.polygons:
        poly.use_smooth = True
    # 각관 모서리를 살짝 굴림
    bev = obj.modifiers.new("Bevel", "BEVEL")
    bev.width = 4 * MM
    bev.segments = 2
    bev.limit_method = "ANGLE"
    bev.angle_limit = math.radians(60)
    obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    return obj


def add_text(name, body, size, location, material, coll, align="CENTER", parent=None):
    curve = bpy.data.curves.new(name, "FONT")
    curve.body = body
    curve.size = size
    curve.align_x = align
    curve.align_y = "CENTER"
    curve.extrude = 0.3 * MM
    obj = bpy.data.objects.new(name, curve)
    coll.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (math.radians(90), 0, 0)  # 정면(-Y)을 향하도록
    obj.data.materials.append(material)
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------------------
# 벤치 생성
# ---------------------------------------------------------------------------
def build_bench():
    coll = get_collection("Rendezvous_Bench")

    # 재질
    m_steel = make_material("Steel_DarkGray", (0.045, 0.05, 0.055), metallic=0.85, roughness=0.35)
    m_back = make_material("Steel_BackPanel", (0.03, 0.032, 0.036), metallic=0.6, roughness=0.55)
    m_seat = make_material("Plastic_White", (0.85, 0.86, 0.87), roughness=0.3)
    m_bracket = make_material("Steel_Bracket", (0.6, 0.62, 0.64), metallic=1.0, roughness=0.25)
    m_led = make_material("LED_Warm", (1.0, 0.85, 0.5), roughness=0.4,
                          emission=(1.0, 0.78, 0.4), emission_strength=12.0)
    m_screen_bg = make_material("Display_Housing", (0.88, 0.89, 0.9), metallic=0.3, roughness=0.25)
    m_tile = make_material("Display_Tile", (0.92, 0.93, 0.94), roughness=0.3,
                           emission=(0.92, 0.94, 0.97), emission_strength=0.35)
    m_heater = make_material("Display_Heater", (1.0, 0.45, 0.1), roughness=0.4,
                             emission=(1.0, 0.45, 0.12), emission_strength=8.0)
    m_txt_blue = make_material("Text_Blue", (0.05, 0.3, 0.9),
                               emission=(0.02, 0.25, 1.0), emission_strength=0.8)
    m_txt_yellow = make_material("Text_Yellow", (0.9, 0.7, 0.05),
                                 emission=(0.95, 0.65, 0.0), emission_strength=0.8)
    m_txt_orange = make_material("Text_Orange", (0.95, 0.5, 0.05),
                                 emission=(1.0, 0.4, 0.0), emission_strength=0.8)
    m_txt_navy = make_material("Text_Navy", (0.05, 0.12, 0.4),
                               emission=(0.03, 0.1, 0.45), emission_strength=0.6)

    # --- 좌표 기준 ---------------------------------------------------------
    # 프레임 정면 = 백패널 정면. 좌판은 그 앞(-Y)으로 SEAT_D 만큼 나온다.
    back_front_y = -(DEPTH - SEAT_D) + BACK_T / 2   # 백패널 앞면 y
    frame_y = back_front_y + FRAME_D / 2 - BACK_T    # 프레임 중심 y
    hinge_y = back_front_y - 3 * MM                  # 힌지 축 y

    # --- 1. ㄇ자 스틸 프레임 ----------------------------------------------
    path = rounded_rect_path(WIDTH - FRAME_W, HEIGHT - FRAME_W / 2, CORNER_R)
    sweep_frame("Frame", path, frame_y, FRAME_W, FRAME_D, m_steel, coll)

    inner_x0 = -WIDTH / 2 + FRAME_W
    inner_x1 = WIDTH / 2 - FRAME_W
    inner_w = inner_x1 - inner_x0

    # --- 2. 백패널 / 하부 레일 / 힌지 레일 --------------------------------
    panel_top = HEIGHT - FRAME_W - 5 * MM
    box("BackPanel", (inner_w + 10 * MM, BACK_T, panel_top - 40 * MM),
        (0, back_front_y + BACK_T / 2, 40 * MM + (panel_top - 40 * MM) / 2), m_back, coll)
    box("BottomRail", (inner_w, 50 * MM, 40 * MM),
        (0, back_front_y + 15 * MM, 20 * MM), m_steel, coll, bevel=3 * MM)
    rail_h = 40 * MM
    box("HingeRail", (inner_w, 30 * MM, rail_h),
        (0, back_front_y - 15 * MM, SEAT_H - SEAT_T - rail_h / 2), m_steel, coll, bevel=3 * MM)
    # 바닥 앵커 플레이트
    for sx in (-1, 1):
        box(f"BasePlate_{'L' if sx < 0 else 'R'}", (FRAME_W + 60 * MM, FRAME_D + 60 * MM, 8 * MM),
            (sx * (WIDTH / 2 - FRAME_W / 2), frame_y, 4 * MM), m_steel, coll, bevel=2 * MM)

    # --- 3. 좌판 배치 계산 -------------------------------------------------
    seat_zone_x1 = inner_x1 - (DISPLAY_BAY + LED_W if DISPLAY_BAY > 0 else 0)
    seat_zone_w = seat_zone_x1 - inner_x0
    seat_w = (seat_zone_w - (N_SEATS + 1) * LED_W) / N_SEATS

    seat_coll = get_collection("Rendezvous_Seats")
    for i in range(N_SEATS):
        x_l = inner_x0 + LED_W + i * (seat_w + LED_W)
        cx = x_l + seat_w / 2

        # 힌지 엠프티 (좌판 회전축: 좌판 뒤쪽 윗 모서리)
        #   X 회전 0° = 펼침, -90° = 접힘 (좌판이 백패널 앞에 세워짐)
        hinge = bpy.data.objects.new(f"Hinge_{i + 1:02d}", None)
        hinge.empty_display_type = "ARROWS"
        hinge.empty_display_size = 0.05
        hinge.location = (cx, hinge_y, SEAT_H)
        seat_coll.objects.link(hinge)

        # 좌판 (힌지 로컬 좌표: -Y 방향으로 SEAT_D, 아래로 SEAT_T)
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        seat = bpy.context.active_object
        seat.name = f"Seat_{i + 1:02d}"
        seat.scale = (seat_w - 6 * MM, SEAT_D, SEAT_T)
        bpy.ops.object.transform_apply(scale=True)
        seat.data.transform(Matrix.Translation((0, -SEAT_D / 2, -SEAT_T / 2)))
        bev = seat.modifiers.new("Bevel", "BEVEL")
        bev.width = 6 * MM
        bev.segments = 4
        seat.data.materials.append(m_seat)
        for p in seat.data.polygons:
            p.use_smooth = True
        seat.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
        link(seat, seat_coll)
        seat.parent = hinge
        seat.location = (0, 0, 0)

        # 힌지 배럴 (고정) - 좌판 뒤쪽 모서리 아래
        bpy.ops.mesh.primitive_cylinder_add(radius=SEAT_T / 2 - 2 * MM, depth=seat_w - 40 * MM,
                                            location=(cx, hinge_y + 4 * MM, SEAT_H - SEAT_T / 2 - 2 * MM),
                                            rotation=(0, math.radians(90), 0))
        pin = bpy.context.active_object
        pin.name = f"HingeBarrel_{i + 1:02d}"
        pin.data.materials.append(m_bracket)
        for p in pin.data.polygons:
            p.use_smooth = True
        link(pin, seat_coll)

        # 좌판 받침 브라켓 (고정, 좌우 2개) - 펼친 좌판을 아래에서 지지
        for side in (-1, 1):
            bx = cx + side * (seat_w / 2 - 30 * MM)
            box(f"SeatBracket_{i + 1:02d}_{'L' if side < 0 else 'R'}",
                (6 * MM, 70 * MM, 45 * MM),
                (bx, back_front_y - 35 * MM, SEAT_H - SEAT_T - 22.5 * MM),
                m_bracket, seat_coll, bevel=1.5 * MM)

        unfolded = SEAT_STATES[i] if i < len(SEAT_STATES) else False
        hinge.rotation_euler = (0 if unfolded else math.radians(-90), 0, 0)

    # --- 4. LED 라인 (좌판 사이 세로 띠) -----------------------------------
    led_coll = get_collection("Rendezvous_LED")
    led_z0 = SEAT_H
    led_h = SEAT_D
    for i in range(N_SEATS + 1):
        x = inner_x0 + LED_W / 2 + i * (seat_w + LED_W)
        box(f"LED_{i:02d}", (LED_W * 0.7, 6 * MM, led_h),
            (x, back_front_y - 3 * MM, led_z0 + led_h / 2), m_led, led_coll)

    # --- 5. 날씨 디스플레이 모듈 (우측) ------------------------------------
    if DISPLAY_BAY > 0:
        disp_coll = get_collection("Rendezvous_Display")
        dx0 = seat_zone_x1 + LED_W
        dw = inner_x1 - dx0 - 10 * MM
        dcx = dx0 + dw / 2
        d_top = HEIGHT - FRAME_W - 15 * MM
        d_bot = SEAT_H - SEAT_T - 60 * MM
        dh = d_top - d_bot
        face_y = back_front_y - 30 * MM

        box("Display_Housing", (dw, 30 * MM, dh), (dcx, back_front_y - 15 * MM, d_bot + dh / 2),
            m_screen_bg, disp_coll, bevel=8 * MM)

        pad = 14 * MM
        # 상단: 히터(주황) + 강수량 타일
        top_h = dh * 0.56
        top_z = d_top - pad - top_h / 2 + 6 * MM
        heater_w = 28 * MM
        box("Display_Heater", (heater_w, 4 * MM, top_h - 30 * MM),
            (dx0 + pad + heater_w / 2 + 10 * MM, face_y, top_z), m_heater, disp_coll)
        rain_x0 = dx0 + pad + heater_w + 30 * MM
        rain_w = dx0 + dw - pad - rain_x0
        rain_cx = rain_x0 + rain_w / 2
        box("Tile_Rain", (rain_w, 4 * MM, top_h - 10 * MM), (rain_cx, face_y, top_z),
            m_tile, disp_coll, bevel=6 * MM)
        add_text("Txt_Rain", "40", 110 * MM, (rain_cx, face_y - 3 * MM, top_z + 15 * MM),
                 m_txt_blue, disp_coll)
        add_text("Txt_RainUnit", "mm", 45 * MM, (rain_cx, face_y - 3 * MM, top_z - 60 * MM),
                 m_txt_blue, disp_coll)

        # 하단: 미세먼지 / 기온 / 시간 타일
        bot_h = dh - top_h - 4 * pad
        bot_z = d_bot + pad + bot_h / 2
        tw = (dw - 4 * pad) / 3
        tiles = [
            ("Dust", "43", "ug/m3", m_txt_yellow),
            ("Temp", "22", "°C", m_txt_orange),
            ("Time", "8:40", "PM", m_txt_navy),
        ]
        for k, (key, big, small, mat) in enumerate(tiles):
            tx = dx0 + pad + tw / 2 + k * (tw + pad)
            box(f"Tile_{key}", (tw, 4 * MM, bot_h), (tx, face_y, bot_z), m_tile, disp_coll, bevel=5 * MM)
            add_text(f"Txt_{key}", big, (34 if len(big) > 2 else 48) * MM,
                     (tx, face_y - 3 * MM, bot_z + 8 * MM), mat, disp_coll)
            add_text(f"Txt_{key}_unit", small, 14 * MM,
                     (tx, face_y - 3 * MM, bot_z - 28 * MM), mat, disp_coll)

    return coll


# ---------------------------------------------------------------------------
# 주변 환경 (바닥, 화단, 조명, 카메라)
# ---------------------------------------------------------------------------
def build_environment():
    coll = get_collection("Environment")
    m_ground = make_material("Paving_Stone", (0.32, 0.33, 0.35), roughness=0.85)
    m_planter = make_material("Planter_Concrete", (0.25, 0.26, 0.27), roughness=0.9)
    m_hedge = make_material("Hedge", (0.06, 0.16, 0.05), roughness=0.95)

    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, -2.5, 0))
    ground = bpy.context.active_object
    ground.name = "Ground"
    ground.data.materials.append(m_ground)
    link(ground, coll)

    # 벤치 뒤 화단
    box("Planter", (WIDTH + 2.0, 0.9, 0.62), (0, 0.48, 0.31), m_planter, coll, bevel=10 * MM)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0.48, 0.62 + 0.3))
    hedge = bpy.context.active_object
    hedge.name = "Hedge"
    hedge.scale = (WIDTH + 1.9, 0.8, 0.6)
    bpy.ops.object.transform_apply(scale=True)
    hb = hedge.modifiers.new("Bevel", "BEVEL")
    hb.width = 0.18
    hb.segments = 6
    hedge.data.materials.append(m_hedge)
    link(hedge, coll)

    # 조명
    sun_data = bpy.data.lights.new("Sun", "SUN")
    sun_data.energy = 2.5
    sun_data.angle = math.radians(8)
    sun = bpy.data.objects.new("Sun", sun_data)
    sun.rotation_euler = (math.radians(50), math.radians(-15), math.radians(-35))
    coll.objects.link(sun)

    area_data = bpy.data.lights.new("Fill", "AREA")
    area_data.energy = 250
    area_data.size = 3
    area = bpy.data.objects.new("Fill", area_data)
    area.location = (-1.5, -4.0, 2.5)
    area.rotation_euler = (math.radians(60), 0, math.radians(-20))
    coll.objects.link(area)

    world = bpy.context.scene.world or bpy.data.worlds.new("World")
    bpy.context.scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.55, 0.62, 0.72, 1.0)
        bg.inputs["Strength"].default_value = 0.6

    # 카메라 (정면 3/4 뷰)
    cam_data = bpy.data.cameras.new("Camera")
    cam_data.lens = 35
    cam = bpy.data.objects.new("Camera", cam_data)
    cam.location = (-2.9, -3.4, 1.35)
    coll.objects.link(cam)
    target = Vector((0.35, -0.1, 0.5))
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam


# ---------------------------------------------------------------------------
def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    save_path = argv[argv.index("--save") + 1] if "--save" in argv else None
    render_path = argv[argv.index("--render") + 1] if "--render" in argv else None

    clear_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.length_unit = "MILLIMETERS"

    build_bench()
    if ADD_ENVIRONMENT:
        build_environment()

    if render_path:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = 64
        scene.cycles.use_denoising = True
        scene.render.resolution_x = 1600
        scene.render.resolution_y = 900
        scene.render.filepath = render_path
        bpy.ops.render.render(write_still=True)

    if save_path:
        bpy.ops.wm.save_as_mainfile(filepath=save_path)

    print("Rendezvous bench created.")


if __name__ == "__main__":
    main()
