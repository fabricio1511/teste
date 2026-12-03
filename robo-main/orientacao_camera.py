"""Orientacao visual por camera; nao modifica JPEG recebido nem angulos fisicos."""
import cv2

CAMERA_ROTACAO_GRAUS = {"esquerda": 180, "direita": 0}


def orientar_quadro_camera(lado, quadro):
    if quadro is None:
        return None
    if CAMERA_ROTACAO_GRAUS.get(lado, 0) == 180:
        return cv2.rotate(quadro, cv2.ROTATE_180)
    return quadro
