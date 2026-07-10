# AI-Based Online Exam Cheating Detection System

A production-ready intelligent proctoring system powered by YOLOv11 deep learning.

## Features

- **Live Webcam Monitoring** — Real-time detection via student browser webcam
- **CCTV Footage Analysis** — Upload MP4/AVI videos or connect IP cameras
- **Instant Alert System** — Audio alarm + red overlay + event logging
- **Analytics Dashboard** — Charts, statistics, student-wise reports
- **Admin & Student Auth** — Separate login portals
- **Auto Screenshot** — Saves frame on detection
- **Tab Switch Detection** — Warns when student leaves exam window
- **Fullscreen Enforcement** — Prompts fullscreen during exam

## What it Detects

- Mobile phones / cell phones
- Books, notebooks, paper, cheat sheets
- Multiple persons in frame
- Laptops, tablets, smartwatches, earphones

## Tech Stack

- **Backend**: Python / Flask
- **AI Model**: YOLOv11 (best.pt) via Ultralytics
- **Computer Vision**: OpenCV
- **Frontend**: HTML, CSS (custom dark/neon theme), JavaScript
- **Charts**: Chart.js
- **Storage**: JSON logs + SQLite-compatible

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Place your YOLOv11 model

```
model/best.pt   ← your trained model goes here
```

If `best.pt` is missing, the system falls back to YOLOv8n (demo mode).

### 3. Run the application

```bash
python app.py
```

Open: http://localhost:5000

### 4. Production with Gunicorn

```bash
gunicorn -w 2 -b 0.0.0.0:5000 --timeout 120 app:app
```

## Credentials

### Admin Login
- Username: `admin`
- Password: `admin123`

### Student Login
| Student ID | Password | Name          | Exam       |
|------------|----------|---------------|------------|
| student1   | pass123  | Alice Johnson | Mathematics|
| student2   | pass456  | Bob Smith     | Physics    |
| student3   | pass789  | Carol Davis   | Chemistry  |

Change credentials via environment variables or directly in `app.py`.

## Project Structure

```
cheating-detection-flask/
├── app.py                    # Flask application, all routes
├── utils/
│   └── detection.py          # YOLOv11 detection engine
├── model/
│   └── best.pt               # YOLOv11 trained model
├── static/
│   ├── css/style.css         # Dark neon UI theme
│   ├── js/
│   │   ├── background.js     # Animated particle background
│   │   ├── webcam.js         # Webcam capture & detection
│   │   └── cctv.js           # CCTV upload & stream logic
│   ├── sounds/alert.mp3      # Alert audio (optional)
│   └── screenshots/          # Auto-saved detection frames
├── templates/
│   ├── index.html            # Home page
│   ├── admin_login.html      # Admin auth
│   ├── student_login.html    # Student auth
│   ├── webcam.html           # Live monitoring page
│   ├── cctv.html             # CCTV analysis page
│   └── dashboard.html        # Analytics dashboard
├── logs/
│   └── detections.json       # Detection event log
├── requirements.txt
├── .env                      # Environment config
└── README.md
```

## Routes

| Route               | Description                     |
|--------------------|---------------------------------|
| `/`                | Home / landing page             |
| `/student/login`   | Student authentication          |
| `/admin/login`     | Admin authentication            |
| `/webcam`          | Live webcam monitoring          |
| `/cctv`            | CCTV footage analysis (admin)   |
| `/dashboard`       | Analytics dashboard (admin)     |
| `/detect`          | POST API: run detection on frame|
| `/upload_video`    | POST: upload video for CCTV     |
| `/load_ip_camera`  | POST: connect IP camera         |
| `/video_feed`      | Streaming webcam MJPEG feed     |
| `/cctv_feed`       | Streaming CCTV MJPEG feed       |
| `/api/stats`       | GET: dashboard statistics       |
| `/api/logs`        | GET: detection logs             |
| `/api/clear_logs`  | POST: clear all logs (admin)    |

## Environment Variables (.env)

```
FLASK_APP=app.py
FLASK_ENV=production
SESSION_SECRET=your-secret-key-here
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your-secure-password
PORT=5000
```

## Requirements

- Python 3.9+
- CUDA GPU (optional, for faster inference)
- Webcam access for live monitoring
- Modern browser (Chrome, Firefox, Edge)

## Notes

- The system uses browser `getUserMedia` for webcam access (HTTPS required in production)
- For production deployment, use Gunicorn behind Nginx with HTTPS
- Detection runs on the server side — frames are sent via fetch API
- Logs are stored as JSON in `logs/detections.json`
