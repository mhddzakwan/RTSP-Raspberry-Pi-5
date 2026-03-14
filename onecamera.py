import cv2
import threading
import time
import os
from flask import Flask, Response

# Opsi FFmpeg untuk memperkuat decoder terhadap frame korup
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp|err_detect;ignore_err"

app = Flask(__name__)

# URL RTSP Tapo C100 Anda
RTSP_URL = 'rtsp://camera1:12345678@192.168.0.168:554/stream2'

class VideoStream:
    def __init__(self, src):
        self.src = src
        self.cap = cv2.VideoCapture(src, cv2.CAP_FFMPEG)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self.grabbed, self.frame = self.cap.read()
        self.started = False
        self.read_lock = threading.Lock()

    def start(self):
        if self.started: return self
        self.started = True
        self.thread = threading.Thread(target=self.update, args=(), daemon=True)
        self.thread.start()
        return self

    def update(self):
        while self.started:
            try:
                grabbed, frame = self.cap.read()
                # VALIDASI FRAME: Pastikan frame tidak None, memiliki data, dan tidak rusak
                if grabbed and frame is not None and frame.size > 0:
                    with self.read_lock:
                        self.grabbed = grabbed
                        self.frame = frame
                else:
                    # Reset koneksi jika gagal membaca frame
                    self.cap.release()
                    time.sleep(1)
                    self.cap = cv2.VideoCapture(self.src, cv2.CAP_FFMPEG)
            except Exception as e:
                print(f"Decoder error: {e}")
                time.sleep(1)

    def read(self):
        with self.read_lock:
            if self.frame is not None:
                return self.grabbed, self.frame.copy()
            return False, None

    def stop(self):
        self.started = False
        self.thread.join()
        self.cap.release()

# Inisialisasi stream
vstream = VideoStream(RTSP_URL).start()

def generate_frames():
    fps = 0
    frame_count = 0
    start_time = time.time()
    prev_time = 0

    while True:
        success, frame = vstream.read()
        if not success or frame is None:
            continue
        
        # Hitung FPS berdasarkan durasi per 1 detik
        frame_count += 1
        curr_time = time.time()
        elapsed_time = curr_time - start_time
        
        if elapsed_time >= 1.0: # Update nilai FPS setiap 1 detik
            fps = frame_count / elapsed_time
            frame_count = 0
            start_time = curr_time
        
        # Gambar teks FPS
        cv2.putText(frame, f"FPS: {fps:.1f}", (20, 40), 
                    cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        # 4. Encode ke JPEG
        ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
        
        if not ret:
            continue
            
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
        
@app.route('/')
def index():
    return """
    <html>
      <body style="background:#111; color:#fff; text-align:center;">
        <h1>Sistem Monitoring APD (YOLOv11)</h1>
        <img src="/video_feed" style="border:3px solid #555; max-width:90%">
      </body>
    </html>
    """

@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == "__main__":
    # Jalankan di port 8000 agar bisa diakses via browser
    app.run(host='0.0.0.0', port=8000, threaded=True, debug=False)
