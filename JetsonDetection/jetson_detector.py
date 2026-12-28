"""Headless ZED Mini + YOLOv8x OIV7 TensorRT detector for Jetson Xavier NX."""

import argparse
import asyncio
import json
import os
import signal
import threading
import time
from pathlib import Path
from queue import Empty, Full, Queue
from color_estimation import average_color, estimate_dominant_color
import numpy as np

# TensorRT 8.5 uses the NumPy alias removed in NumPy 1.24.
if "bool" not in np.__dict__:
    np.bool = bool

import cv2
import pyzed.sl as sl
import websockets
from ultralytics import YOLO


MODEL_PATH = Path.home() / "yolov8x-oiv7.engine"
SERVER_URI = os.environ.get(
    "DIGITAL_TWIN_SERVER",
    "ws://10.107.4.117:8765"
)

SCENE_NAME = "Living Room"

CAMERA_FPS = 15
IMAGE_SIZE = 640

YOLO_CONF = 0.35
YOLO_IOU = 0.50
ZED_CONF = 40

def check_zed(status, operation):
    if status != sl.ERROR_CODE.SUCCESS:
        raise RuntimeError(f"{operation}: {status}")


def detect(model, frame):
    """ultralytics returns boxes in the original left image coordinates."""
    result = model.predict(
        source=frame,
        device=0,
        imgsz=IMAGE_SIZE,
        rect=False,
        conf=YOLO_CONF,
        iou=YOLO_IOU,
        verbose=False,
    )[0]

    height, width = frame.shape[:2]
    detections = []

    if result.boxes is None:
        return detections, result.names

    boxes = result.boxes.xyxy.cpu().numpy()
    scores = result.boxes.conf.cpu().numpy()
    labels = result.boxes.cls.cpu().numpy()

    for box, score, label in zip(boxes, scores, labels):
        if (
            not np.isfinite(box).all()
            or not np.isfinite(score)
            or not np.isfinite(label)
        ):
            continue

        x1, y1, x2, y2 = np.rint(box).astype(int)

        x1, x2 = np.clip([x1, x2], 0, width - 1)
        y1, y2 = np.clip([y1, y2], 0, height - 1)

        if x2 <= x1 or y2 <= y1:
            continue

        obj = sl.CustomBoxObjectData()
        obj.unique_object_id = sl.generate_unique_id()

        obj.bounding_box_2d = np.array(
            [[x1, y1], [x2, y1],
             [x2, y2], [x1, y2]],
            dtype=np.uint32
        )

        obj.label = int(label)
        obj.probability = float(score)

        # Do not constrain every object to the floor or use COCO class IDs.
        obj.is_grounded = False

        detections.append(obj)

    return detections, result.names


def scene_payload(objects, names, frame):
    """Preserve the existing Server / Unity JSON contract."""

    scene = {
        "sceneName": SCENE_NAME,
        "objects": []
    }

    for obj in objects.object_list:

        if obj.tracking_state != sl.OBJECT_TRACKING_STATE.OK:
            continue

        if (
            not np.isfinite(obj.confidence)
            or obj.confidence < ZED_CONF
        ):
            continue

        pos = np.asarray(obj.position)

        if pos.shape != (3,) or not np.isfinite(pos).all():
            continue

        class_id = int(obj.raw_label)
        name = names.get(class_id, f"classname_{class_id}")

        """Color Estimation"""
        """|||||||||||||||||||||"""

        x1, y1 = map(int, obj.bounding_box_2d[0])
        x2, y2 = map(int, obj.bounding_box_2d[2])

        avg_color = average_color(frame, x1, y1, x2, y2)
        kmeans_color = estimate_dominant_color(frame, x1, y1, x2, y2,
                    4, 0.85, 0.15)

        if avg_color is not None and kmeans_color is not None:
            color = (avg_color + kmeans_color) / 2
        elif avg_color is not None:
            color = avg_color
        else:
            color = kmeans_color

        """|||||||||||||||||||||"""

        scene["objects"].append({
            "id": f"{name}_{int(obj.id):02d}",
            "className": name,
            "extractedPosition": dict(
                zip("xyz", [round(float(p), 2) for p in pos])
            ),
            "extractedRotation": {
                "x": 0,
                "y": 0,
                "z": 0
            },
            "scale": {
                "x": 1,
                "y": 1,
                "z": 1
            },
            # Unity need RGBA, A(Alpha) = Transparency
            "color": {
                "r": float(color[2]) / 255,
                "g": float(color[1]) / 255,
                "b": float(color[0]) / 255,
                "a": 1.0
            } if color is not None else {
                "r": 1.0,
                "g": 1.0,
                "b": 1.0,
                "a": 1.0
            }
        })

    return scene


