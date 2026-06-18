import os
from flask import Flask, render_template, Response, request, jsonify
from tracker import AttendanceTracker
from camera import VideoCamera
from model_utils import load_classifier_for_inference

app = Flask(__name__)

# Initialize tracker and camera
tracker = AttendanceTracker()
camera = VideoCamera(tracker)

# Pre-load classifier if it exists
load_classifier_for_inference()

@app.route('/')
def index():
    """Render the dashboard page."""
    return render_template('index.html')

def gen(camera_obj):
    """Video streaming generator function."""
    while True:
        try:
            frame = camera_obj.get_frame()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n\r\n')
        except Exception as e:
            print(f"Error in video generator: {e}")
            break

@app.route('/video_feed')
def video_feed():
    """Video streaming route. Put this in the src attribute of an img tag."""
    return Response(gen(camera),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/api/students', methods=['GET'])
def get_students():
    """Get all registered students."""
    return jsonify(tracker.get_students())

@app.route('/api/attendance', methods=['GET'])
def get_attendance():
    """Get the current session attendance records."""
    return jsonify(tracker.get_attendance_records())

@app.route('/api/register', methods=['POST'])
def register_student():
    """Trigger student registration and capture mode."""
    data = request.json or {}
    name = data.get('name', '').strip()
    
    if not name:
        return jsonify({"success": False, "message": "Student name cannot be empty"}), 400
        
    # Check if name is alphanumeric/whitespace
    clean_name = "".join(c for c in name if c.isalnum() or c.isspace())
    if not clean_name:
        return jsonify({"success": False, "message": "Invalid student name"}), 400
        
    student_id = tracker.register_student(clean_name)
    
    # Start capturing frames for this student
    camera.start_registration(student_id)
    
    return jsonify({
        "success": True, 
        "student_id": student_id,
        "message": f"Started capturing face frames for '{clean_name}'. Please look at the camera."
    })

@app.route('/api/session/reset', methods=['POST'])
def reset_session():
    """Reset the current attendance session."""
    tracker.reset_session()
    return jsonify({"success": True, "message": "Attendance session reset successfully"})

@app.route('/api/status', methods=['GET'])
def get_status():
    """Get camera and training/capture status."""
    with camera.lock:
        status_data = {
            "camera_active": camera.is_camera_open,
            "capture_mode": camera.capture_mode,
            "register_id": camera.register_id,
            "captured_count": camera.captured_count,
            "target_capture_count": camera.target_capture_count,
            "is_training": camera.is_training,
            "training_progress": camera.training_progress
        }
    return jsonify(status_data)

if __name__ == '__main__':
    # Run server locally on port 5001 (to avoid conflict with AirPlay Receiver on port 5000 on macOS Monterey+)
    app.run(host='0.0.0.0', port=5001, debug=False, threaded=True)
