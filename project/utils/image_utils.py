#!/usr/bin/env python
# -*- coding: UTF-8 -*-
import cv2
import numpy as np


def resize_keep_ratio(img: np.ndarray, target_h: int):
    if img is None or img.size == 0:
        return img
    scale = target_h / img.shape[0]
    return cv2.resize(img, (0, 0), fx=scale, fy=scale)


def highlight_bbox(image: np.ndarray, bbox, color=(0, 0, 255), thickness=4):
    x1, y1, x2, y2 = [int(v) for v in bbox]
    out = image.copy()
    cv2.rectangle(out, (x1, y1), (x2, y2), color, thickness)
    return out


def overlay_pseudo_heatmap(image: np.ndarray, detections: list[dict], base_alpha: float = 0.22):
    """
    伪热力图叠加：在每个 bbox 区域填充半透明色块，透明度随置信度变化。
    - 不依赖 Grad-CAM，不改模型，展示效果稳定。
    detections: [{'bbox':[x1,y1,x2,y2], 'conf':0.9, ...}, ...]
    """
    if image is None or image.size == 0:
        return image
    out = image.copy()
    h, w = out.shape[0], out.shape[1]
    for d in detections or []:
        bbox = d.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        x1, y1, x2, y2 = [int(v) for v in bbox]
        x1 = max(0, min(w - 1, x1))
        x2 = max(0, min(w - 1, x2))
        y1 = max(0, min(h - 1, y1))
        y2 = max(0, min(h - 1, y2))
        if x2 <= x1 or y2 <= y1:
            continue
        conf = float(d.get("conf", 0.0))
        alpha = max(0.08, min(0.55, base_alpha + conf * 0.35))
        roi = out[y1:y2, x1:x2]
        overlay = roi.copy()
        overlay[:, :] = (0, 0, 255)
        roi[:] = cv2.addWeighted(overlay, alpha, roi, 1 - alpha, 0)
    return out


def overlay_soft_heatmap(
    image: np.ndarray,
    detections: list[dict],
    alpha: float = 0.28,
):
    """
    柔和热力图叠加：
    - 在每个检测框区域生成高斯响应，不是整块纯色覆盖
    - 多目标可叠加，最后统一归一化并上色
    """
    if image is None or image.size == 0:
        return image
    if not detections:
        return image.copy()

    h, w = image.shape[:2]
    heat = np.zeros((h, w), dtype=np.float32)

    for d in detections:
        bbox = d.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        x1, y1, x2, y2 = [int(v) for v in bbox]
        x1 = max(0, min(w - 1, x1))
        x2 = max(0, min(w - 1, x2))
        y1 = max(0, min(h - 1, y1))
        y2 = max(0, min(h - 1, y2))
        if x2 <= x1 or y2 <= y1:
            continue

        conf = float(d.get("conf", 0.5))
        roi_w = max(2, x2 - x1)
        roi_h = max(2, y2 - y1)

        xs = np.linspace(-1.0, 1.0, roi_w, dtype=np.float32)
        ys = np.linspace(-1.0, 1.0, roi_h, dtype=np.float32)
        xx, yy = np.meshgrid(xs, ys)
        sigma = 0.45
        gauss = np.exp(-((xx * xx + yy * yy) / (2 * sigma * sigma))).astype(np.float32)
        heat[y1:y2, x1:x2] += gauss * max(0.2, conf)

    maxv = float(heat.max())
    if maxv <= 1e-6:
        return image.copy()

    heat = np.clip(heat / maxv, 0.0, 1.0)
    heat_u8 = (heat * 255).astype(np.uint8)
    color = cv2.applyColorMap(heat_u8, cv2.COLORMAP_JET)

    out = image.copy()
    mask = heat_u8 > 0
    out[mask] = cv2.addWeighted(color[mask], alpha, out[mask], 1.0 - alpha, 0)
    return out


def enhance_bbox_visibility(image: np.ndarray, detections: list[dict], selected_idx: int = -1):
    """
    检测框可视化增强：
    - 小框自动加粗并添加中心点标记
    - 每个目标绘制序号，便于与右侧列表联动查看
    """
    if image is None or image.size == 0:
        return image
    out = image.copy()
    h, w = out.shape[:2]
    base_thick = max(2, int(round(min(h, w) / 260)))
    for i, d in enumerate(detections or []):
        bbox = d.get("bbox")
        if not bbox or len(bbox) != 4:
            continue
        x1, y1, x2, y2 = [int(v) for v in bbox]
        x1 = max(0, min(w - 1, x1))
        y1 = max(0, min(h - 1, y1))
        x2 = max(0, min(w - 1, x2))
        y2 = max(0, min(h - 1, y2))
        if x2 <= x1 or y2 <= y1:
            continue

        bw, bh = x2 - x1, y2 - y1
        is_tiny = (bw < 28 or bh < 28)
        color = (0, 0, 255) if i == selected_idx else (255, 120, 0)
        thick = base_thick + (1 if is_tiny else 0) + (1 if i == selected_idx else 0)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, thick)

        # 小框额外加中心点，避免“看不到”
        if is_tiny:
            cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
            cv2.circle(out, (cx, cy), 4 + (1 if i == selected_idx else 0), color, -1)

        # 编号标签，便于与表格行对应
        label = f"#{i + 1}"
        ty = y1 - 8 if y1 - 8 > 10 else y1 + 16
        cv2.putText(out, label, (x1, ty), cv2.FONT_HERSHEY_SIMPLEX, 0.52, color, 2, cv2.LINE_AA)
    return out
