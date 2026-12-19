"""Run once on the team PC (needs torch + rfdetr): export RF-DETR Nano to OpenVINO IR.

The cash-register PC then needs only openvino and the files in models/, no torch.
"""

from pathlib import Path

from rfdetr import RFDETRNano

OUT_DIR = Path(__file__).parent / "models"

# shortcut: float model only; INT8 via NNCF (rfdetr export quantization="int8") gave 0 people on an Apple CPU, retry on an Intel PC.
if __name__ == "__main__":
    print(RFDETRNano().export(output_dir=str(OUT_DIR), format="openvino", openvino_static_shape=True))
    print(RFDETRNano().export(output_dir=str(OUT_DIR), format="onnx"))  # for detect.py --device DML (a graphics card)
