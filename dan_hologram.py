"""Experimental local OBJ hologram preview and opt-in webcam hand tracking."""
import math
import os
import tempfile
import threading
import time
import urllib.request

from PySide6.QtCore import QObject, Signal


class CameraSignals(QObject):
    frame = Signal(object, str, object)
    failed = Signal(str)


def load_obj(path):
    """Load bounded OBJ vertex/face data; only local geometry is parsed."""
    if not os.path.isfile(path) or os.path.getsize(path) > 50_000_000:
        raise ValueError("Choose a local OBJ file smaller than 50 MB.")
    vertices, faces = [], []
    with open(path, encoding="utf-8", errors="replace") as source:
        for line in source:
            parts = line.strip().split()
            if not parts:
                continue
            if parts[0] == "v" and len(parts) >= 4:
                vertices.append(tuple(float(v) for v in parts[1:4]))
                if len(vertices) > 100_000:
                    raise ValueError("OBJ has too many vertices (limit 100,000).")
            elif parts[0] == "f" and len(parts) >= 4:
                indices = []
                for token in parts[1:]:
                    raw_index = int(token.split("/", 1)[0])
                    index = raw_index - 1 if raw_index > 0 else len(vertices) + raw_index
                    if not 0 <= index < len(vertices):
                        raise ValueError("OBJ face references a vertex that does not exist.")
                    indices.append(index)
                for i in range(1, len(indices) - 1):
                    faces.append((indices[0], indices[i], indices[i + 1]))
                    if len(faces) > 200_000:
                        raise ValueError("OBJ has too many faces (limit 200,000).")
    if not vertices or not faces:
        raise ValueError("This OBJ needs vertices and polygon faces to preview.")
    mins = [min(v[i] for v in vertices) for i in range(3)]
    maxs = [max(v[i] for v in vertices) for i in range(3)]
    center = [(a + b) / 2 for a, b in zip(mins, maxs)]
    extent = max(maxs[i] - mins[i] for i in range(3)) or 1.0
    normalized = [tuple((v[i] - center[i]) / extent * 2 for i in range(3)) for v in vertices]
    return normalized, faces


def _classify_hand(points):
    """Classify poses using distances from the wrist, so tilted hands still work."""
    wrist = points[0]
    fingers = sum(math.dist(points[tip], wrist) > math.dist(points[pip], wrist) * 1.10
                  for tip, pip in ((8, 6), (12, 10), (16, 14), (20, 18)))
    thumb = math.dist(points[4], points[5]) > math.dist(points[3], points[5]) * 1.10
    is_open = fingers >= 3 and thumb
    is_fist = fingers <= 1 and not thumb
    pinch_distance = math.dist(points[4], points[8])
    palm_width = max(0.001, math.dist(points[5], points[17]))
    pinch = pinch_distance < 0.55 * palm_width
    return is_open, is_fist, pinch, points[9], palm_width, pinch_distance


_HAND_MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
                   "hand_landmarker/float16/1/hand_landmarker.task")
_MAX_MODEL_BYTES = 30 * 1024 * 1024


def _hand_model_path():
    """Return a cached Google MediaPipe task model, downloading it once if needed."""
    model_dir = os.path.join(os.path.expanduser("~"), ".jarvis", "models")
    path = os.path.join(model_dir, "hand_landmarker.task")
    if os.path.isfile(path) and 0 < os.path.getsize(path) <= _MAX_MODEL_BYTES:
        return path
    os.makedirs(model_dir, exist_ok=True)
    request = urllib.request.Request(_HAND_MODEL_URL, headers={"User-Agent": "JARVIS/1.0"})
    temporary_path = None
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            if response.status != 200:
                raise RuntimeError(f"Model download returned HTTP {response.status}.")
            data = response.read(_MAX_MODEL_BYTES + 1)
        if not data or len(data) > _MAX_MODEL_BYTES:
            raise RuntimeError("Downloaded hand model is empty or exceeds the 30 MB limit.")
        fd, temporary_path = tempfile.mkstemp(prefix="hand_landmarker_", suffix=".tmp", dir=model_dir)
        with os.fdopen(fd, "wb") as target:
            target.write(data)
        os.replace(temporary_path, path)
        return path
    except Exception as error:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)
        raise RuntimeError(
            "MediaPipe's Hand Landmarker model is missing and couldn't be downloaded. "
            "Connect to the internet once, then retry webcam tracking. "
            f"Details: {error}"
        ) from error


