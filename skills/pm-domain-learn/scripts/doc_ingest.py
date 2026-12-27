#!/usr/bin/env python3
"""
PM-OS 多格式旧资料学习与缺陷诊断引擎（零第三方依赖）
支持输入单个文件或整个文件夹，原生解析：
  - Word (.docx) / Excel (.xlsx) / PowerPoint (.pptx) / XMind (.xmind)
  - Markdown / TXT / HTML / CSV / YAML / JSON / SQL / TS / TSX / Vue / Python
  - 对 PDF 与图片文件诚实判定是否含可提取文本（纯扫描 PDF/截图显式标为需视觉读取，绝不瞎编）

输出：
  1. 详尽《资料学习与缺陷诊断报告》（5 个固定板块：解析明细 / 已学资产 / 未学成与盲区 / 闭环诊断建议 / 补充资料清单）
  2. 可选导出结构化学习知识骨架 YAML（--out-knowledge）与提取 JSON（--json-out）
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Tuple

_SELF_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = _SELF_DIR.parent.parent.parent
_YAML_DIR = PLUGIN_ROOT / "skills" / "pm-prd" / "scripts"
if str(_SELF_DIR) not in sys.path:
    sys.path.insert(0, str(_SELF_DIR))
try:
    from yaml_lite import dumps_yaml
except ImportError:
    if str(_YAML_DIR) not in sys.path:
        sys.path.insert(0, str(_YAML_DIR))
    from yaml_lite import dumps_yaml

_MAX_ZIP_ENTRY_BYTES = 20 * 1024 * 1024
_MAX_ZIP_TOTAL_BYTES = 50 * 1024 * 1024
_MAX_ZLIB_INFLATE_BYTES = 10 * 1024 * 1024


def _safe_zip_read(zf: zipfile.ZipFile, name: str, budget: List[int]) -> bytes:
    """带单条目与累计解压上限的安全 ZIP 读取，防止 OOM 压缩炸弹。"""
    info = zf.getinfo(name)
    if info.file_size > _MAX_ZIP_ENTRY_BYTES:
        raise ValueError(f"压缩包条目过大（>{_MAX_ZIP_ENTRY_BYTES // (1024 * 1024)}MB）: {name}")
    data = zf.read(name)
    budget[0] += len(data)
    if budget[0] > _MAX_ZIP_TOTAL_BYTES:
        raise ValueError(f"压缩包累计解压超限（>{_MAX_ZIP_TOTAL_BYTES // (1024 * 1024)}MB）")
    return data

IGNORE_DIRS = {".git", "node_modules", "__pycache__", "dist", "build", ".next", ".venv", "venv", ".pm-os-snapshots"}
TEXT_EXTS = {".md", ".txt", ".csv", ".tsv", ".yaml", ".yml", ".json", ".sql", ".ts", ".tsx", ".js", ".jsx", ".vue", ".py", ".go", ".java"}
HTML_EXTS = {".html", ".htm"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}


class _HtmlTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self.parts: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, str | None]]) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in ("script", "style", "noscript"):
            self._skip = False
        elif tag.lower() in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "br"):
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def _col_letters_to_idx(ref: str) -> int:
    letters = "".join(ch for ch in ref if ch.isalpha()).upper()
    idx = 0
    for ch in letters:
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return max(0, idx - 1)


def _xlsx_sheet_entries(zf: zipfile.ZipFile) -> List[Tuple[str, str]]:
    """优先按 workbook.xml/relationship 解析真实表名；关系缺失时回退数字序 sheetN。"""
    names = set(zf.namelist())
    rels: Dict[str, str] = {}
    try:
        rel_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        for rel in rel_root:
            rid = rel.attrib.get("Id") or ""
            target = rel.attrib.get("Target") or ""
            if not rid or not target:
                continue
            if target.startswith("/"):
                resolved = target.lstrip("/")
            else:
                resolved = posixpath.normpath(posixpath.join("xl", target))
            if resolved in names:
                rels[rid] = resolved
    except Exception:
        rels = {}

    entries: List[Tuple[str, str]] = []
    sheet_names: List[str] = []
    try:
        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        for sheet in wb_root.iter():
            if not (sheet.tag.endswith("}sheet") or sheet.tag == "sheet"):
                continue
            name = sheet.attrib.get("name") or ""
            sheet_names.append(name)
            rid = ""
            for attr_k, attr_v in sheet.attrib.items():
                if attr_k == "r:id" or attr_k.endswith("}id"):
                    rid = attr_v
                    break
            target = rels.get(rid)
            if target:
                entries.append((target, name or Path(target).stem))
    except Exception:
        entries = []

    if entries:
        def _sheet_num(item: Tuple[str, str]) -> int:
            m = re.search(r"sheet(\d+)\.xml$", item[0])
            return int(m.group(1)) if m else 999999
        entries.sort(key=_sheet_num)
        return entries

    fallback = [
        n for n in zf.namelist()
        if re.match(r"^xl/worksheets/sheet\d+\.xml$", n)
    ]
    fallback.sort(key=lambda n: int(re.search(r"sheet(\d+)\.xml$", n).group(1)))
    if len(sheet_names) == len(fallback):
        return [(n, sheet_names[i] or Path(n).stem) for i, n in enumerate(fallback)]
    return [(n, Path(n).stem) for n in fallback]


def _extract_docx(path: Path) -> str:
    lines: List[str] = []
    budget = [0]
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return ""
        root = ET.fromstring(_safe_zip_read(zf, "word/document.xml", budget))
        ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        body = root.find(f"{ns}body")
        # 只遍历 w:body 顶层子节点：表格内 w:p 只通过 w:tr/w:tc 输出一次，避免段落与表格各遍历一次造成重复。
        for block in (list(body) if body is not None else list(root)):
            if block.tag == f"{ns}p":
                texts = [t.text for t in block.iter(f"{ns}t") if t.text]
                joined = "".join(texts).strip()
                if joined:
                    lines.append(joined)
            elif block.tag == f"{ns}tbl":
                for tr in block.findall(f"{ns}tr"):
                    cells = []
                    for tc in tr.findall(f"{ns}tc"):
                        ctexts = [t.text for t in tc.iter(f"{ns}t") if t.text]
                        cells.append("".join(ctexts).strip())
                    if any(cells):
                        lines.append(" | ".join(cells))
    return "\n".join(lines)


def _extract_xlsx(path: Path) -> str:
    lines: List[str] = []
    budget = [0]
    with zipfile.ZipFile(path, "r") as zf:
        shared: List[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(_safe_zip_read(zf, "xl/sharedStrings.xml", budget))
            for si in sroot.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    ts = [el.text for el in si.iter() if (el.tag.endswith("}t") or el.tag == "t") and el.text]
                    shared.append("".join(ts))

        sheets = _xlsx_sheet_entries(zf)
        for sh, sheet_name in sheets[:20]:
            lines.append(f"## 工作表: {sheet_name}")
            wroot = ET.fromstring(_safe_zip_read(zf, sh, budget))
            for row in wroot.iter():
                if not (row.tag.endswith("}row") or row.tag == "row"):
                    continue
                row_vals: Dict[int, str] = {}
                for c in row:
                    if not (c.tag.endswith("}c") or c.tag == "c"):
                        continue
                    c_ref = c.attrib.get("r", "")
                    c_type = c.attrib.get("t", "")
                    col_idx = _col_letters_to_idx(c_ref) if c_ref else len(row_vals)
                    val_txt = ""
                    for child in c:
                        if child.tag.endswith("}v") or child.tag == "v":
                            raw_v = child.text or ""
                            if c_type == "s" and raw_v.isdigit() and int(raw_v) < len(shared):
                                val_txt = shared[int(raw_v)]
                            else:
                                val_txt = raw_v
                        elif child.tag.endswith("}is") or child.tag == "is":
                            val_txt = "".join(t.text for t in child.iter() if (t.tag.endswith("}t") or t.tag == "t") and t.text)
                    if val_txt.strip():
                        row_vals[col_idx] = val_txt.strip()
                if row_vals:
                    max_c = max(row_vals.keys())
                    ordered = [row_vals.get(i, "") for i in range(max_c + 1)]
                    lines.append(" | ".join(ordered))
    return "\n".join(lines)


def _extract_pptx(path: Path) -> str:
    lines: List[str] = []
    budget = [0]
    with zipfile.ZipFile(path, "r") as zf:
        slides = sorted(
            (n for n in zf.namelist() if re.match(r"^ppt/slides/slide\d+\.xml$", n)),
            key=lambda s: int(re.search(r"(\d+)\.xml$", s).group(1)),
        )
        for sl in slides[:80]:
            s_num = re.search(r"(\d+)\.xml$", sl).group(1)
            root = ET.fromstring(_safe_zip_read(zf, sl, budget))
            texts = [el.text.strip() for el in root.iter() if (el.tag.endswith("}t") or el.tag == "t") and el.text and el.text.strip()]
            if texts:
                lines.append(f"## 第 {s_num} 页")
                lines.extend(texts)
    return "\n".join(lines)


def _walk_xmind_topic(topic: Dict[str, Any], depth: int, out: List[str]) -> None:
    title = str(topic.get("title") or "").strip()
    if title:
        out.append(("  " * depth) + f"- {title}")
    notes = topic.get("notes")
    if isinstance(notes, dict):
        plain = notes.get("plain")
        if isinstance(plain, dict) and plain.get("content"):
            out.append(("  " * (depth + 1)) + f"备注: {str(plain['content']).strip()}")
    children = topic.get("children")
    if isinstance(children, dict):
        for sub in children.get("attached") or []:
            if isinstance(sub, dict):
                _walk_xmind_topic(sub, depth + 1, out)


def _extract_xmind(path: Path) -> str:
    lines: List[str] = []
    budget = [0]
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()
        if "content.json" in names:
            sheets = json.loads(_safe_zip_read(zf, "content.json", budget).decode("utf-8", errors="ignore"))
            if isinstance(sheets, list):
                for sh in sheets:
                    if isinstance(sh, dict):
                        if sh.get("title"):
                            lines.append(f"## 画布: {sh['title']}")
                        if isinstance(sh.get("rootTopic"), dict):
                            _walk_xmind_topic(sh["rootTopic"], 0, lines)
        elif "content.xml" in names:
            root = ET.fromstring(_safe_zip_read(zf, "content.xml", budget))
            for el in root.iter():
                if (el.tag.endswith("}title") or el.tag == "title") and el.text and el.text.strip():
                    lines.append(f"- {el.text.strip()}")
    return "\n".join(lines)


def _find_pdf_stream_dict(raw: bytes, stream_start: int) -> bytes:
    """逆向平衡匹配 stream 前最外层 << ... >> 字典，避免被 /DecodeParms << ... >> 子字典截断。"""
    end = raw.rfind(b">>", 0, stream_start)
    if end < 0:
        return b""
    depth = 0
    i = end + 1
    while i >= 1:
        two = raw[i - 1 : i + 1]
        if two == b">>":
            depth += 1
            i -= 2
            continue
        if two == b"<<":
            depth -= 1
            if depth == 0:
                return raw[i - 1 : end + 2]
            i -= 2
            continue
        i -= 1
    return raw[max(0, stream_start - 512) : stream_start]


def _extract_pdf_fallback(path: Path) -> Tuple[str, str]:
    raw = path.read_bytes()
    if b"/Encrypt" in raw:
        return "", "vision_required"
    has_cid_font = b"/Identity-H" in raw or b"/CIDFont" in raw
    # Zero-dep text extraction: literal text operators (Tj & TJ arrays) plus bounded FlateDecode stream inflation.
    decoded: List[str] = []
    seen: set = set()

    def _add_chunk(c: bytes) -> None:
        try:
            s = c.decode("utf-8", errors="ignore").strip()
            if s and s not in seen and any(ch.isalnum() or "\u4e00" <= ch <= "\u9fff" for ch in s):
                seen.add(s)
                decoded.append(s)
        except Exception:
            return

    def _collect_text(data: bytes) -> None:
        for c in re.findall(rb"\(([^()]{2,200})\)\s*T[jJ]", data)[:500]:
            _add_chunk(c)
        for arr in re.findall(rb"\[([\s\S]{2,800}?)\]\s*TJ", data)[:300]:
            parts = re.findall(rb"\(([^()]{1,120})\)", arr)
            if parts:
                _add_chunk(b"".join(parts))

    _collect_text(raw)
    for sm in re.finditer(rb"stream(?:\r\n|\n|\r)(.*?)(?:\r\n|\n|\r)?endstream", raw, flags=re.S):
        body = sm.group(1)
        header = _find_pdf_stream_dict(raw, sm.start())
        data = body
        if b"FlateDecode" in header:
            inflated = None
            for cand in (body, body[:-1] if body.endswith((b"\n", b"\r")) else body, body[:-2] if body.endswith(b"\r\n") else body):
                try:
                    decomp = zlib.decompressobj()
                    inflated = decomp.decompress(cand, max_length=_MAX_ZLIB_INFLATE_BYTES)
                    break
                except Exception:
                    continue
            if inflated is None:
                continue
            data = inflated
        _collect_text(data)
    joined_len = len("".join(decoded))
    if joined_len >= 60 and not (has_cid_font and joined_len < 200):
        return "\n".join(decoded), "partial"
    if has_cid_font:
        return "", "vision_required"
    return "", "vision_required"


def extract_file(path: Path) -> Dict[str, Any]:
    ext = path.suffix.lower()
    rel = path.name
    try:
        if ext in TEXT_EXTS:
            txt = path.read_text(encoding="utf-8", errors="ignore")
            return {"file": rel, "ext": ext, "status": "✅ 完整读取", "code": "ok", "text": txt, "reason": ""}
        if ext in HTML_EXTS:
            raw = path.read_text(encoding="utf-8", errors="ignore")
            parser = _HtmlTextExtractor()
            parser.feed(raw)
            txt = "\n".join(parser.parts)
            return {"file": rel, "ext": ext, "status": "✅ 完整读取", "code": "ok", "text": txt, "reason": ""}
        if ext == ".docx":
            txt = _extract_docx(path)
            st = "✅ 完整读取" if txt.strip() else "⚠️ 空文档或仅含图片"
            return {"file": rel, "ext": ext, "status": st, "code": "ok" if txt.strip() else "partial", "text": txt, "reason": "" if txt.strip() else "未提取到正文段落，可能为纯截图 Word"}
        if ext == ".xlsx":
            txt = _extract_xlsx(path)
            st = "✅ 完整读取" if txt.strip() else "⚠️ 空表格或仅含图表"
            return {"file": rel, "ext": ext, "status": st, "code": "ok" if txt.strip() else "partial", "text": txt, "reason": "" if txt.strip() else "未提取到单元格文本"}
        if ext == ".pptx":
            txt = _extract_pptx(path)
            st = "✅ 完整读取" if txt.strip() else "⚠️ 纯图片 PPT（无文本）"
            return {"file": rel, "ext": ext, "status": st, "code": "ok" if txt.strip() else "partial", "text": txt, "reason": "" if txt.strip() else "幻灯片可能由截图拼成，建议用 AI 视觉逐页读取"}
        if ext == ".xmind":
            txt = _extract_xmind(path)
            st = "✅ 完整读取" if txt.strip() else "⚠️ 未识别导图节点"
            return {"file": rel, "ext": ext, "status": st, "code": "ok" if txt.strip() else "partial", "text": txt, "reason": "" if txt.strip() else "XMind 内容为空或格式过旧"}
        if ext == ".pdf":
            txt, mode = _extract_pdf_fallback(path)
            if mode == "partial":
                return {"file": rel, "ext": ext, "status": "⚠️ 部分提取（压缩流/排版未全解析）", "code": "partial", "text": txt, "reason": "PDF 可能含压缩文本或流程图图片，建议配合多模态视觉补读"}
            return {"file": rel, "ext": ext, "status": "❌ 扫描件/压缩 PDF（纯脚本未读取）", "code": "unread", "text": "", "reason": "需由 AI 多模态视觉逐页阅读"}
        if ext in IMAGE_EXTS:
            return {"file": rel, "ext": ext, "status": "❌ 图片文件（需视觉读取）", "code": "unread", "text": "", "reason": "截图/原型图需由 AI 多模态视觉识别页面布局与文案"}
        return {"file": rel, "ext": ext, "status": "❌ 暂不支持的二进制格式", "code": "unread", "text": "", "reason": f"扩展名 {ext or '(无)'} 暂无法直接解析，请另存为 Word/Excel/Markdown/PDF"}
    except Exception as exc:
        return {"file": rel, "ext": ext, "status": "❌ 解析失败", "code": "unread", "text": "", "reason": f"文件损坏或加密受保护：{exc}"}


def analyze_corpus(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    joined = "\n\n".join(r["text"] for r in records if r["text"])
    headings: List[str] = []
    for ln in joined.splitlines():
        s = ln.strip()
        if re.match(r"^#{1,4}\s+\S+", s) or re.match(r"^[一二三四五六七八九十\d]+[、.]\s*\S+", s):
            clean = re.sub(r"^#{1,4}\s+", "", s)[:50]
            if clean not in headings:
                headings.append(clean)

    entities = sorted(set(re.findall(
        r"(?:客户|会员|订单|商品|SKU|门店|导购|供应商|采购单|采购申请|退货单|结算单|审批单|合同|项目|工单|流程|申请|预算|费用|发票|凭证|账簿|课程|学生|患者|处方|保单|理赔|资产|设备|车辆|任务|缺陷|测试|文档|知识库|指标|报表|员工|考勤|薪资|绩效|排班|线索|商机|回款|应收|应付|对账|流水|库存|批次|库位|运单|承运商|优惠券|积分|活码|群发|标签)",
        joined,
    )))
    roles = sorted(set(re.findall(
        r"(?:管理员|超级管理员|租户管理员|店长|导购|财务|运营|仓库|采购|审核人|审核员|客服|区域经理|普通用户|发起人|审批人|主管|经理|员工|专员|医生|药师|教师|学生|讲师|患者|供应商|销售|运维|法务|人事|出纳|会计|审计|租户|平台运营|产品经理|研发|测试|数据分析师|访客)",
        joined,
    )))
    states = sorted(set(re.findall(
        r"(?:草稿|待提交|待审核|待审批|待复核|待验收|待发货|待收货|待退款|待处理|待认领|待生效|审核通过|已通过|已审核|已批准|已拒绝|已驳回|已撤销|已撤回|已终止|已锁定|已解锁|待支付|已支付|已发货|已完成|已取消|已作废|已归档|已流失|已关闭|已关单|已冲正|已核销|已退回|已过期|已失效|已停用|已发布|已下架|已上架|处理中|执行中|进行中|生效中|退款中|退款成功|退款失败|暂停|已激活)",
        joined,
    )))
    rules = [ln.strip()[:90] for ln in joined.splitlines() if any(k in ln for k in ("必须", "禁止", "不得", "公式", "默认", "超过", "上限", "脱敏", "幂等"))][:18]
    apis = sorted(set(re.findall(r"/(?:api|v\d+)/[A-Za-z0-9_/{}-]+", joined)))

    # Health diagnostics: look for broken loops & gaps
    diagnostics: List[Dict[str, str]] = []
    has_fwd = any(k in joined for k in ("提交", "发起", "申请", "新建", "导入", "认领", "创建", "发放", "发送", "录入", "新增", "启动"))
    has_rev = any(k in joined for k in ("驳回", "撤回", "取消", "作废", "退款", "冲正", "回收", "退订", "禁用", "删除", "撤销", "终止", "关闭", "回滚", "退回"))
    if has_fwd and not has_rev:
        diagnostics.append({
            "severity": "P0 流程不闭环",
            "finding": "文档明确写了新建/提交/发放/认领等正向动作，但未找到驳回、撤回、作废、退款冲正或回收等逆向处理规则。",
            "suggestion": "在改版前补齐每条核心业务流的逆向路径与已生效单据的修正方案。",
        })
    if not states or len(states) < 2:
        diagnostics.append({
            "severity": "P0 状态缺失",
            "finding": "资料中未形成完整的单据状态集合（缺少流转中间态与最终归档/作废态）。",
            "suggestion": "明确每个核心单据的初始态、审核态、完成态与终止态及不可逆约束。",
        })
    if not any(k in joined for k in ("异常", "失败", "提示", "报错", "超时", "兜底")):
        diagnostics.append({
            "severity": "P1 缺少异常兜底",
            "finding": "未说明校验失败、重复操作、超额拦截或服务超时时的页面提示文案与用户解决方案。",
            "suggestion": "按页面补全「异常场景 → 页面中文提示 → 解决方案」清单。",
        })
    if any(k in joined for k in ("手机", "身份证", "银行卡", "成本", "底价", "导出")) and not any(k in joined for k in ("脱敏", "权限", "水印", "审计")):
        diagnostics.append({
            "severity": "P0 权限与敏感数据隐患",
            "finding": "资料提及手机号/成本/导出等敏感信息，但未明确哪些岗位脱敏及导出审批/审计策略。",
            "suggestion": "补充四维权限矩阵（菜单可见 / 数据范围 / 敏感脱敏 / 制审分离）。",
        })
    joined_lower = joined.lower()
    if any(k in joined for k in ("金额", "价格", "积分", "提成", "结算", "分摊", "费用", "预算", "报销", "税额", "余额")) and not any(
        k in joined_lower for k in ("整数分", "单位：分", "单位:分", "单位: 分", "_fen", "bigint", "decimal", "最小货币单位", "小数", "尾差", "四舍五入", "取整", "两位小数", "银行家舍入")
    ):
        diagnostics.append({
            "severity": "P1 口径精度未明确",
            "finding": "涉及金额/提成/分摊计算，但未写明保留小数位数或除法除不尽时 0.01 元尾差归属规则。",
            "suggestion": "明确计算公式精度（如保留两位小数/整数分）及尾差吸收归属。",
        })

    blind_spots: List[str] = []
    unread_recs = [r for r in records if r["code"] != "ok"]
    if unread_recs:
        blind_spots.append(f"有 {len(unread_recs)} 份文件未能完整文本解析（如截图、扫描 PDF 或纯图 PPT），其中包含的界面排版与流程图信息当前处于盲区。")
    if not roles:
        blind_spots.append("未从资料中提取到清晰的角色/岗位划分，无法直接生成四维权限矩阵。")
    if not rules:
        blind_spots.append("缺少明确的数量限制、生效时间、防重提交与校验边界规则。")

    missing_materials: List[str] = []
    if any(r["ext"] in (".pdf", ".pptx") or r["code"] == "unread" for r in records):
        missing_materials.append("将无法解析的流程图/原型图导出为 `.md`、`Word (.docx)`、`XMind` 或直接由我逐张视觉识别截图")
    if not roles:
        missing_materials.append("各岗位权限说明表（谁能看什么菜单、谁能看全部/本店/本人数据、谁能审谁不能审）")
    if not has_rev or not states:
        missing_materials.append("历史需求中的异常与逆向处理口径（驳回怎么改、退单怎么扣回、超时如何自动释放）")
    if not any("公式" in ln or "%" in ln for ln in rules):
        missing_materials.append("关键字段表与统计/计费口径表（Excel 字段清单最理想，含必填/长度/默认值/公式）")

    return {
        "headings": headings[:30],
        "entities": entities,
        "roles": roles,
        "states": states,
        "rules": rules,
        "apis": apis[:20],
        "diagnostics": diagnostics,
        "blind_spots": blind_spots,
        "missing_materials": missing_materials,
    }


def render_report(source: Path, records: List[Dict[str, Any]], summary: Dict[str, Any]) -> str:
    today = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    ok_cnt = sum(1 for r in records if r["code"] == "ok")
    part_cnt = sum(1 for r in records if r["code"] == "partial")
    fail_cnt = sum(1 for r in records if r["code"] == "unread")

    lines = [
        f"# 资料学习与业务缺陷诊断报告",
        "",
        f"> 学习来源：`{source}` ｜ 学习时间：`{today}` ｜ 共扫描 **{len(records)}** 份资料（✅ 完整读取 {ok_cnt} ｜ ⚠️ 部分提取 {part_cnt} ｜ ❌ 未能文本解析 {fail_cnt}）",
        "",
        "## 1. 资料解析明细（哪些学了、哪些没学成）",
        "| 文件名 | 格式 | 读取状态 | 说明与未学成原因 |",
        "| :--- | :---: | :--- | :--- |",
    ]
    for r in records:
        rel_disp = r.get("rel_path") or r["file"]
        lines.append(f"| `{rel_disp}` | `{r['ext'] or '-'}` | {r['status']} | {r['reason'] or '文本与结构已完整纳入知识提取'} |")

    lines.extend([
        "",
        "## 2. 已学到的结构化业务资产",
        f"- **识别业务域/章节脉络（{len(summary['headings'])} 项）**：{'；'.join(summary['headings'][:10]) or '暂未提取到明显章节标题'}",
        f"- **核心业务对象/单据（{len(summary['entities'])} 类）**：{'、'.join(summary['entities']) or '待人工补充'}",
        f"- **涉及岗位角色（{len(summary['roles'])} 类）**：{'、'.join(summary['roles']) or '待人工补充'}",
        f"- **提取到的状态节点（{len(summary['states'])} 个）**：{' → '.join(summary['states']) or '未检测到显式状态流转词'}",
        f"- **接口路径样本（{len(summary['apis'])} 条）**：{', '.join(f'`{a}`' for a in summary['apis'][:8]) or '无'}",
        "",
        "### 提炼出的业务约束规则样本",
    ])
    if summary["rules"]:
        for rule in summary["rules"][:12]:
            lines.append(f"- {rule}")
    else:
        lines.append("- ⚠️ 原资料中较少出现明确的前置约束、限制阈值或计算公式描述。")

    lines.extend([
        "",
        "## 3. 未学成内容与信息盲区",
    ])
    if summary["blind_spots"]:
        for b in summary["blind_spots"]:
            lines.append(f"- ⚠️ {b}")
    else:
        lines.append("- ✅ 本批上传的文本与表格资料已全部解析完成，暂无未读取盲区。")

    lines.extend([
        "",
        "## 4. 旧文档业务健康度诊断（流程闭环与改版建议）",
        "> 如你计划基于这批旧资料升级新版 PRD 或原型，建议优先修补以下发现的逻辑与闭环缺口：",
        "",
    ])
    if summary["diagnostics"]:
        lines.append("| 风险级别 | 诊断出的缺陷/断点 | 改版补全建议 |")
        lines.append("| :--- | :--- | :--- |")
        for d in summary["diagnostics"]:
            lines.append(f"| **{d['severity']}** | {d['finding']} | {d['suggestion']} |")
    else:
        lines.append("- ✅ 在正向/逆向对称、状态节点、异常兜底与敏感权限维度未发现明显结构性缺失。")

    lines.extend([
        "",
        "## 5. 下一步建议你补充的资料（资料越细，生成的新原型/PRD 越准）",
    ])
    if summary["missing_materials"]:
        for idx, m in enumerate(summary["missing_materials"], 1):
            lines.append(f"{idx}. {m}")
    else:
        lines.append("1. 当前资料完整度较高！可直接进入 `/pm-change` 或 `/pm-run` 基于本次学习成果升级现有原型与文档。")

    lines.append("")
    return "\n".join(lines)


def build_knowledge_skeleton(source: Path, summary: Dict[str, Any]) -> Dict[str, Any]:
    slug = re.sub(r"[^a-z0-9_]+", "_", source.stem.lower()).strip("_")
    if not slug:
        slug = "learned_domain_" + hashlib.sha1(source.stem.encode("utf-8")).hexdigest()[:8]
    return {
        "domain_id": slug,
        "domain_name": source.name,
        "learned_at": dt.date.today().isoformat(),
        "last_verified_at": dt.date.today().isoformat(),
        "ttl_days": 180,
        "core_entities": summary["entities"],
        "roles": summary["roles"],
        "states": summary["states"],
        "extracted_rules": summary["rules"][:20],
        "identified_gaps": [d["finding"] for d in summary["diagnostics"]],
    }


def ingest(input_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    files: List[Path] = []
    if input_path.is_file():
        files = [input_path]
    elif input_path.is_dir():
        for p in sorted(input_path.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(input_path)
            if any(part in IGNORE_DIRS for part in rel.parts) or p.name == ".DS_Store":
                continue
            files.append(p)
    else:
        raise FileNotFoundError(f"找不到输入路径：{input_path}")

    records: List[Dict[str, Any]] = []
    for f in files:
        rec = extract_file(f)
        rec["rel_path"] = f.relative_to(input_path).as_posix() if input_path.is_dir() else f.name
        records.append(rec)

    summary = analyze_corpus(records)
    return records, summary


def main() -> int:
    ap = argparse.ArgumentParser(description="PM-OS 多格式资料学习解析与缺陷诊断报告生成器")
    ap.add_argument("input", help="输入旧文档文件或目录路径（支持 Word/Excel/PPT/XMind/MD/HTML/代码/PDF）")
    ap.add_argument("-o", "--output", required=True, help="输出《资料学习与缺陷诊断报告》Markdown 路径")
    ap.add_argument("--out-knowledge", default="", help="可选：同步导出结构化知识 YAML 路径")
    ap.add_argument("--json-out", default="", help="可选：同步导出原始解析 JSON 路径")
    args = ap.parse_args()

    src = Path(args.input).resolve()
    records, summary = ingest(src)
    report_md = render_report(src, records, summary)

    out_p = Path(args.output).resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(report_md, encoding="utf-8")
    print(f"✅ 已生成资料学习与缺陷诊断报告：{out_p}（共解析 {len(records)} 份文件）")

    if args.out_knowledge:
        kp = Path(args.out_knowledge).resolve()
        kp.parent.mkdir(parents=True, exist_ok=True)
        kp.write_text(dumps_yaml(build_knowledge_skeleton(src, summary)), encoding="utf-8")
        print(f"✅ 已沉淀结构化知识骨架：{kp}")

    if args.json_out:
        jp = Path(args.json_out).resolve()
        jp.parent.mkdir(parents=True, exist_ok=True)
        slim = [{k: v for k, v in r.items() if k != "text"} for r in records]
        jp.write_text(json.dumps({"files": slim, "summary": summary}, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"✅ 已输出结构化摘要 JSON：{jp}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
