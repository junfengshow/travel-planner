from datetime import date, datetime, time

from travel.models import TZ, Place


def place(key: str, name: str, lat: float, lon: float, area: str = "") -> Place:
    return Place(id=key, name=name, lat=lat, lon=lon, area=area)


AIRPORT = place("hgh", "杭州萧山国际机场", 30.236, 120.431, "萧山")
STATION = place("hze", "杭州东站", 30.289, 120.212, "城东")
LAKE = place("lake", "西湖湖滨", 30.252, 120.156, "湖滨")
WULIN = place("wulin", "武林广场", 30.273, 120.159, "武林")
HEFANG = place("hefang", "河坊街", 30.238, 120.171, "清河坊")
LINGYIN = place("lingyin", "灵隐飞来峰", 30.239, 120.102, "灵隐")
LONGJING = place("longjing", "龙井村", 30.215, 120.107, "西湖西线")
MUSEUM = place("tea", "中国茶叶博物馆·双峰馆区", 30.227, 120.117, "西湖西线")
XIXI = place("xixi", "西溪湿地·周家村", 30.253, 120.063, "西溪")
LEIFENG = place("leifeng", "雷峰塔", 30.232, 120.149, "西湖南线")
BAIDI = place("baidi", "白堤", 30.253, 120.144, "西湖北线")
CANAL = place("canal", "拱宸桥", 30.320, 120.143, "运河")
BOTANIC = place("botanic", "杭州植物园", 30.251, 120.123, "西湖北线")
PARK = place("park", "柳浪闻莺", 30.240, 120.156, "西湖南线")
HUBIN = place("hubin_dining", "湖滨街区", 30.253, 120.159, "湖滨")
PLACES = {p.id: p for p in (
    AIRPORT, STATION, LAKE, WULIN, HEFANG, LINGYIN, LONGJING, MUSEUM,
    XIXI, LEIFENG, BAIDI, CANAL, BOTANIC, PARK, HUBIN,
)}
ORIGINS = {
    "北京": (place("pek", "北京首都国际机场", 40.081, 116.585), place("bjs", "北京南站", 39.865, 116.379), 130, 282),
    "上海": (place("sha", "上海虹桥国际机场", 31.197, 121.336), place("shh", "上海虹桥站", 31.194, 121.327), 0, 55),
    "广州": (place("can", "广州白云国际机场", 23.392, 113.298), place("gzs", "广州南站", 22.989, 113.270), 125, 365),
    "深圳": (place("szx", "深圳宝安国际机场", 22.639, 113.811), place("szn", "深圳北站", 22.609, 114.029), 123, 390),
    "成都": (place("tfu", "成都天府国际机场", 30.313, 104.444), place("cde", "成都东站", 30.629, 104.144), 155, 720),
}


def local(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), TZ)


def valid_local(value: datetime) -> bool:
    return value.utcoffset() == value.replace(tzinfo=TZ).utcoffset()