def _create_hand_tracker(mp):
    """Use legacy Hands when available, otherwise MediaPipe Tasks (0.10+ / 1.x)."""
    if getattr(mp, "solutions", None) is not None:
        return "legacy", mp.solutions.hands.Hands(
            max_num_hands=2, min_detection_confidence=0.45, min_tracking_confidence=0.45)
    try:
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
        options = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=_hand_model_path()),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.45,
            min_hand_presence_confidence=0.4,
            min_tracking_confidence=0.45,
        )
        return "tasks", vision.HandLandmarker.create_from_options(options)
    except Exception as error:
        raise RuntimeError(f"Couldn't initialize MediaPipe hand tracking: {error}") from error


def _detect_hands(api, tracker, mp, rgb_frame, timestamp_ms):
    if api == "legacy":
        result = tracker.process(rgb_frame)
        landmarks = result.multi_hand_landmarks or []
        handedness = result.multi_handedness or []
    else:
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        result = tracker.detect_for_video(image, timestamp_ms)
        landmarks = result.hand_landmarks or []
        handedness = getattr(result, "handedness", []) or []
    detected = []
    for index, hand in enumerate(landmarks):
        label = "unknown"
        if index < len(handedness):
            categories = getattr(handedness[index], "classification", None)
            if categories is None:
                categories = handedness[index]
            if categories:
                category = categories[0]
                label = (getattr(category, "category_name", None)
                         or getattr(category, "label", None) or "unknown").lower()
        # Frames are flipped for the selfie-style preview, which reverses MediaPipe's labels.
        if label == "left":
            label = "right"
        elif label == "right":
            label = "left"
        points = hand.landmark if hasattr(hand, "landmark") else hand
        detected.append((points, label))
    return detected


