"""The head's depth camera (Orbbec Gemini 336), and a stand-in for tests. Same face as the server's Cam:
f = newest frame, t = its time. The webcams stay in tools/llm/arm_server.py (Cam)."""
import threading
import time

import numpy as np


class Jpeg:
    """Decodes a camera's JPEG, and says no to a damaged one. OpenCV only warns and hands over a picture whose lower part is black or
    coloured noise (156 such in one evening, 2026-12-31, 149 of them around moves of the head or the cart). One per thread."""

    def __init__(self):
        import ctypes
        try:
            L = self.lib = ctypes.CDLL("libturbojpeg.so.0")
        except OSError:
            self.lib = None; print("[jpeg] no libturbojpeg here: damaged pictures are not noticed", flush=True); return
        L.tjInitDecompress.restype = ctypes.c_void_p; self.h = ctypes.c_void_p(L.tjInitDecompress()); self.size = [ctypes.c_int() for _ in range(4)]; self.ref = ctypes.byref

    def __call__(self, data):
        """(picture, whole?)"""
        import ctypes

        import cv2
        data = np.ascontiguousarray(data, np.uint8).reshape(-1)
        if self.lib is None:
            f = cv2.imdecode(data, cv2.IMREAD_COLOR); return f, f is not None
        p, n = ctypes.c_void_p(data.ctypes.data), ctypes.c_ulong(data.size); w, h = self.size[:2]
        if self.lib.tjDecompressHeader3(self.h, p, n, *map(self.ref, self.size)):
            return None, False
        f = np.zeros((h.value, w.value, 3), np.uint8)
        bad = self.lib.tjDecompress2(self.h, p, n, ctypes.c_void_p(f.ctypes.data), w, 0, h, 1, 8192)      # 1: blue green red; 8192: stop at the first warning
        return f, bad == 0


class DepthCam(threading.Thread):
    """Colour and depth, depth lined up with the colour picture. point(u, v) says where a pixel is."""

    def __init__(self):
        super().__init__(daemon=True)
        self.f, self.t, self.depth, self.k = None, 0.0, None, None
        self.raw, self.traw, self.seen, self.good, self.drops, self.error = None, 0.0, 0, 0, 0, ""
        self.start()

    def run(self):
        while True:
            try:
                self.stream()
            except Exception as e:
                self.error = str(e); self.drops += 1; print("[depth camera]", e, flush=True); time.sleep(5)

    def stream(self):
        import pyorbbecsdk as ob
        p, c, decode = ob.Pipeline(), ob.Config(), Jpeg()
        for sensor, w, h, fmt in ((ob.OBSensorType.COLOR_SENSOR, 1280, 720, ob.OBFormat.MJPG), (ob.OBSensorType.DEPTH_SENSOR, 848, 480, ob.OBFormat.Y16)):
            c.enable_stream(p.get_stream_profile_list(sensor).get_video_stream_profile(w, h, fmt, 30))
        align = ob.AlignFilter(align_to_stream=ob.OBStreamType.COLOR_STREAM)
        p.enable_frame_sync(); p.start(c); misses = 0
        try:
            while True:
                fs = p.wait_for_frames(500); fs = align.process(fs) if fs else None
                fs = fs.as_frame_set() if fs else None
                col, dep = (fs.get_color_frame(), fs.get_depth_frame()) if fs else (None, None)
                if col is None or dep is None:
                    misses += 1
                    if misses > 10:
                        raise RuntimeError("no frames")
                    continue
                misses = 0; self.seen += 1
                f, whole = decode(np.frombuffer(col.get_data(), np.uint8))
                if not whole:
                    continue
                if self.k is None:
                    i = p.get_camera_param().rgb_intrinsic; self.k = (i.fx, i.fy, i.cx, i.cy)
                self.depth = np.frombuffer(dep.get_data(), np.uint16).reshape(dep.get_height(), dep.get_width()) * dep.get_depth_scale()
                self.f = self.raw = f; self.t = self.traw = time.time(); self.good += 1
        finally:
            p.stop()

    def point(self, u, v, r=4):
        """Pixel -> (right, down, ahead) in cm from the camera, or None where depth is missing."""
        if self.depth is None or self.k is None:
            return None
        u, v = int(u), int(v); w = self.depth[max(v - r, 0):v + r + 1, max(u - r, 0):u + r + 1]; w = w[w > 0]
        if w.size < 5:
            return None
        z = float(np.median(w)) / 10; fx, fy, cx, cy = self.k
        return [round((u - cx) * z / fx, 1), round((v - cy) * z / fy, 1), round(z, 1)]


class FakeCam:
    """A picture that says what it stands for; everything is 80 cm away."""

    def __init__(self, name):
        import cv2
        self.f = np.full((480, 640, 3), 60, np.uint8); self.drops = self.seen = self.good = 0
        cv2.putText(self.f, f"{name} (simulated)", (40, 240), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
        self.raw = self.f

    t = traw = property(lambda self: time.time())

    def point(self, u, v):
        return [round((float(u) - 320) * 0.16, 1), round((float(v) - 240) * 0.16, 1), 80.0]
