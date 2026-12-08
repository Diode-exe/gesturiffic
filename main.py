"""Calculate hand landmarks using MediaPipe Tasks and control mouse with pyautogui.
This version uses the new MediaPipe Tasks API, which has a different structure than the older
Solutions API. Make sure to download the hand_landmarker.task file
from Google's documentation and place it in the same directory as this script."""

import math
import time
import cv2
import mediapipe as mp
from mediapipe.tasks.python import vision
from mediapipe.tasks.python.vision import drawing_utils, drawing_styles
import pyautogui
from version import Version

# ------------------------------------
# Mediapipe Tasks Setup
# ------------------------------------
# Download hand_landmarker.task from Google's documentation
class HandTracker:
    """A simple class to hold the hand tracking model and related options."""
    def __init__(self, model_path="hand_landmarker.task"):
        self.model_path = model_path
        self.ax, self.ay, self.bx, self.by = 0, 0, 0, 0
        self.prev_x, self.prev_y = 0, 0
        self.smooth = 0.25
        self.index_last = self.middle_last = self.pinky_last = False
        self.last_right_click = 0
        self.right_delay = 0.3
        self.screen_w, self.screen_h = pyautogui.size()
        self.cap_w, self.cap_h = self.screen_w // 2, self.screen_h // 2

        self.base_options = mp.tasks.BaseOptions
        self.hand_landmarker = mp.tasks.vision.HandLandmarker
        self.hand_landmarker_options = mp.tasks.vision.HandLandmarkerOptions
        self.vision_running_mode = mp.tasks.vision.RunningMode

        # Create HandLandmarker instance
        options = self.hand_landmarker_options(
            base_options=self.base_options(model_asset_path=self.model_path),
            running_mode=self.vision_running_mode.VIDEO, # Using VIDEO mode for sync loop
            num_hands=1,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5
        )

        self.landmarker = self.hand_landmarker.create_from_options(options)

        self.hand_min = 0.05
        self.hand_max = 0.95

        pyautogui.FAILSAFE = False

    def pinch_index(self, lm, is_already_pinching = False):
        """Detect if index finger is pinching (tip to thumb)"""
        if is_already_pinching:
            return self.pinch_distance(lm, 4, 8) < 0.09 # hysteresis for already pinching
        else:
            return self.pinch_distance(lm, 4, 8) < 0.05
    def pinch_middle(self, lm, is_already_pinching = False):
        """Detect if middle finger is pinching (tip to thumb)"""
        if is_already_pinching:
            return self.pinch_distance(lm, 4, 12) < 0.09 # hysteresis for already pinching
        else:
            return self.pinch_distance(lm, 4, 12) < 0.05
    def pinch_pinky(self, lm, is_already_pinching = False):
        """Detect if pinky finger is pinching (tip to thumb)"""
        if is_already_pinching:
            return self.pinch_distance(lm, 4, 20) < 0.09 # hysteresis for already pinching
        else:
            return self.pinch_distance(lm, 4, 20) < 0.05

    def normalize(self, v):
        """Normalize a value from hand_min-hand_max to 0-1"""
        return (v - self.hand_min) / (self.hand_max - self.hand_min)

    def ease(self, x):
        """Ease function for smooth cursor movement"""
        return x * x * x * (x * (x * 6 - 15) + 10)  # i have less than zero idea what is going on here

    def pinch_distance(self, landmarks, a, b):
        """Calculate distance between two landmarks"""
        self.ax, self.ay = landmarks[a].x, landmarks[a].y
        self.bx, self.by = landmarks[b].x, landmarks[b].y
        return math.hypot(self.bx - self.ax, self.by - self.ay)

class VideoCapture:
    """A simple wrapper around cv2.VideoCapture to set resolution."""
    def __init__(self):
        versioner = Version()
        self.tracking = HandTracker()
        self.version = versioner.version
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.tracking.cap_w)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.tracking.cap_h)

    def video_loop(self):
        while self.cap.isOpened():
            ret, frame = self.cap.read()
            if not ret:
                break

            frame = cv2.flip(frame, 1)
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            # MediaPipe Tasks requires an mp.Image object
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)

            # Calculate timestamp in ms
            timestamp_ms = int(time.time() * 1000)

            # Process frame
            results = self.tracking.landmarker.detect_for_video(mp_image, timestamp_ms)

            for hand_landmarks in results.hand_landmarks:
                drawing_utils.draw_landmarks(
                    image=frame,
                    landmark_list=hand_landmarks,
                    connections=vision.HandLandmarksConnections.HAND_CONNECTIONS,
                    landmark_drawing_spec=drawing_styles.get_default_hand_landmarks_style(),
                    connection_drawing_spec=drawing_styles.get_default_hand_connections_style(),
                )

            if results.hand_landmarks:
                # Results format changed slightly: it's a list of lists of landmarks
                hand_lms = results.hand_landmarks[0]

                # Landmark 0 = base of palm
                raw_x = hand_lms[0].x
                raw_y = hand_lms[0].y

                nx = self.tracking.ease(min(max(self.tracking.normalize(raw_x), 0), 1))
                ny = self.tracking.ease(min(max(self.tracking.normalize(raw_y), 0), 1))

                target_x = nx * self.tracking.screen_w
                target_y = ny * self.tracking.screen_h

                cur_x = self.tracking.prev_x + (target_x - self.tracking.prev_x) * self.tracking.smooth
                cur_y = self.tracking.prev_y + (target_y - self.tracking.prev_y) * self.tracking.smooth

                pyautogui.moveTo(cur_x, cur_y)
                self.tracking.prev_x, self.tracking.prev_y = cur_x, cur_y

                # ------------------------------------
                # Gestures
                # ------------------------------------
                idx_now = self.tracking.pinch_index(hand_lms, self.tracking.index_last)
                mid_now = self.tracking.pinch_middle(hand_lms, self.tracking.middle_last)
                pinky_now = self.tracking.pinch_pinky(hand_lms, self.tracking.pinky_last)
                
                suppress = False

                if idx_now and not self.tracking.index_last and not suppress:
                    suppress = True
                    pyautogui.click()
                    print("Click")

                if mid_now and not self.tracking.middle_last and not suppress:
                    suppress = True
                    pyautogui.mouseDown()
                    print("Drag start")
                elif not mid_now and self.tracking.middle_last and not suppress:
                    suppress = True
                    pyautogui.mouseUp()
                    print("Drag end")

                now = time.time()
                if pinky_now and not self.tracking.pinky_last and now - self.tracking.last_right_click >= self.tracking.right_delay and not suppress:
                    suppress = True
                    pyautogui.rightClick()
                    self.tracking.last_right_click = now
                    print("Right click")

                self.tracking.index_last, self.tracking.middle_last, self.tracking.pinky_last = idx_now, mid_now, pinky_now

            cv2.imshow(f"Gesturiffic {self.version}", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break

        self.tracking.landmarker.close()
        self.cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    capture = VideoCapture()
    print(f"Welcome to Gesturiffic {capture.version}!")
    print("Press 'q' to quit.")
    capture.video_loop()
