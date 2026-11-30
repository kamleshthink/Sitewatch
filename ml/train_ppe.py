"""Train the PPE detector. Run on a GPU (e.g. Google Colab):  python train_ppe.py --epochs 100"""
import argparse

from ultralytics import YOLO

DATA = "https://github.com/ultralytics/assets/releases/download/v0.0.0/construction-ppe.zip"

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default=DATA, help="dataset URL, folder or data.yaml")
    p.add_argument("--model", default="yolo26n.pt")
    p.add_argument("--epochs", type=int, default=100)
    p.add_argument("--imgsz", type=int, default=640)
    a = p.parse_args()
    model = YOLO(a.model)
    model.train(data=a.data, epochs=a.epochs, imgsz=a.imgsz)
    print(model.val())
