#!/usr/bin/env python
# -*- coding: UTF-8 -*-
from collections import Counter

from openpyxl import Workbook


def generate_inspection_report_excel(results_list: list, save_path: str, task_name: str = "巡检报告") -> str:
    """
    巡检报告版（偏汇总展示）：
    - 首页：任务信息、总量统计、类别统计
    - 典型样本：按置信度排序的 Top 缺陷图片
    - 明细：保留必要追溯字段
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "巡检报告"

    all_counter = Counter()
    total_defects = 0
    for item in results_list:
        dets = item.get("detections", [])
        all_counter.update([d["class"] for d in dets])
        total_defects += len(dets)

    ws.append(["巡检任务名称", task_name])
    ws.append(["图片总数", len(results_list)])
    ws.append(["缺陷总数", total_defects])
    ws.append([])
    ws.append(["缺陷类别", "数量"])
    for cls, cnt in all_counter.items():
        ws.append([cls, cnt])

    top_ws = wb.create_sheet("典型缺陷样本")
    top_ws.append(["排名", "文件名", "缺陷类别", "置信度", "缺陷总数"])
    ranked = []
    for item in results_list:
        dets = item.get("detections", [])
        if not dets:
            continue
        best = max(dets, key=lambda x: float(x.get("conf", 0)))
        ranked.append(
            {
                "filename": item.get("filename", ""),
                "class": best.get("class", ""),
                "conf": float(best.get("conf", 0)),
                "count": len(dets),
            }
        )
    ranked.sort(key=lambda x: x["conf"], reverse=True)
    for i, r in enumerate(ranked[:20], 1):
        top_ws.append([i, r["filename"], r["class"], round(r["conf"], 4), r["count"]])

    detail_ws = wb.create_sheet("巡检明细")
    detail_ws.append(["文件名", "缺陷总数", "平均置信度", "缺陷类别详情"])
    for item in results_list:
        cls_counter = Counter([d["class"] for d in item.get("detections", [])])
        summary = ",".join([f"{k}:{v}" for k, v in cls_counter.items()]) if cls_counter else "无缺陷"
        detail_ws.append([item["filename"], item["defect_count"], round(item["avg_conf"], 4), summary])

    wb.save(save_path)
    return save_path
