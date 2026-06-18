import os
import cv2
import numpy as np
import time
import threading
from model_utils import predict_face, train_classifier, reload_classifier, FACES_DIR
from tracker import AttendanceTracker

class VideoCamera:
    def __init__(self, tracker: AttendanceTracker):
        self.tracker = tracker
        
        # Load OpenCV's built-in Haar Cascade Face Detector
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        self.face_cascade = cv2.CascadeClassifier(cascade_path)
        if self.face_cascade.empty():
            print("Warning: Failed to load Haar Cascade face detector.")
            
        # Try to initialize physical webcam
        # On macOS, this might require terminal permissions
        self.video = cv2.VideoCapture(0)
        self.is_camera_open = self.video.isOpened()
        
        if not self.is_camera_open:
            print("Warning: Webcam could not be opened. Using simulated placeholder feed.")
            
        # Camera states
        self.is_running = True
        self.lock = threading.Lock()
        
        # Registration states
        self.capture_mode = False
        self.register_id = ""
        self.captured_count = 0
        self.target_capture_count = 20
        self.last_capture_time = 0
        self.is_training = False
        self.training_progress = "Idle"
        
    def __del__(self):
        if hasattr(self, 'video') and self.video.isOpened():
            self.video.release()

    def start_registration(self, student_id):
        """Enable capture mode to register photos of a new student."""
        with self.lock:
            self.register_id = student_id
            self.captured_count = 0
            self.capture_mode = True
            self.training_progress = "Capturing faces..."
            print(f"Started registration capture for student: {student_id}")

    def run_training_in_background(self):
        """Worker thread to run Keras retraining without blocking video stream."""
        self.is_training = True
        self.training_progress = "Training AI model..."
        print(" retrain thread started...")
        success = train_classifier()
        with self.lock:
            self.is_training = False
            if success:
                self.training_progress = "Retraining completed!"
                reload_classifier()
            else:
                self.training_progress = "Training failed."
            # Reset back to inference mode
            self.capture_mode = False
            self.register_id = ""
        print(" retrain thread finished.")

    def get_frame(self):
        """
        Capture a frame, process face detection/recognition/capture,
        draw overlays, and return JPEG bytes.
        """
        success = False
        frame = None
        
        if self.is_camera_open:
            success, frame = self.video.read()
            
        if not success or frame is None:
            # Generate simulated frame if camera is missing (graceful degradation)
            frame = np.zeros((480, 640, 3), dtype=np.uint8)
            # Create a nice dark gradient pattern for placeholder
            for y in range(480):
                color = int(20 + 30 * (y / 480))
                frame[y, :, :] = [color, color, color]
            
            # Draw a simulated web-cam indicator and error notice
            cv2.putText(frame, "Webcam Unavailable (No Permission or in Use)", (30, 220), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 100, 255), 2, cv2.LINE_AA)
            cv2.putText(frame, "Simulation Active - Feed is simulated", (30, 260), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (180, 180, 180), 1, cv2.LINE_AA)
            
            # Simulated blinking red dot
            if int(time.time()) % 2 == 0:
                cv2.circle(frame, (30, 40), 10, (0, 0, 255), -1)
                cv2.putText(frame, "SIM LIVE", (50, 45), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2, cv2.LINE_AA)
            else:
                cv2.putText(frame, "SIM LIVE", (50, 45), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (100, 100, 100), 2, cv2.LINE_AA)
            
            # Simulate a face in simulation mode to allow testing without webcam!
            # We will draw a mock box and label it "Simulation Student" or "Unknown"
            mock_x, mock_y, mock_w, mock_h = 240, 140, 160, 160
            cv2.rectangle(frame, (mock_x, mock_y), (mock_x + mock_w, mock_y + mock_h), (0, 180, 255), 2)
            cv2.putText(frame, "Demo Student", (mock_x, mock_y - 10), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 180, 255), 2, cv2.LINE_AA)
            
            # Track attendance for the demo student
            if not self.capture_mode and not self.is_training:
                self.tracker.update_presence("Demo Student")
                
            # Convert to JPEG bytes
            ret, jpeg = cv2.imencode('.jpg', frame)
            return jpeg.tobytes()
            
        # Flip frame horizontally for natural selfie view
        frame = cv2.flip(frame, 1)
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        # Detect faces
        faces = self.face_cascade.detectMultiScale(
            gray, 
            scaleFactor=1.1, 
            minNeighbors=5, 
            minSize=(60, 60)
        )
        
        current_time = time.time()
        
        with self.lock:
            is_capturing = self.capture_mode and not self.is_training
            current_register_id = self.register_id
            
        for (x, y, w, h) in faces:
            # Draw face bounding box (neon blue/green)
            box_color = (255, 180, 0) if not is_capturing else (0, 255, 0)
            cv2.rectangle(frame, (x, y), (x + w, y + h), box_color, 2)
            
            # Crop face region
            face_crop = frame[y:y+h, x:x+w]
            
            if is_capturing:
                # Limit photo capture interval to 0.25 seconds to gather diverse poses
                if current_time - self.last_capture_time > 0.25:
                    student_dir = os.path.join(FACES_DIR, current_register_id)
                    os.makedirs(student_dir, exist_ok=True)
                    
                    img_path = os.path.join(student_dir, f'face_{self.captured_count}.jpg')
                    # Save the cropped face
                    cv2.imwrite(img_path, face_crop)
                    
                    self.captured_count += 1
                    self.last_capture_time = current_time
                    print(f"Captured {self.captured_count}/{self.target_capture_count} for {current_register_id}")
                    
                    if self.captured_count >= self.target_capture_count:
                        # Reached target photo count, initiate background Keras training
                        with self.lock:
                            self.capture_mode = False  # Exit capture mode
                        threading.Thread(target=self.run_training_in_background).start()
                
                # Draw capture progress overlay
                cv2.putText(frame, f"Capturing: {self.captured_count}/{self.target_capture_count}", 
                            (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2, cv2.LINE_AA)
            else:
                # Inference mode - run face recognition model
                if not self.is_training:
                    name, conf = predict_face(face_crop)
                    
                    if name != "Unknown":
                        # Log presence
                        self.tracker.update_presence(name)
                        label = f"{name} ({int(conf * 100)}%)"
                        text_color = (0, 255, 0)  # Green for recognized
                    else:
                        label = "Unknown"
                        text_color = (0, 0, 255)  # Red for unknown
                        
                    cv2.putText(frame, label, (x, y - 10), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.6, text_color, 2, cv2.LINE_AA)
                                
        # Add visual overlay indicator (LIVE webcam indicator)
        if not self.is_training:
            cv2.circle(frame, (30, 40), 10, (0, 255, 0), -1)
            cv2.putText(frame, "LIVE CAMERA", (50, 45), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2, cv2.LINE_AA)
        else:
            # Blinking yellow training indicator
            color = (0, 180, 255) if int(time.time() * 2) % 2 == 0 else (0, 100, 150)
            cv2.putText(frame, "AI RETRAINING IN PROGRESS...", (30, 45), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2, cv2.LINE_AA)
            
        ret, jpeg = cv2.imencode('.jpg', frame)
        return jpeg.tobytes()
