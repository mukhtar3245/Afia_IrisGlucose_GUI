import tkinter as tk
from tkinter import ttk, messagebox
import cv2
from PIL import Image, ImageTk
import os
from datetime import datetime
import boto3
from botocore.exceptions import ClientError

S3_BUCKET = "irisimaging"
REGION = "us-east-1"
DYNAMODB_TABLE = "patient_image"

s3 = boto3.client('s3', region_name=REGION)
dynamodb = boto3.resource('dynamodb', region_name=REGION)
table = dynamodb.Table(DYNAMODB_TABLE)


class CameraGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Iris Image / Glucose Reading GUI")
        self.cap = None
        self.running = False
        self.frame = None

        self.preview_label = ttk.Label(root)
        self.preview_label.grid(row=0, column=0, columnspan=3, padx=8, pady=8)

        ttk.Label(root, text="Patient ID: ").grid(row=1, column=0, sticky="e")
        self.patient_id_var = tk.StringVar()
        self.patient_id_entry = ttk.Entry(root, textvariable=self.patient_id_var, width=30)
        self.patient_id_entry.grid(row=1, column=1, sticky="w")

        ttk.Label(root, text="Reading: ").grid(row=2, column=0, sticky="e")
        self.reading_var = tk.StringVar()
        self.reading_entry = ttk.Entry(root, textvariable=self.reading_var, width=30)
        self.reading_entry.grid(row=2, column=1, sticky="w")

        self.start_btn = ttk.Button(root, text="Start Camera", command=self.start_camera)
        self.start_btn.grid(row=3, column=0, pady=10)

        self.capture_btn = ttk.Button(root, text="Capture & Upload", command=self.capture_image, state="disabled")
        self.capture_btn.grid(row=3, column=1, pady=10)

        self.stop_btn = ttk.Button(root, text="Stop Camera", command=self.stop_camera, state="disabled")
        self.stop_btn.grid(row=3, column=2, pady=10)

        self.status_var = tk.StringVar(value="Idle")
        ttk.Label(root, textvariable=self.status_var).grid(row=4, column=0, columnspan=3, pady=5)

    def start_camera(self):
        if self.cap is not None:
            return

        self.cap = cv2.VideoCapture(0)
        if not self.cap.isOpened():
            messagebox.showerror("Error", "Could not open camera")
            return

        self.running = True
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        self.capture_btn.config(state="normal")
        self.status_var.set("Camera running")
        self.update_frame()

    def update_frame(self):
        if not self.running:
            return

        ret, frame = self.cap.read()
        if not ret:
            self.status_var.set("Failed to read from camera")
            return

        self.frame = frame
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = Image.fromarray(rgb)
        img = img.resize((640, 480))
        imgtk = ImageTk.PhotoImage(img)

        self.preview_label.imgtk = imgtk
        self.preview_label.configure(image=imgtk)

        self.root.after(20, self.update_frame)

    def stop_camera(self):
        self.running = False
        if self.cap:
            self.cap.release()
            self.cap = None

        self.preview_label.configure(image="")
        self.status_var.set("Camera stopped")
        self.start_btn.config(state="normal")
        self.capture_btn.config(state="disabled")
        self.stop_btn.config(state="disabled")

    def capture_image(self):
        print("capture_image called")
        if self.frame is None:
            messagebox.showwarning("Warning", "No frame available to capture")
            return

        patient_id = int(self.patient_id_var.get().strip())
        reading = self.reading_var.get().strip()

        if not patient_id:
            messagebox.showwarning("Warning", "Please enter Patient ID")
            return

        timestamp = int(datetime.now().strftime("%Y%m%d%H%M%S"))
        filename = f"{patient_id}_{timestamp}.jpg"
        cv2.imwrite(filename, self.frame)

        try:
            print(f"Uploading {filename} to S3...")
            s3.upload_file(filename, S3_BUCKET, filename)
            print("S3 upload successful")
        except ClientError as e:
            print("S3 upload error:", e)
            messagebox.showerror("S3 Upload Error", str(e))
            return

        try:
            print("Inserting record into DynamoDB...")
            table.put_item(
                Item={
                    "patient_id": patient_id,
                    "timestamp": timestamp,
                    "reading": reading,
                    "s3_key": f"s3://{S3_BUCKET}/{filename}",
                    "upload_time": datetime.now().isoformat()
                }
            )
            print("DynamoDB insert successful")
        except ClientError as e:
            print("DynamoDB insert error:", e)
            messagebox.showerror("DynamoDB Error", str(e))
            return

        os.remove(filename)
        self.status_var.set(f"Uploaded for patient {patient_id}")
        messagebox.showinfo("Success", f"Image uploaded for patient {patient_id}")


def main():
    root = tk.Tk()
    app = CameraGUI(root)
    root.protocol("WM_DELETE_WINDOW", lambda: (app.stop_camera(), root.quit()))
    root.mainloop()


if __name__ == "__main__":
    main()