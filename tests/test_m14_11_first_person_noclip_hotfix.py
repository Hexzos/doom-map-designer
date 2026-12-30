from math import sqrt

import pytest

from dmd.gui.viewports.first_person_noclip import FirstPersonNoclipController,FreeCameraState,project_point


def displacement(controller,start):return tuple(controller.state.position[i]-start[i] for i in range(3))
def length(vector):return sqrt(sum(value*value for value in vector))


def test_forward_rotates_with_camera_yaw():
    directions=[]
    for yaw in (0,90):
        controller=FirstPersonNoclipController(FreeCameraState(position=(0,0,0),yaw=yaw,pitch=0));controller.press("forward");controller.update(.1);directions.append(controller.state.position)
    assert sum(directions[0][i]*directions[1][i] for i in range(3))==pytest.approx(0,abs=1e-8)


def test_left_strafes_perpendicular_without_rotating_camera():
    controller=FirstPersonNoclipController(FreeCameraState(position=(0,0,0),yaw=45,pitch=20));forward=controller.state.horizontal_forward;controller.press("left");controller.update(.1);movement=controller.state.position
    assert sum(movement[i]*forward[i] for i in range(3))==pytest.approx(0,abs=1e-8) and controller.state.yaw==45


def test_distance_is_frame_rate_independent():
    distances=[]
    for fps in (30,120):
        controller=FirstPersonNoclipController(FreeCameraState(position=(0,0,0),yaw=0,pitch=0));controller.press("forward")
        for _ in range(fps):controller.update(1/fps)
        distances.append(length(controller.state.position))
    assert distances[0]==pytest.approx(distances[1],rel=1e-9)


def test_noclip_crosses_an_intervening_wall_plane():
    controller=FirstPersonNoclipController(FreeCameraState(position=(0,-10,32),yaw=0,pitch=0));controller.press("forward");controller.update(.1)
    assert controller.state.position[1]>0  # Crossed the conceptual wall at world Y=0; no collision query exists.


def test_perspective_projection_consumes_authoritative_fov():
    state=FreeCameraState(position=(0,0,0),yaw=0,pitch=0,fov_y=30);narrow=project_point((10,100,0),state,1000,500)
    state.fov_y=120;wide=project_point((10,100,0),state,1000,500)
    assert abs(narrow[0]-500)>abs(wide[0]-500)*5
