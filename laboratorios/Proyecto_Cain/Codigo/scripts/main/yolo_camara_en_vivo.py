#!/usr/bin/env python3
"""Compara segmentación YOLO26s y máscara binaria dentro del encuadre en vivo."""

from __future__ import annotations

import argparse
import os
from collections import deque
from threading import Event, Thread
from time import monotonic
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[2]
WEIGHTS = ROOT / "modelos/best.pt"
WINDOW = "YOLO26s - Piezas PVC - Q para salir"
FULL_FRAME = (0.0, 0.0, 1.0, 1.0)
INITIAL_ROI = (0.25, 0.40, 0.53, 0.86)


def pixel_bounds(roi, width: int, height: int) -> tuple[int, int, int, int]:
    left, top, right, bottom = roi
    x1 = min(width - 1, round(left * width))
    y1 = min(height - 1, round(top * height))
    x2 = max(x1 + 1, round(right * width))
    y2 = max(y1 + 1, round(bottom * height))
    return x1, y1, x2, y2


class RoiSelector:
    def __init__(self, bounds) -> None:
        self.bounds = bounds
        self.frame_size = (0, 0)
        self.start = None
        self.pointer = None

    def on_mouse(self, event: int, x: int, y: int, _flags: int, _param) -> None:
        width, height = self.frame_size
        if not width or not height:
            return
        point = (min(1.0, max(0.0, x / width)), min(1.0, max(0.0, y / height)))
        if event == cv2.EVENT_LBUTTONDOWN:
            self.start = self.pointer = point
        elif event == cv2.EVENT_MOUSEMOVE and self.start is not None:
            self.pointer = point
        elif event == cv2.EVENT_LBUTTONUP and self.start is not None:
            left, right = sorted((self.start[0], point[0]))
            top, bottom = sorted((self.start[1], point[1]))
            if (right - left) * width >= 16 and (bottom - top) * height >= 16:
                self.bounds = (left, top, right, bottom)
            self.start = self.pointer = None


class CaptureSession:
    def __init__(self, directory: Path) -> None:
        self.name = datetime.now().strftime("PVC_%Y%m%d_%H%M%S_%f")
        self.directory = directory / self.name
        self.count = 0

    def save(self, frame, crop) -> tuple[Path, Path]:
        name = f"{self.name}_{self.count + 1:04d}.jpg"
        full_path = self.directory / "completas" / name
        crop_path = self.directory / "recortes" / name
        encoded = []
        for image in (frame, crop):
            ok, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 95])
            if not ok:
                raise OSError("No se pudo codificar la captura como JPG")
            encoded.append(data.tobytes())

        full_path.parent.mkdir(parents=True, exist_ok=True)
        crop_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            full_path.write_bytes(encoded[0])
            crop_path.write_bytes(encoded[1])
        except OSError:
            full_path.unlink(missing_ok=True)
            crop_path.unlink(missing_ok=True)
            raise

        self.count += 1
        return full_path, crop_path


def binary_mask(image, saturation_max: int, brightness_min: int) -> tuple[np.ndarray, int]:
    from vision.tools.annotator.models import SegmentationSettings
    from vision.tools.annotator.segmentation import create_binary_mask

    settings = SegmentationSettings(
        method="hsv", hsv_s_max=saturation_max, hsv_v_min=brightness_min,
        kernel=5, open_iterations=1, close_iterations=1,
    )
    mask = create_binary_mask(image, settings)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    height, width = mask.shape
    retained = np.zeros(count, dtype=np.uint8)
    for i, (x, y, w, h, area) in enumerate(stats[1:], start=1):
        if area >= 0.0025 * height * width and x > 0 and y > 0 and x + w < width and y + h < height:
            retained[i] = 255
    return retained[labels], int(np.count_nonzero(retained))


