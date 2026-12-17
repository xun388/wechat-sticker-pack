# -*- coding: utf-8 -*-
"""微信表情包流水线：下载 / 抠图 / 裁切 / 打包。

用法：
    python sticker_pipeline.py --manifest pack.json --stage all
    python sticker_pipeline.py --manifest pack.json --stage fetch
    python sticker_pipeline.py --manifest pack.json --stage cutout
    python sticker_pipeline.py --manifest pack.json --stage finalize
    python sticker_pipeline.py --manifest pack.json --stage package

抠图后端用 --cutter 选择：
    auto      默认。依次探测 rembg、mediakit-cli，用第一个可用的
    rembg     pip install rembg onnxruntime
    mediakit  需已安装 mediakit-cli（字节内部工具，外部一般没有）
    none      跳过抠图，要求 cutout/ 下已放好透明底 PNG

清单格式见 assets/pack.example.json。
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

try:
    from PIL import Image
except ImportError:
    print("缺少 Pillow，请先执行：python -m pip install Pillow")
    sys.exit(1)

SIZE = 240
PAD_RATIO = 0.86

# 只同步这些已知产物，避免误删用户目录里的其他文件
SYNC_ITEMS = [
    "表情本体_240x240",
    "图标_50x50.png",
    "封面_240x240.png",
    "横幅_750x400.png",
    "赞赏引导图_750x560.png",
    "赞赏致谢图_750x750.png",
]


# ---------- 通用 ----------

def load_manifest(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if not data.get("items"):
        raise SystemExit("清单缺少 items 字段")
    ids = [it.get("id") for it in data["items"]]
    if len(ids) != len(set(ids)):
        raise SystemExit("清单里 id 有重复，请改成唯一值")
    if len(data["items"]) < 8:
        print(f"提示：当前只有 {len(data['items'])} 张，微信要求至少 8 张")
    return data


def paths(workdir, item):
    return (
        os.path.join(workdir, "raw", f"{item['id']}.png"),
        os.path.join(workdir, "cutout", f"{item['id']}.png"),
        os.path.join(workdir, "final", f"{item['id']}_{item['name']}.png"),
    )


def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r, open(path, "wb") as f:
        f.write(r.read())


def fetch_one(src, path, workdir):
    """src 支持 http(s) 链接和本地文件路径。

    无论来源是什么格式（jpg/webp/avif…），统一转存为 PNG，
    避免下游按扩展名判断格式时出错。
    """
    tmp = path + ".src"
    if src.startswith(("http://", "https://")):
        download(src, tmp)
    else:
        local = src if os.path.isabs(src) else os.path.join(workdir, src)
        if not os.path.exists(local):
            raise SystemExit(f"找不到本地文件：{local}")
        shutil.copy2(local, tmp)

    try:
        im = Image.open(tmp)
        im.load()
        if im.mode not in ("RGB", "RGBA"):
            im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        im.save(path, "PNG", optimize=True)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def alpha_ok(path):
    """确认四个角都是全透明，挡掉「白底冒充透明底」。"""
    try:
        im = Image.open(path).convert("RGBA")
    except Exception:
        return False
    w, h = im.size
    for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if im.getpixel(xy)[3] != 0:
            return False
    return True


# ---------- 抠图后端 ----------

def cutter_rembg(src, dst):
    try:
        from rembg import new_session, remove
    except ImportError:
        raise RuntimeError("rembg 未安装：python -m pip install rembg onnxruntime")
    # isnet-anime 对卡通 / 动漫角色边缘明显更好
    session = new_session("isnet-anime")
    with open(src, "rb") as f:
        out = remove(f.read(), session=session)
    with open(dst, "wb") as f:
        f.write(out)


def cutter_mediakit(src, dst):
    cli = shutil.which("mediakit-cli")
    if not cli:
        raise RuntimeError("未找到 mediakit-cli")
    cmd = [cli, "image", "remove-image-background",
           "--image-url", src, "--scene", "general", "--output-format", "png"]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise RuntimeError(f"mediakit 调用失败：{proc.stderr[:200]}")
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"mediakit 返回无法解析：{proc.stdout[:200]}")
    if not result.get("success"):
        raise RuntimeError(f"mediakit 返回失败：{result}")
    download(result["image_url"], dst)


def has_module(name):
    import importlib.util
    return importlib.util.find_spec(name) is not None


def pick_cutter(requested):
    if requested == "none":
        return None
    if requested == "rembg":
        return cutter_rembg
    if requested == "mediakit":
        return cutter_mediakit
    # auto
    if has_module("rembg"):
        print("自动选择抠图后端：rembg")
        return cutter_rembg
    if shutil.which("mediakit-cli"):
        print("自动选择抠图后端：mediakit-cli")
        return cutter_mediakit
    return None


# ---------- 各阶段 ----------

def stage_fetch(manifest, workdir):
    os.makedirs(os.path.join(workdir, "raw"), exist_ok=True)
    for item in manifest["items"]:
        raw, _, _ = paths(workdir, item)
        if os.path.exists(raw) and os.path.getsize(raw) > 0:
            print(item["id"], "已存在，跳过")
            continue
        fetch_one(item["src_url"], raw, workdir)
        print(item["id"], item["name"], os.path.getsize(raw) // 1024, "KB")


def stage_cutout(manifest, workdir, cutter_name):
    cutter = pick_cutter(cutter_name)
    os.makedirs(os.path.join(workdir, "cutout"), exist_ok=True)

    if cutter is None:
        print("未启用抠图，检查 cutout/ 下是否已有透明底图……")
        missing = []
        for item in manifest["items"]:
            _, cut, _ = paths(workdir, item)
            if not os.path.exists(cut):
                missing.append(item["id"])
        if missing:
            raise SystemExit(
                "以下 id 缺少 cutout/{id}.png：" + "、".join(missing) +
                "\n请自己抠好图放进去，或安装 rembg 后重跑："
                "python -m pip install rembg onnxruntime"
            )
        for item in manifest["items"]:
            _, cut, _ = paths(workdir, item)
            print(item["id"], "透明底校验：", "通过" if alpha_ok(cut) else "**未通过，四角不透明**")
        return

    for item in manifest["items"]:
        raw, cut, _ = paths(workdir, item)
        if not os.path.exists(raw):
            print(item["id"], "缺少原图，跳过（先跑 --stage fetch）")
            continue
        if os.path.exists(cut) and os.path.getsize(cut) > 0:
            print(item["id"], "已抠图，跳过")
            continue
        try:
            cutter(raw, cut)
        except Exception as e:
            print(item["id"], "抠图失败：", e)
            continue
        status = "透明正常" if alpha_ok(cut) else "警告：四角不透明"
        print(item["id"], item["name"], "抠图完成", os.path.getsize(cut) // 1024, "KB", status)


def stage_finalize(manifest, workdir, size=SIZE, pad=PAD_RATIO):
    os.makedirs(os.path.join(workdir, "final"), exist_ok=True)
    target = int(size * pad)
    for item in manifest["items"]:
        _, cut, fin = paths(workdir, item)
        if not os.path.exists(cut):
            print(item["id"], "缺少抠图，跳过")
            continue
        im = Image.open(cut).convert("RGBA")
        bbox = im.getchannel("A").getbbox()
        if not bbox:
            print(item["id"], "**整张全透明，跳过**")
            continue
        im = im.crop(bbox)
        w, h = im.size
        scale = target / max(w, h)
        nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
        im = im.resize((nw, nh), Image.LANCZOS)
        canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        canvas.paste(im, ((size - nw) // 2, (size - nh) // 2), im)
        canvas.save(fin, optimize=True)
        kb = os.path.getsize(fin) / 1024
        flag = "" if kb <= 500 else "  **超过 500KB**"
        print(item["id"], item["name"], f"{nw}x{nh}", f"{kb:.1f}KB{flag}")


def build_banner(by_id, ids, out_path, bg):
    banner = Image.new("RGBA", (750, 400), tuple(bg) + (255,))
    ph, gap = 150, 56
    total = len(ids) * ph + max(0, len(ids) - 1) * gap
    x = max(20, (750 - total) // 2)
    for sid in ids:
        if sid not in by_id:
            continue
        t = Image.open(by_id[sid]).convert("RGBA")
        w, h = t.size
        nw = round(w * ph / h)
        t = t.resize((nw, ph), Image.LANCZOS)
        banner.paste(t, (x, (400 - ph) // 2), t)
        x += nw + gap
    banner.convert("RGB").save(out_path, optimize=True)


def guard_output_dir(dest):
    d = os.path.abspath(dest)
    drive, rest = os.path.splitdrive(d)
    if rest.strip("\\/") == "":
        raise SystemExit(f"output_dir 不能是磁盘根目录：{dest}")
    home = os.path.expanduser("~")
    if os.path.abspath(d) == os.path.abspath(home):
        raise SystemExit(f"output_dir 不能是用户主目录：{dest}")


def sync_out(src_dir, dst_dir):
    """只覆盖同名产物，绝不删除目标目录里已有文件。"""
    os.makedirs(dst_dir, exist_ok=True)
    for name in SYNC_ITEMS:
        src = os.path.join(src_dir, name)
        if not os.path.exists(src):
            continue
        dst = os.path.join(dst_dir, name)
        if os.path.isdir(src):
            os.makedirs(dst, exist_ok=True)
            for fn in os.listdir(src):
                if fn.lower().endswith(".png"):
                    shutil.copy2(os.path.join(src, fn), os.path.join(dst, fn))
        else:
            shutil.copy2(src, dst)


def stage_package(manifest, workdir):
    pack_name = manifest.get("pack_name", "表情包")
    theme = manifest.get("theme", {})
    by_id = {}
    for item in manifest["items"]:
        _, _, fin = paths(workdir, item)
        if os.path.exists(fin):
            by_id[item["id"]] = fin

    if not by_id:
        raise SystemExit("没有可打包的成品，请先跑 --stage finalize")

    out = os.path.join(workdir, f"微信表情包_{pack_name}")
    stk = os.path.join(out, "表情本体_240x240")
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(stk, exist_ok=True)

    for item in manifest["items"]:
        _, _, fin = paths(workdir, item)
        if os.path.exists(fin):
            shutil.copy(fin, os.path.join(stk, os.path.basename(fin)))

    ids = list(by_id)
    icon_id = manifest.get("icon_id", ids[0])
    cover_id = manifest.get("cover_id", ids[0])
    if icon_id not in by_id:
        print(f"图标 id {icon_id} 无成品，改用 {ids[0]}")
        icon_id = ids[0]
    if cover_id not in by_id:
        print(f"封面 id {cover_id} 无成品，改用 {ids[0]}")
        cover_id = ids[0]

    Image.open(by_id[icon_id]).convert("RGBA").resize((50, 50), Image.LANCZOS) \
        .save(os.path.join(out, "图标_50x50.png"), optimize=True)
    shutil.copy2(by_id[cover_id], os.path.join(out, "封面_240x240.png"))

    banner_ids = [i for i in manifest.get("banner_ids", ids[:4]) if i in by_id] or ids[:4]
    bg = theme.get("bg", [251, 243, 245])
    build_banner(by_id, banner_ids, os.path.join(out, "横幅_750x400.png"), bg)

    for tip in ("赞赏引导图_750x560.png", "赞赏致谢图_750x750.png"):
        p = os.path.join(workdir, "final", tip)
        if os.path.exists(p):
            shutil.copy(p, os.path.join(out, tip))

    zip_path = os.path.join(workdir, f"微信表情包_{pack_name}.zip")
    if os.path.exists(zip_path):
        os.remove(zip_path)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(out):
            for fn in files:
                fp = os.path.join(root, fn)
                z.write(fp, os.path.relpath(fp, os.path.dirname(out)))

    dest = manifest.get("output_dir")
    if dest:
        # 相对路径按清单所在目录解析，避免受启动时的工作目录影响
        dest = dest if os.path.isabs(dest) else os.path.join(workdir, dest)
        guard_output_dir(dest)
        sync_out(out, dest)
        print("已同步到：", os.path.abspath(dest))

    print("\n产物清单：")
    for root, _, files in os.walk(out):
        for fn in sorted(files):
            fp = os.path.join(root, fn)
            print(" ", os.path.relpath(fp, out), f"{os.path.getsize(fp) / 1024:.1f}KB")
    print("ZIP:", zip_path, f"{os.path.getsize(zip_path) / 1024:.1f}KB")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True, help="清单 json 路径")
    ap.add_argument("--stage", default="all",
                    choices=["all", "fetch", "cutout", "finalize", "package"])
    ap.add_argument("--cutter", default="auto",
                    choices=["auto", "rembg", "mediakit", "none"],
                    help="抠图后端，默认 auto")
    ap.add_argument("--workdir", default=None, help="工作目录，默认取清单所在目录")
    ap.add_argument("--size", type=int, default=SIZE, help="画布边长，默认 240")
    ap.add_argument("--pad", type=float, default=PAD_RATIO, help="主体占画布比例，默认 0.86")
    args = ap.parse_args()

    manifest_path = os.path.abspath(args.manifest)
    workdir = os.path.abspath(args.workdir or os.path.dirname(manifest_path))
    manifest = load_manifest(manifest_path)

    todo = ["fetch", "cutout", "finalize", "package"] if args.stage == "all" else [args.stage]
    for stage in todo:
        print(f"===== {stage} =====")
        if stage == "fetch":
            stage_fetch(manifest, workdir)
        elif stage == "cutout":
            stage_cutout(manifest, workdir, args.cutter)
        elif stage == "finalize":
            stage_finalize(manifest, workdir, args.size, args.pad)
        else:
            stage_package(manifest, workdir)


if __name__ == "__main__":
    main()