import os
import json
import time
from datetime import datetime

# Paths
STUDENTS_CONFIG_PATH = 'data/students.json'
ATTENDANCE_LOG_PATH = 'data/attendance.json'

def load_json(path, default):
    """Load json helper."""
    if os.path.exists(path):
        try:
            with open(path, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error reading JSON file {path}: {e}")
            return default
    return default

def save_json(path, data):
    """Save json helper."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w') as f:
            json.dump(data, f, indent=4)
    except Exception as e:
        print(f"Error writing JSON file {path}: {e}")

class AttendanceTracker:
    def __init__(self):
        self.students = load_json(STUDENTS_CONFIG_PATH, {})
        self.attendance = load_json(ATTENDANCE_LOG_PATH, {})
        self.away_threshold = 15  # seconds to wait before marking a student as "Away"
        
    def register_student(self, student_name):
        """Register a new student with a unique ID."""
        # Convert name to lowercase identifier for directory and mapping, while saving display name
        student_id = student_name.lower().replace(" ", "_")
        
        if student_id not in self.students:
            self.students[student_id] = {
                "id": student_id,
                "name": student_name,
                "registered_at": datetime.now().isoformat()
            }
            save_json(STUDENTS_CONFIG_PATH, self.students)
            print(f"Student '{student_name}' registered successfully.")
        return student_id
        
    def get_students(self):
        """Get list of registered students."""
        return list(self.students.values())

    def update_presence(self, student_name):
        """
        Record that a student was detected.
        Accumulates attendance time if they were seen recently.
        """
        student_id = student_name.lower().replace(" ", "_")
        # Ensure student is in our students record (if registered via backend folders directly)
        if student_id not in self.students:
            self.students[student_id] = {
                "id": student_id,
                "name": student_name,
                "registered_at": datetime.now().isoformat()
            }
            save_json(STUDENTS_CONFIG_PATH, self.students)
            
        current_time = time.time()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Check if they have an attendance record for this session
        if student_id not in self.attendance:
            # First check-in
            self.attendance[student_id] = {
                "id": student_id,
                "name": self.students[student_id]["name"],
                "check_in": now_str,
                "last_seen": now_str,
                "last_seen_epoch": current_time,
                "total_seconds": 0.0,
                "status": "Active"
            }
        else:
            record = self.attendance[student_id]
            last_seen_epoch = record.get("last_seen_epoch", current_time)
            elapsed = current_time - last_seen_epoch
            
            # If they were seen within the away threshold, accumulate the time
            if elapsed <= self.away_threshold:
                record["total_seconds"] += elapsed
                
            record["last_seen"] = now_str
            record["last_seen_epoch"] = current_time
            record["status"] = "Active"
            
        save_json(ATTENDANCE_LOG_PATH, self.attendance)

    def clean_statuses(self):
        """
        Iterate over all attendance records. If a student hasn't been seen
        recently, mark them as 'Away'.
        """
        current_time = time.time()
        updated = False
        
        for student_id, record in self.attendance.items():
            last_seen_epoch = record.get("last_seen_epoch", 0.0)
            elapsed = current_time - last_seen_epoch
            
            if elapsed > self.away_threshold and record["status"] != "Away":
                record["status"] = "Away"
                updated = True
                
        if updated:
            save_json(ATTENDANCE_LOG_PATH, self.attendance)
            
    def get_attendance_records(self):
        """
        Get the current attendance log. Adds calculated 'minutes' for
        easy rendering on the frontend.
        """
        self.clean_statuses()
        records = []
        for student_id, record in self.attendance.items():
            rec_copy = record.copy()
            # Calculate minutes attended as float
            rec_copy["minutes"] = round(record["total_seconds"] / 60.0, 2)
            # Human readable string format (e.g. "2 mins 45s" or "0 mins 5s")
            total_sec_int = int(record["total_seconds"])
            m = total_sec_int // 60
            s = total_sec_int % 60
            if m > 0:
                rec_copy["duration_str"] = f"{m}m {s}s"
            else:
                rec_copy["duration_str"] = f"{s}s"
            records.append(rec_copy)
        return records

    def reset_session(self):
        """Reset the attendance logs for a new class session."""
        self.attendance = {}
        save_json(ATTENDANCE_LOG_PATH, self.attendance)
        print("Attendance session has been reset.")