def show_frame(
    frame, overlay, region: tuple[int, int, int, int], selector: RoiSelector, saved: int, mode_label: str
) -> int:
    x1, y1, x2, y2 = region
    height, width = frame.shape[:2]
    selector.frame_size = (width, height)
    view = frame.copy()
    view[y1:y2, x1:x2] = overlay

    green = (40, 230, 70)
    thickness = max(2, round(width / 520))
    cv2.rectangle(view, (x1, y1), (x2 - 1, y2 - 1), green, thickness)
    if selector.start is not None and selector.pointer is not None:
        left, top = (round(a * b) for a, b in zip(selector.start, selector.frame_size))
        right, bottom = (round(a * b) for a, b in zip(selector.pointer, selector.frame_size))
        cv2.rectangle(view, (left, top), (right, bottom), (30, 210, 255), thickness)

    font_scale = max(0.45, width / 1800)
    text = f"{mode_label} | ROI {x2-x1}x{y2-y1} | M: modo  S: guardar ({saved})  R: completo  B: inicial"
    (text_width, text_height), baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)
    cv2.rectangle(view, (0, 0), (text_width + 16, text_height + baseline + 12), (20, 20, 20), -1)
    cv2.putText(view, text, (8, text_height + 7), cv2.FONT_HERSHEY_SIMPLEX, font_scale, green, 1, cv2.LINE_AA)
    cv2.imshow(WINDOW, view)
    return cv2.waitKey(1) & 0xFF


