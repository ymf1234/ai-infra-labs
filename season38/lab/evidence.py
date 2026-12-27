"""只读检查三份指定的 IISc 公开样本。没有下载或执行外部程序的逻辑。"""
from pathlib import Path
from hashlib import sha256
import json
import re
import sys

FILES = {
    "nvtx_gemm.nsys-rep":"7f2ece3e1e5e227acde4aeef7a2804d9a4569e0d15aef75bdd1d71f7ea4a5e1d",
    "pinned_gemm_report.ncu-rep":"c456ccf134a7cc29a32cc0ed705c658a41754bd6f96bd0f99bf3c2c15bd9b3a2",
    "tiled_gemm_report2.ncu-rep":"d5f5b90a27b4e9dbe3aa36cdc9dab3487c02b5ca1bacf37c0043f4b953fde00e"
}

def extract(path):
    records={}
    for name,digest in FILES.items():
        f=Path(path)/name
        if f.stat().st_size>300000:
            raise ValueError("样本大小不符")
        raw=f.read_bytes()
        if sha256(raw).hexdigest()!=digest:
            raise ValueError(f"{name} 与核验版本不一致，停止读取")
        def get(pattern):
            m=re.search(pattern.encode("ascii"),raw)
            if not m:
                raise ValueError(f"{name} 缺少预期字段")
            return m[1].decode("ascii")
        rec=records[name]=dict(sha256=digest,bytes=len(raw),gpu=get(r"(NVIDIA RTX A6000)"))
        if name.endswith(".nsys-rep"):
            rec.update(tool=get(r"nsight-systems/([.0-9]+)/"),program=get(r"\./(nvtx_gemm)"))
            continue
        rec.update(tool=get(r"nsight-compute/([.0-9]+)/"),
            command=get(r"\./((?:pinned|tiled)_gemm \d+)"),
            issue_interval=float(get(r"every ([.0-9]+) cycles")),
            active=float(get(r"average of ([.0-9]+) active warps")),
            eligible=float(get(r"average of ([.0-9]+) warps were eligible")),
            stalled_cycles=float(get(r"spends ([.0-9]+) cycles being stalled")),
            total_cycles=float(get(r"total average of ([.0-9]+) cycles between")),
            stall_percent=float(get(r"represents about ([.0-9]+)%")))
        if name.startswith("pinned"):
            rec.update(reason=get(r"scoreboard dependency on a (L1TEX)"),
                dram_sectors=int(get(r"causes ([,0-9]+) sectors to be read").replace(",","")),
                l2_miss=int(get(r"of the ([,0-9]+) sectors causing a miss").replace(",","")),
                blocks=int(get(r"execute only (\d+) blocks")),
                sm=int(get(r"GPU's (\d+) multiprocessors")),
                theoretical=float(get(r"theoretical \(([.0-9]+)%\) and measured")),
                achieved=float(get(r"achieved occupancy \(([.0-9]+)%\)")))
        else:
            rec.update(reason=get(r"an (MIO) instruction queue"),
                theoretical=float(get(r"theoretical occupancy \(([.0-9]+)%\)")),
                limits=[get("limited by the "+s) for s in (
                    "number of required (registers)", "required amount of (shared memory)",
                    "number of (warps) within each block")])
        if abs(rec["stalled_cycles"]/rec["total_cycles"]*100-rec["stall_percent"])>.15:
            raise ValueError("停顿比例不一致")
    return records

if __name__=="__main__":
    if len(sys.argv)!=2:
        sys.exit("python3 evidence.py 三份原始报告所在的本地目录")
    print(json.dumps(extract(sys.argv[1]),indent=2))
