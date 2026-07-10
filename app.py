import os
import json
import time
import uuid
import base64
import hashlib
import threading
import datetime
from flask import (Flask, render_template, Response, jsonify, request,
                   redirect, url_for, session, send_from_directory)
from werkzeug.utils import secure_filename
from utils.detection import DetectionEngine

app = Flask(__name__)
app.secret_key = os.environ.get('SESSION_SECRET', 'ai-proctoring-secret-2024')

UPLOAD_FOLDER = 'static/uploads'
SCREENSHOT_FOLDER = 'static/screenshots'
LOGS_FILE = 'logs/detections.json'
STUDENTS_FILE = 'data/students.json'
QP_FOLDER = 'question_papers'
ALLOWED_EXTENSIONS = {'mp4', 'avi', 'mov', 'mkv', 'webm'}
EXAM_SUBJECTS = ['Mathematics', 'Physics', 'Chemistry', 'Computer Science']
SUBJECT_FILE_MAP = {
    'Mathematics': 'mathematics.json',
    'Physics': 'physics.json',
    'Chemistry': 'chemistry.json',
    'Computer Science': 'computer_science.json',
}

for folder in [UPLOAD_FOLDER, SCREENSHOT_FOLDER, 'logs', 'data']:
    os.makedirs(folder, exist_ok=True)

if not os.path.exists(LOGS_FILE):
    with open(LOGS_FILE, 'w') as f:
        json.dump([], f)

if not os.path.exists(STUDENTS_FILE):
    with open(STUDENTS_FILE, 'w') as f:
        json.dump([], f)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024

detection_engine = DetectionEngine()

ADMIN_USERNAME = os.environ.get('ADMIN_USERNAME', 'admin')
ADMIN_PASSWORD = os.environ.get('ADMIN_PASSWORD', 'admin123')