def read_camera(source, latest, stop):
    """Mantiene solo el cuadro más reciente, incluso mientras YOLO trabaja."""
    network = source.lower().startswith(("http://", "https://", "rtsp://"))
    while not stop.is_set():
        cap = None
        try:
            if network:
                cap = cv2.VideoCapture(source, cv2.CAP_FFMPEG, [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 4000,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC, 2500,
                ])
            else:
                cap = cv2.VideoCapture(int(source))
            while cap.isOpened() and not stop.is_set():
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                latest.append((monotonic(), frame))
        except cv2.error as error:
            print(error, flush=True)
        finally:
            if cap is not None:
                cap.release()
        if not stop.is_set():
            print("Sin video. Reconectando...", flush=True)
            stop.wait(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", help="URL de video MJPEG/RTSP o índice de cámara USB")
    parser.add_argument("--weights", type=Path, default=WEIGHTS)
    parser.add_argument("--device", default="cpu", help="Índice de GPU o cpu")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--mode", choices=("yolo", "binaria"), default="yolo", help="Modo inicial del visor")
    parser.add_argument("--binary-s-max", type=int, default=85, help="Saturación máxima para la máscara")
    parser.add_argument("--binary-v-min", type=int, default=145, help="Brillo mínimo para la máscara")
    parser.add_argument(
        "--roi", nargs=4, type=float, metavar=("IZQ", "ARRIBA", "DER", "ABAJO"), default=INITIAL_ROI,
        help="Encuadre inicial en coordenadas de 0 a 1. Usa 0 0 1 1 para la imagen completa.",
    )
    parser.add_argument(
        "--capture-dir", type=Path, default=Path.home() / "PVC_capturas",
        help="Carpeta para guardar fotos sin marcas con la tecla S",
    )
    parser.add_argument("--headless", action="store_true", help="Ejecuta sin ventana")
    parser.add_argument("--frames", type=int, help="Detiene la captura tras esta cantidad")
    args = parser.parse_args()

    weights = args.weights.expanduser().resolve()
    if args.mode == "yolo" and not weights.is_file():
        parser.error(f"No se encontraron los pesos: {weights}")
    if args.frames is not None and args.frames < 1:
        parser.error("--frames debe ser mayor que cero")
    if not 0 <= args.conf <= 1:
        parser.error("--conf debe estar entre 0 y 1")
    if not (0 <= args.binary_s_max <= 255 and 0 <= args.binary_v_min <= 255):
        parser.error("Los umbrales de la máscara deben estar entre 0 y 255")
    left, top, right, bottom = args.roi
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        parser.error("--roi debe definir un rectángulo con valores entre 0 y 1")

    if "YOLO_CONFIG_DIR" not in os.environ:
        config_dir = ROOT / "runs" / ".ultralytics"
        config_dir.mkdir(parents=True, exist_ok=True)
        os.environ["YOLO_CONFIG_DIR"] = str(config_dir)
    from ultralytics import YOLO
    from ultralytics.data.build import load_inference_source

    mode = args.mode
    model = None
    selector = RoiSelector(tuple(args.roi))
    captures = CaptureSession(args.capture_dir.expanduser().resolve())
    frames = 0
    detections = 0
    components = 0
    source = None
    stop = Event()
    reader = None
    latest = deque(maxlen=1)
    last_region = None
    window_open = False

    try:
        if args.source.isdecimal() or args.source.lower().startswith(("http://", "https://", "rtsp://")):
            reader = Thread(target=read_camera, args=(args.source, latest, stop), daemon=True)
            reader.start()
        else:
            source = load_inference_source(source=args.source, buffer=False)
            if source.bs != 1:
                parser.error("Este visor admite una sola cámara por ejecución")
            stream = iter(source)

        if not args.headless:
            cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
            window_open = True
            cv2.resizeWindow(WINDOW, 960, 540)
            cv2.setMouseCallback(WINDOW, selector.on_mouse)

        last_video = monotonic()
        waiting = False
        save_next = False
        while True:
            if reader is None:
                item = next(stream, None)
                if item is None:
                    break
                _, (frame,), _ = item
            elif latest:
                last_video, frame = latest.pop()
                if monotonic() - last_video > 1:
                    continue
                waiting = False
            else:
                if not reader.is_alive():
                    raise RuntimeError("Se detuvo el lector de video")
                if window_open:
                    if not waiting and (not frames or monotonic() - last_video > 1):
                        panel = np.zeros((540, 960, 3), dtype=np.uint8)
                        cv2.putText(panel, "Esperando video...  Q: salir", (90, 270),
                                    cv2.FONT_HERSHEY_SIMPLEX, 1, (40, 190, 255), 2)
                        cv2.imshow(WINDOW, panel)
                        waiting = True
                    key = cv2.waitKey(10) & 0xFF
                    if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                        break
                    if key == ord("s") and not waiting:
                        save_next = True
                    elif key == ord("m") and weights.is_file():
                        mode = "binaria" if mode == "yolo" else "yolo"
                    elif key == ord("r"):
                        selector.bounds = FULL_FRAME
                    elif key == ord("b"):
                        selector.bounds = tuple(args.roi)
                else:
                    stop.wait(0.01)
                continue
            height, width = frame.shape[:2]
            region = pixel_bounds(selector.bounds, width, height)
            x1, y1, x2, y2 = region
            if region != last_region:
                print(f"ROI: x={x1}:{x2}, y={y1}:{y2} | {x2-x1}x{y2-y1} de {width}x{height}", flush=True)
                last_region = region

            crop = frame[y1:y2, x1:x2].copy()
            if mode == "binaria":
                mask, count = binary_mask(crop, args.binary_s_max, args.binary_v_min)
                components += count
                mode_label = f"Binaria: {count}"
                if window_open:
                    overlay = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
            else:
                if model is None:
                    model = YOLO(str(weights), task="segment")
                result, = model.predict(
                    source=crop, save=False, verbose=False, imgsz=640, device=args.device,
                    conf=args.conf, end2end=False, iou=0.65, retina_masks=False,
                )
                detections += len(result.boxes)
                mode_label = f"YOLO: {len(result.boxes)}"
                if window_open:
                    overlay = result.cpu().plot()
            frames += 1
            if window_open:
                key = show_frame(frame, overlay, region, selector, captures.count, mode_label)
                if key in (ord("q"), 27) or cv2.getWindowProperty(WINDOW, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if key == ord("s") or save_next:
                    save_next = False
                    try:
                        full_path, crop_path = captures.save(frame, crop)
                        print(f"Guardadas: {full_path} y {crop_path}", flush=True)
                    except OSError as error:
                        print(f"No se pudo guardar la captura: {error}", flush=True)
                elif key == ord("m"):
                    if mode == "yolo":
                        mode = "binaria"
                    elif weights.is_file():
                        mode = "yolo"
                    else:
                        print(f"No se encontraron los pesos: {weights}", flush=True)
                elif key == ord("r"):
                    selector.bounds = FULL_FRAME
                elif key == ord("b"):
                    selector.bounds = tuple(args.roi)

            if frames == args.frames:
                break
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if reader is not None:
            reader.join(timeout=5)
        close = getattr(source, "close", None)
        if close is not None:
            close()
        if window_open:
            cv2.destroyAllWindows()

    print(f"Fotogramas procesados: {frames}. Detecciones YOLO: {detections}. Componentes binarios: {components}.")


if __name__ == "__main__":
    main()