def publish_latest(queue, payload):
    # One producer, one consumer. Keep at most one pending scene.

    try:
        queue.put_nowait(payload)

    except Full:
        try:
            queue.get_nowait()

        except Empty:
            pass

        queue.put_nowait(payload)


async def ws_client(queue, stop, uri):

    while not stop.is_set():

        try:
            async with websockets.connect(
                uri,
                open_timeout=5,
                close_timeout=1
            ) as ws:

                await ws.send(json.dumps({"role": "detector"}))

                print(f"[WS] Connected to {uri}", flush=True)

                while not stop.is_set():

                    if getattr(ws, "closed", False):
                        break

                    try:
                        payload = queue.get_nowait()

                    except Empty:
                        await asyncio.sleep(0.05)
                        continue

                    await asyncio.wait_for(
                        ws.send(
                            json.dumps(payload, allow_nan=False)
                        ),
                        timeout=3
                    )

        except Exception as exc:

            if not stop.is_set():

                print(
                    f"[WS] {exc}; reconnecting",
                    flush=True
                )

                for _ in range(20):

                    if stop.is_set():
                        break

                    await asyncio.sleep(0.1)


def ws_worker(queue, stop, uri):
    asyncio.run(ws_client(queue, stop, uri))


def main():

    parser = argparse.ArgumentParser(description=__doc__)

    parser.add_argument(
        "--model",
        type=Path,
        default=MODEL_PATH
    )

    parser.add_argument(
        "--server",
        default=SERVER_URI
    )

    parser.add_argument(
        "--no-server",
        action="store_true",
        help="Test the detector without Unity or relay"
    )

    args = parser.parse_args()

    model_path = args.model.expanduser()

    if not model_path.is_file() or model_path.suffix != ".engine":
        raise FileNotFoundError(
            f"TensorRT engine required: {model_path}"
        )

    stop = threading.Event()

    signal.signal(
        signal.SIGTERM,
        lambda *_: stop.set()
    )

    queue = Queue(maxsize=1)
    sender = None
    zed = sl.Camera()

    opened = tracking_enabled = objects_enabled = False

    try:

        # ==========================================
        # YOLO TENSORRT
        # ==========================================

        print(f"[YOLO] Loading {model_path}", flush=True)

        model = YOLO(str(model_path), task="detect")

        warmup = model.predict(
            np.zeros((1080, 1920, 3), dtype=np.uint8),
            device=0,
            imgsz=IMAGE_SIZE,
            rect=False,
            verbose=False,
        )[0]

        if len(warmup.names) != 601:
            raise RuntimeError(
                f"Expected 601 Open Images classes, "
                f"found {len(warmup.names)}"
            )

        del warmup

        print(
            "[YOLO] TensorRT ready (601 classes)",
            flush=True
        )

        # ==========================================
        # ZED MINI - QUALITY CONFIGURATION
        # ==========================================

        init = sl.InitParameters()

        init.sdk_verbose = True

        # Higher native image resolution.
        init.camera_resolution = sl.RESOLUTION.HD1080
        init.camera_fps = CAMERA_FPS

        # Higher-quality neural depth estimation.
        init.depth_mode = sl.DEPTH_MODE.NEURAL

        # Moderate temporal depth stabilization.
        init.depth_stabilization = 50

        # Unity-compatible coordinate system.
        init.coordinate_units = sl.UNIT.METER
        init.coordinate_system = sl.COORDINATE_SYSTEM.LEFT_HANDED_Y_UP

        # Indoor reconstruction depth range.
        init.depth_minimum_distance = 0.25
        init.depth_maximum_distance = 6.0

        check_zed(
            zed.open(init),
            "Open camera"
        )

        opened = True

        # ==========================================
        # POSITIONAL TRACKING
        # ==========================================

        tracking = sl.PositionalTrackingParameters()

        # Align the world coordinate system with the floor.
        tracking.set_floor_as_origin = True

        # Reduce fluctuations in estimated camera pose.
        tracking.enable_pose_smoothing = True

        # Remember previously observed areas and correct drift.
        tracking.enable_area_memory = True

        # Combine camera tracking with ZED Mini IMU data.
        tracking.enable_imu_fusion = True

        check_zed(
            zed.enable_positional_tracking(tracking),
            "Enable positional tracking"
        )

        tracking_enabled = True

        # ==========================================
        # CUSTOM OBJECT DETECTION
        # ==========================================

        params = sl.ObjectDetectionParameters()

        params.detection_model = (
            sl.OBJECT_DETECTION_MODEL.CUSTOM_BOX_OBJECTS
        )

        params.enable_tracking = True
        params.enable_segmentation = False

        params.filtering_mode = (
            sl.OBJECT_FILTERING_MODE.NMS3D_PER_CLASS
        )

        check_zed(
            zed.enable_object_detection(params),
            "Enable object detection"
        )

        objects_enabled = True

        # ==========================================
        # DEPTH QUALITY FILTERING
        # ==========================================

        runtime = sl.RuntimeParameters()

        runtime.enable_depth = True

        runtime.measure3D_reference_frame = (
            sl.REFERENCE_FRAME.WORLD
        )

        # Reject more unreliable depth measurements.
        runtime.confidence_threshold = 65

        # Reject more unreliable measurements on
        # low-texture surfaces.
        runtime.texture_confidence_threshold = 90

        obj_runtime = sl.CustomObjectDetectionRuntimeParameters()

        obj_runtime.object_detection_properties.detection_confidence_threshold = ZED_CONF

        image = sl.Mat()
        objects = sl.Objects()
        pose = sl.Pose()

        # ==========================================
        # WEBSOCKET
        # ==========================================

        if not args.no_server:

            sender = threading.Thread(
                target=ws_worker,
                args=(queue, stop, args.server),
                daemon=True
            )

            sender.start()

        print(
            "[ZED] Ready. Headless mode; Ctrl+C to stop.",
            flush=True
        )

        count = 0
        last_report = time.monotonic()
        last_grab = last_report
        yolo_seconds = 0.0

        # ==========================================
        # MAIN DETECTION PIPELINE
        # ==========================================

        while not stop.is_set():

            status = zed.grab(runtime)

            if status != sl.ERROR_CODE.SUCCESS:

                if time.monotonic() - last_grab > 10:
                    raise RuntimeError(
                        f"No camera frames for 10 seconds: {status}"
                    )

                time.sleep(0.01)
                continue

            last_grab = time.monotonic()

            # Not next grab until detection and 3D retrieval are completed.

            check_zed(
                zed.retrieve_image(image, sl.VIEW.LEFT),
                "Retrieve left image"
            )

            frame = cv2.cvtColor(
                image.get_data(),
                cv2.COLOR_BGRA2BGR
            )

            t0 = time.monotonic()

            boxes, names = detect(model, frame)

            yolo_seconds += time.monotonic() - t0

            check_zed(
                zed.ingest_custom_box_objects(boxes),
                "Ingest custom boxes"
            )

            check_zed(
                zed.retrieve_custom_objects(objects, obj_runtime),
                "Retrieve custom objects"
            )

            # Do not publish world coordinates before
            # positional tracking is ready.

            tracking_state = zed.get_position(
                pose,
                sl.REFERENCE_FRAME.WORLD
            )

            payload = {"objects": []}

            if (
                tracking_state == sl.POSITIONAL_TRACKING_STATE.OK
                and objects.is_new
            ):

                payload = scene_payload(objects, names, frame)

                # Match original code: only publish
                # non-empty detections.

                if payload["objects"] and sender is not None:
                    publish_latest(queue, payload)

            count += 1
            now = time.monotonic()

            if now - last_report >= 1:

                print(
                    f"[Pipeline] "
                    f"{count / (now - last_report):.1f} FPS | "
                    f"YOLO total {1000 * yolo_seconds / count:.1f} ms | "
                    f"2D: {len(boxes)} | "
                    f"3D: {len(payload['objects'])} | "
                    f"Pose: {tracking_state}",
                    flush=True
                )

                if args.no_server:

                    print(
                        json.dumps(
                            payload,
                            ensure_ascii=False
                        ),
                        flush=True
                    )

                count = 0
                yolo_seconds = 0.0
                last_report = now

    except KeyboardInterrupt:
        pass

    finally:

        stop.set()

        if sender is not None:
            sender.join(timeout=8)

        if objects_enabled:
            zed.disable_object_detection()

        if tracking_enabled:
            zed.disable_positional_tracking()

        if opened:
            zed.close()

        print("[Pipeline] Stopped", flush=True)


if __name__ == "__main__":
    main()