# ─── HELPERS ─────────────────────────────────────────────────────────────────

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def load_students():
    try:
        with open(STUDENTS_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return []


def save_students(students):
    with open(STUDENTS_FILE, 'w') as f:
        json.dump(students, f, indent=2)


def hash_password(pw):
    return hashlib.sha256(pw.encode()).hexdigest()


def find_student(username):
    for s in load_students():
        if s['username'].lower() == username.lower():
            return s
    return None


def load_logs():
    try:
        with open(LOGS_FILE, 'r') as f:
            return json.load(f)
    except Exception:
        return []


def save_log(entry):
    logs = load_logs()
    logs.append(entry)
    with open(LOGS_FILE, 'w') as f:
        json.dump(logs, f, indent=2)


def load_question_paper(subject):
    fname = SUBJECT_FILE_MAP.get(subject)
    if not fname:
        return None
    path = os.path.join(QP_FOLDER, fname)
    if not os.path.exists(path):
        return None
    with open(path, 'r') as f:
        return json.load(f)


def require_admin(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated


def require_student(f):
    from functools import wraps
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('student_logged_in'):
            return redirect(url_for('student_login'))
        return f(*args, **kwargs)
    return decorated


# ─── PUBLIC ROUTES ────────────────────────────────────────────────────────────

@app.route('/')
def index():
    student_count = len(load_students())
    return render_template('index.html', student_count=student_count)


# ─── STUDENT REGISTRATION ─────────────────────────────────────────────────────

@app.route('/student/register', methods=['GET', 'POST'])
def student_register():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        roll_number = request.form.get('roll_number', '').strip()
        department = request.form.get('department', '').strip()
        exam = request.form.get('exam', '')

        errors = []
        if not all([name, username, email, password, roll_number, department, exam]):
            errors.append('All fields are required.')
        if len(password) < 6:
            errors.append('Password must be at least 6 characters.')
        if password != confirm:
            errors.append('Passwords do not match.')
        if exam not in EXAM_SUBJECTS:
            errors.append('Please select a valid exam subject.')
        if find_student(username):
            errors.append(f'Username "{username}" is already taken.')

        students = load_students()
        if any(s.get('email', '').lower() == email.lower() for s in students):
            errors.append('An account with this email already exists.')
        if any(s.get('roll_number', '').upper() == roll_number.upper() for s in students):
            errors.append('This roll number is already registered.')

        if errors:
            return render_template('student_register.html',
                                   errors=errors, subjects=EXAM_SUBJECTS,
                                   form=request.form)

        new_student = {
            'id': 'STU' + str(uuid.uuid4())[:8].upper(),
            'username': username,
            'password': hash_password(password),
            'name': name,
            'email': email,
            'exam': exam,
            'roll_number': roll_number.upper(),
            'department': department,
            'registered_at': datetime.datetime.now().isoformat()
        }
        students.append(new_student)
        save_students(students)

        return render_template('student_register.html',
                               success=True,
                               student_id=new_student['id'],
                               subjects=EXAM_SUBJECTS)

    return render_template('student_register.html', subjects=EXAM_SUBJECTS)


# ─── STUDENT LOGIN ────────────────────────────────────────────────────────────

@app.route('/student/login', methods=['GET', 'POST'])
def student_login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        student = find_student(username)
        stored_pw = student.get('password', '') if student else ''

        # Support both plain-text passwords (seed data) and hashed ones
        pw_ok = (stored_pw == password) or (stored_pw == hash_password(password))

        if student and pw_ok:
            session['student_logged_in'] = True
            session['student_id'] = student['id']
            session['student_name'] = student['name']
            session['exam_name'] = student['exam']
            session['roll_number'] = student.get('roll_number', '')
            return redirect(url_for('exam_page'))
        return render_template('student_login.html',
                               error='Invalid username or password.')

    return render_template('student_login.html')


# ─── EXAM PAGE (Question paper + webcam) ──────────────────────────────────────

@app.route('/exam')
@require_student
def exam_page():
    subject = session.get('exam_name', 'Mathematics')
    paper = load_question_paper(subject)
    return render_template('exam.html',
                           student_name=session.get('student_name', ''),
                           roll_number=session.get('roll_number', ''),
                           exam_name=subject,
                           paper=paper)


# ─── WEBCAM ONLY (legacy) ─────────────────────────────────────────────────────

@app.route('/webcam')
@require_student
def webcam():
    return redirect(url_for('exam_page'))


# ─── ADMIN ROUTES ─────────────────────────────────────────────────────────────

@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            session['admin_name'] = 'Administrator'
            return redirect(url_for('dashboard'))
        return render_template('admin_login.html', error='Invalid credentials')
    return render_template('admin_login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))


@app.route('/cctv')
@require_admin
def cctv():
    return render_template('cctv.html')


@app.route('/dashboard')
@require_admin
def dashboard():
    logs = load_logs()
    students = load_students()
    total_alerts = len(logs)

    detection_counts = {}
    for log in logs:
        obj = log.get('detected_object', 'Unknown')
        detection_counts[obj] = detection_counts.get(obj, 0) + 1

    hourly_data = {}
    for log in logs:
        try:
            ts = log.get('timestamp', '')
            hour = ts[:13] if len(ts) >= 13 else 'Unknown'
            hourly_data[hour] = hourly_data.get(hour, 0) + 1
        except Exception:
            pass

    student_alerts = {}
    for log in logs:
        name = log.get('student_name', log.get('student_id', 'Unknown'))
        student_alerts[name] = student_alerts.get(name, 0) + 1

    recent_logs = sorted(logs, key=lambda x: x.get('timestamp', ''), reverse=True)[:50]

    return render_template('dashboard.html',
                           total_alerts=total_alerts,
                           detection_counts=detection_counts,
                           hourly_data=hourly_data,
                           student_alerts=student_alerts,
                           recent_logs=recent_logs,
                           total_students=len(students),
                           students=students)


@app.route('/admin/students')
@require_admin
def admin_students():
    students = load_students()
    return render_template('admin_students.html', students=students)


@app.route('/admin/students/delete/<student_id>', methods=['POST'])
@require_admin
def delete_student(student_id):
    students = [s for s in load_students() if s['id'] != student_id]
    save_students(students)
    return redirect(url_for('admin_students'))


# ─── VIDEO / DETECTION STREAMS ────────────────────────────────────────────────

@app.route('/video_feed')
def video_feed():
    def generate():
        for frame_bytes in detection_engine.generate_webcam_frames():
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/cctv_feed')
def cctv_feed():
    def generate():
        for frame_bytes in detection_engine.generate_cctv_frames():
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
    return Response(generate(), mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/detect', methods=['POST'])
def detect():
    import numpy as np
    import cv2
    data = request.get_json()
    image_data = data.get('image', '')
    student_id = session.get('student_id', 'unknown')

    if not image_data:
        return jsonify({'detections': [], 'alert': False})
    if ',' in image_data:
        image_data = image_data.split(',')[1]

    try:
        img_bytes = base64.b64decode(image_data)
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is None:
            return jsonify({'detections': [], 'alert': False})
    except Exception:
        return jsonify({'detections': [], 'alert': False})

    detections, annotated_frame, alert = detection_engine.detect_frame(frame)

    if alert and detections:
        screenshot_name = f"screenshot_{int(time.time())}.jpg"
        screenshot_path = os.path.join(SCREENSHOT_FOLDER, screenshot_name)
        cv2.imwrite(screenshot_path, annotated_frame)
        for det in detections:
            save_log({
                'timestamp': datetime.datetime.now().isoformat(),
                'student_id': student_id,
                'student_name': session.get('student_name', 'Unknown'),
                'roll_number': session.get('roll_number', ''),
                'exam': session.get('exam_name', ''),
                'detected_object': det['label'],
                'confidence': det['confidence'],
                'screenshot': screenshot_name
            })

    _, buffer = cv2.imencode('.jpg', annotated_frame)
    annotated_b64 = base64.b64encode(buffer).decode('utf-8')
    return jsonify({'detections': detections, 'alert': alert,
                    'annotated_image': annotated_b64})


@app.route('/upload_video', methods=['POST'])
def upload_video():
    if 'video' not in request.files:
        return jsonify({'success': False, 'error': 'No file uploaded'})
    file = request.files['video']
    if file.filename == '':
        return jsonify({'success': False, 'error': 'No file selected'})
    if file and allowed_file(file.filename):
        filename = secure_filename(file.filename)
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        detection_engine.load_video(filepath)
        return jsonify({'success': True, 'filename': filename})
    return jsonify({'success': False, 'error': 'Invalid file type'})


@app.route('/load_ip_camera', methods=['POST'])
def load_ip_camera():
    data = request.get_json()
    ip_url = data.get('url', '')
    if ip_url:
        detection_engine.load_ip_camera(ip_url)
        return jsonify({'success': True})
    return jsonify({'success': False, 'error': 'No URL provided'})


# ─── API ENDPOINTS ────────────────────────────────────────────────────────────

@app.route('/api/stats')
def api_stats():
    logs = load_logs()
    students = load_students()
    today = datetime.date.today().isoformat()
    today_alerts = sum(1 for l in logs if l.get('timestamp', '').startswith(today))
    detection_counts = {}
    for log in logs:
        obj = log.get('detected_object', 'Unknown')
        detection_counts[obj] = detection_counts.get(obj, 0) + 1
    return jsonify({
        'total_alerts': len(logs),
        'today_alerts': today_alerts,
        'detection_counts': detection_counts,
        'total_students': len(students)
    })


@app.route('/api/logs')
def api_logs():
    return jsonify(load_logs()[-100:])


@app.route('/api/students')
@require_admin
def api_students():
    students = load_students()
    safe = [{k: v for k, v in s.items() if k != 'password'} for s in students]
    return jsonify(safe)


@app.route('/api/clear_logs', methods=['POST'])
def clear_logs():
    if not session.get('admin_logged_in'):
        return jsonify({'success': False, 'error': 'Unauthorized'})
    with open(LOGS_FILE, 'w') as f:
        json.dump([], f)
    return jsonify({'success': True})


@app.route('/api/detection_status')
def detection_status():
    return jsonify(detection_engine.get_status())


@app.route('/api/question_paper/<subject>')
@require_student
def get_question_paper(subject):
    paper = load_question_paper(subject)
    if paper:
        return jsonify(paper)
    return jsonify({'error': 'Question paper not found'}), 404


@app.route('/screenshots/<filename>')
def serve_screenshot(filename):
    return send_from_directory(SCREENSHOT_FOLDER, filename)


@app.route('/stop_webcam', methods=['POST'])
def stop_webcam():
    detection_engine.stop_webcam()
    return jsonify({'success': True})


@app.route('/stop_cctv', methods=['POST'])
def stop_cctv():
    detection_engine.stop_cctv()
    return jsonify({'success': True})


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False, threaded=True)