class CameraWorker:
    """Camera work stays on a daemon thread; caller explicitly starts/stops it."""
    def __init__(self):
        self.signals = CameraSignals()
        self.stop_event = threading.Event()
        self.thread = None

    def start(self, camera_index=0):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._run, args=(camera_index,), daemon=True,
                                      name="jarvis-hologram-camera")
        self.thread.start()

    def stop(self):
        self.stop_event.set()

    def _run(self, camera_index):
        cap = hands = None
        try:
            import cv2
            import mediapipe as mp
            import numpy as np
            cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(camera_index)
            if not cap.isOpened():
                raise RuntimeError("Couldn't open the selected webcam. Check Windows camera privacy access and close other apps using it.")
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            api, hands = _create_hand_tracker(mp)
            mirror = 0.5
            start_time = time.monotonic()
            last_timestamp = -1
            while not self.stop_event.is_set():
                ok, frame = cap.read()
                if not ok:
                    raise RuntimeError("The webcam stopped returning frames.")
                frame = cv2.flip(frame, 1)
                # A small gamma lift helps the hand model in dim webcam rooms.
                gamma_lut = getattr(self, "_gamma_lut", None)
                if gamma_lut is None:
                    import numpy as np
                    self._gamma_lut = np.array([min(255, round(((i / 255.0) ** 0.82) * 255))
                                                for i in range(256)], dtype=np.uint8)
                    gamma_lut = self._gamma_lut
                frame = cv2.LUT(frame, gamma_lut)
                rgb_frame = np.ascontiguousarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                timestamp_ms = max(last_timestamp + 1, int((time.monotonic() - start_time) * 1000))
                last_timestamp = timestamp_ms
                detected = _detect_hands(api, hands, mp, rgb_frame, timestamp_ms)
                states = []
                for landmarks, hand_label in detected:
                    pts = [(p.x, p.y) for p in landmarks]
                    is_open, is_fist, pinch, palm, width, pinch_distance = _classify_hand(pts)
                    xs, ys = [point[0] for point in pts], [point[1] for point in pts]
                    states.append({"label": hand_label, "open": is_open, "fist": is_fist, "pinch": pinch,
                                   "x": palm[0], "y": palm[1], "width": width,
                                   "pinch_distance": pinch_distance, "points": pts,
                                   "box": (min(xs), min(ys), max(xs), max(ys))})
                unknown = [state for state in states if state["label"] not in ("left", "right")]
                if len(states) == 1 and unknown:
                    unknown[0]["label"] = "left" if unknown[0]["x"] >= 0.5 else "right"
                elif len(states) >= 2 and unknown:
                    ordered = sorted(states, key=lambda state: state["x"])
                    ordered[-1]["label"], ordered[0]["label"] = "left", "right"
                left_fist = any(state["label"] == "left" and state["fist"] for state in states)
                right_hand = next((state for state in states if state["label"] == "right"), None)
                neutral = len(states) >= 2 and all(state["fist"] for state in states)
                if neutral:
                    gesture = "BOTH FISTS · CONTROLS PAUSED"
                elif left_fist and right_hand:
                    gesture = "DEPTH ZOOM · MOVE RIGHT HAND TOWARD / AWAY FROM CAMERA"
                elif left_fist:
                    gesture = "LEFT FIST DETECTED · SHOW RIGHT HAND TO CONTROL DEPTH ZOOM"
                elif len(states) >= 2:
                    gesture = "MAKE A LEFT FIST TO ENABLE RIGHT-HAND DEPTH ZOOM"
                elif states and states[0]["fist"]:
                    gesture = "FIST HOLD · OPEN TO STEER OR PINCH TO ZOOM"
                elif states and states[0]["pinch"]:
                    gesture = "PINCH · MOVE FINGERS CLOSER / APART TO ZOOM"
                elif states:
                    gesture = "MOVE YOUR HAND LEFT / RIGHT TO STEER"
                else:
                    gesture = "SHOW ONE OR BOTH HANDS TO BEGIN"
                if states:
                    mirror = max(0.0, min(1.0, mirror * 0.88 + states[0]["x"] * 0.12))
                display = cv2.resize(frame, (640, 360))
                for hand in states:
                    bx1, by1, bx2, by2 = hand["box"]
                    cv2.rectangle(display, (int(bx1 * 640), int(by1 * 360)),
                                  (int(bx2 * 640), int(by2 * 360)), (255, 210, 70), 2)
                    cv2.putText(display, f"{hand['label'].upper()} HAND" + (" · FIST" if hand["fist"] else ""),
                                (int(bx1 * 640), max(16, int(by1 * 360) - 6)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 210, 70), 1, cv2.LINE_AA)
                    fingers = (("THUMB", (1, 2, 3, 4)), ("INDEX", (5, 6, 7, 8)),
                               ("MIDDLE", (9, 10, 11, 12)), ("RING", (13, 14, 15, 16)),
                               ("PINKY", (17, 18, 19, 20)))
                    for label, indices in fingers:
                        fx = [hand["points"][i][0] for i in indices]
                        fy = [hand["points"][i][1] for i in indices]
                        x1, y1 = int(min(fx) * 640) - 5, int(min(fy) * 360) - 5
                        x2, y2 = int(max(fx) * 640) + 5, int(max(fy) * 360) + 5
                        cv2.rectangle(display, (x1, y1), (x2, y2), (70, 220, 255), 1)
                        cv2.putText(display, label, (x1, max(12, y1 - 4)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.35, (70, 220, 255), 1, cv2.LINE_AA)
                    for a, b in ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6),
                                 (6, 7), (7, 8), (5, 9), (9, 10), (10, 11), (11, 12),
                                 (9, 13), (13, 14), (14, 15), (15, 16), (13, 17),
                                 (17, 18), (18, 19), (19, 20), (0, 17)):
                        pa, pb = hand["points"][a], hand["points"][b]
                        cv2.line(display, (int(pa[0] * 640), int(pa[1] * 360)),
                                 (int(pb[0] * 640), int(pb[1] * 360)), (60, 255, 210), 2, cv2.LINE_AA)
                    for point in hand["points"]:
                        cv2.circle(display, (int(point[0] * 640), int(point[1] * 360)),
                                   3, (60, 255, 210), -1, cv2.LINE_AA)
                display = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
                self.signals.frame.emit(display, gesture, {"neutral": neutral, "hands": states,
                                                           "steer_x": mirror})
        except Exception as error:
            self.signals.failed.emit(str(error))
        finally:
            if hands is not None:
                try:
                    hands.close()
                except Exception:
                    pass
            if cap is not None:
                cap.release()
