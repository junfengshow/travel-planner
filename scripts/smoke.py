"""用正在运行的 HTTP 服务复验四个 Demo 场景。"""

import argparse
import json
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen


def verify(base):
    def request(path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = Request(base + "/api" + path, data=data, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=20) as response:
            return json.load(response)

    def change(version, operation, **body):
        return request(f"/trips/{version['trip_id']}/{operation}", {"base_version": version["number"], **body})

    def money(cents):
        return f"¥{cents / 100:,.0f}"

    today = datetime.now(timezone(timedelta(hours=8))).date()
    first = today + timedelta(days=14)
    draft = {
        "origin": "北京", "destination": "杭州", "start_date": first.isoformat(),
        "end_date": (first + timedelta(days=3)).isoformat(), "travelers": 2, "budget_yuan": 10000,
        "interests": ["自然风光", "历史人文", "茶文化"],
    }

    modes = request("/health")["providers"]
    assert all(mode == "demo" for mode in modes.values()), "四个验收用例需要全 Demo 配置。"
    intake = request("/requirements", draft)
    assert intake["requirements"] and not intake["questions"]
    version = request("/trips", draft)
    assert version["plan"]["status"] == "ready"
    assert len(version["plan"]["days"]) == 4 and all(version["pools"].values())
    print(f"正常生成  4 天 / {money(version['plan']['total_minor'])} / 硬约束通过")

    budget = request("/trips", draft | {"budget_yuan": 8000})
    assert budget["attempts"][0]["plan"]["budget_gap_minor"] > 0
    assert budget["attempts"][1]["stages"] == ["stay", "itinerary", "check"]
    assert budget["plan"]["status"] == "ready" and budget["plan"]["budget_gap_minor"] == 0
    initial = money(budget["attempts"][0]["plan"]["total_minor"])
    final = money(budget["plan"]["total_minor"])
    print(f"预算重排  {initial} → {final} / {len(budget['attempts']) - 1} 轮 / 首轮仅重查住宿")

    outbound = version["plan"]["legs"][0]
    locked = change(version, "lock", item_id=outbound["id"], locked=True)
    edited = change(locked, "edit", text="保持航班，换一家便宜的酒店")
    assert edited["plan"]["status"] == "ready"
    assert edited["plan"]["legs"] == version["plan"]["legs"] and edited["locks"][0]["leg"] == outbound
    assert edited["plan"]["stay"]["id"] != version["plan"]["stay"]["id"] and edited["price_delta_minor"] < 0
    assert {"price", "details", "schedule"} <= {item["kind"] for item in edited["changes"]}
    assert len(request(f"/trips/{edited['trip_id']}/versions")) == 3
    print(f"锁航班换酒店  {version['plan']['stay']['name']} → {edited['plan']['stay']['name']} / "
          f"节省 {money(-edited['price_delta_minor'])} / 航班原样保留 / V1–V3")

    partial = request("/trips", draft | {"simulate_timeout": "stay"})
    assert partial["plan"]["status"] == "partial" and not partial["plan"]["stay"]
    assert len(partial["plan"]["legs"]) == 2 and partial["plan"]["activities"]
    assert any(notice["code"] == "timeout" for notice in partial["plan"]["notices"])
    retry = change(partial, "refresh")
    assert retry["plan"]["status"] == "ready" and retry["plan"]["stay"]
    print(f"供应商超时  保留 2 个班次和 {len(partial['plan']['activities'])} 个活动 / 重查后补齐住宿")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:5173", help="前端代理或后端 HTTP 地址")
    verify(parser.parse_args().base.rstrip("/"))
