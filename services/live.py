"""Region-isolated current events and public cutoff snapshots; no game credentials."""

import asyncio
import hashlib
import json
import time
from datetime import datetime
from urllib.parse import urlparse

import httpx

from ..domain.catalog import ATTRS, NAMES
from ..domain.presentation import compact_table
from .service import DataUnavailable, atomic_write

REGIONS = {"jp": "日服", "cn": "国服"}
JP_RANK = "https://rks-n.pjsk.moe/api/public/v2"
CN_RANK = "https://rks-n.exmeaning.com/api/public/v2"
LEGACY_CN_RANK = "https://rks-n-cn.exmeaning.com/api/public/v2"
PREDICTION_BASE = "https://rk.exmeaning.com/public/event"
CN_MASTER = "https://sekai-master-cdn.haruki.seiunx.com/haruki-sekai-sc-master/master"
JP_LIVE_MASTER = "https://metadata.exmeaning.com/jp/master"
CN_ASSET = "https://storage.exmeaning.com/sekai-cn-assets"
FEATURED_TIERS = (1, 10, 50, 100, 500, 1000, 5000, 10000, 20000, 30000)
TIERS = {
    1,
    10,
    50,
    100,
    200,
    300,
    400,
    500,
    1000,
    1500,
    2000,
    2500,
    3000,
    4000,
    5000,
    10000,
    20000,
    30000,
    40000,
    50000,
    100000,
    200000,
    300000,
}


def active_event(events, now):
    active = [
        e
        for e in events
        if isinstance(e.get("startAt"), (int, float))
        and isinstance(e.get("aggregateAt"), (int, float))
        and e["startAt"] <= now < e["aggregateAt"]
    ]
    if len(active) > 1:
        raise DataUnavailable("活动时间表存在重叠，暂时无法确定当前活动。")
    return active[0] if active else None


def normalize_ranking(data):
    if not isinstance(data, dict) or not isinstance(data.get("rankings"), list):
        raise TypeError("Invalid ranking response")
    rows = {}
    for row in data["rankings"]:
        if not isinstance(row, dict):
            continue
        rank, score = row.get("rank"), row.get("score")
        if isinstance(rank, bool) or isinstance(score, bool):
            continue
        if isinstance(rank, int) and isinstance(score, int) and rank > 0 and score >= 0:
            rows[rank] = {"rank": rank, "score": score}
    return {
        k: data.get(k)
        for k in ("event_id", "region", "start_at", "end_at", "updated_at")
    } | {"rankings": sorted(rows.values(), key=lambda r: r["rank"])}


def validate_ranking(data, region, event, now):
    if data.get("region") != region or data.get("event_id") != event["id"]:
        raise DataUnavailable("榜线尚未同步至所选服的当前活动，请稍后重试。")
    for key, field in (("start_at", "startAt"), ("end_at", "aggregateAt")):
        value = data.get(key)
        if not isinstance(value, (int, float)) or abs(value - event[field]) > 1000:
            raise DataUnavailable("榜线活动时间与主数据不一致，暂不展示。")
    stamp = data.get("updated_at")
    if (
        not isinstance(stamp, (int, float))
        or stamp > now + 300000
        or now - stamp > 900000
    ):
        raise DataUnavailable("榜线数据已超过 15 分钟未更新或时间异常，请稍后重试。")
    if not data.get("rankings"):
        raise DataUnavailable("当前活动暂时没有可用榜线。")


def normalize_speed(data):
    """Keep server-computed rolling growth; missing samples are never zero-filled."""
    result = normalize_ranking(data)
    growth = {}
    for row in data["rankings"]:
        if not isinstance(row, dict):
            continue
        rank, value = row.get("rank"), row.get("growth_1h")
        if type(rank) is int and type(value) is int and value >= 0:
            growth[rank] = value
    for row in result["rankings"]:
        row["growth_1h"] = growth.get(row["rank"])
    result["board_type"] = data.get("board_type")
    return result


def validate_speed(data, current, now):
    event = current["event"]
    if (
        data.get("region") != current["region"]
        or data.get("event_id") != event["id"]
        or data.get("board_type") not in (None, "overall")
    ):
        raise DataUnavailable("时速数据尚未同步到当前活动综合榜，请稍后重试。")
    stamp = data.get("updated_at")
    if (
        type(stamp) not in (int, float)
        or not event["startAt"] <= stamp < event["aggregateAt"]
        or stamp > now + 300000
        or now - stamp > 900000
        or abs(stamp - current["ranking"]["updated_at"]) > 300000
    ):
        raise DataUnavailable("时速采样已过期或与当前榜线不同步，请稍后重试。")
    if not any(r.get("growth_1h") is not None for r in data["rankings"]):
        raise DataUnavailable("当前活动尚无可用的一小时时速样本，请稍后重试。")


def normalize_series(data):
    if not isinstance(data, dict) or not isinstance(data.get("tiers"), dict):
        raise TypeError("Invalid tier series")
    return {k: data.get(k) for k in ("region", "event_id", "updated_at")} | {
        "tiers": {
            str(rank): sorted(
                (
                    {"t": p["t"], "s": p["s"]}
                    for p in data["tiers"].get(str(rank), [])
                    if isinstance(p, dict)
                    and type(p.get("t")) is int
                    and type(p.get("s")) is int
                    and p["s"] >= 0
                ),
                key=lambda p: p["t"],
            )
            for rank in FEATURED_TIERS
            if rank > 100
        }
    }


def speed_rows(latest, churn, series=None):
    """Never compare players across ranks; sample the same cutoff in one event."""
    scores = {r["rank"]: r["score"] for r in latest["rankings"]}
    growth = {r["rank"]: r for r in churn["rankings"]}
    rows = []
    for rank in FEATURED_TIERS:
        row = {"rank": rank, "score": scores.get(rank), "growth_1h": None}
        if rank <= 100 and rank in growth:
            row.update(growth[rank])
        elif series and row["score"] is not None:
            end = latest["updated_at"]
            target = end - 3600000
            samples = [
                p
                for p in series["tiers"].get(str(rank), [])
                if target - 600000 <= p["t"] <= target
            ]
            if samples:
                p = samples[-1]
                delta = row["score"] - p["s"]
                if delta >= 0:
                    row.update(
                        growth_1h=round(delta * 3600000 / (end - p["t"])),
                        estimated=True,
                    )
        rows.append(row)
    return rows


def normalize_prediction(data):
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        raise TypeError("Invalid prediction snapshot")
    timestamp = data.get("updated_at")
    if not isinstance(timestamp, str):
        raise TypeError("Invalid prediction timestamp")
    if timestamp.endswith("Z"):
        timestamp = timestamp[:-1] + "+00:00"
    stamp = datetime.fromisoformat(timestamp)
    if stamp.tzinfo is None:
        raise ValueError("Prediction timestamp must include a timezone")
    scores = {}
    for row in data["items"]:
        if not isinstance(row, dict) or row.get("is_final") is True:
            continue
        rank, value = row.get("rank"), row.get("prediction")
        if (
            type(rank) is int
            and rank in FEATURED_TIERS
            and type(value) is int
            and value > 0
        ):
            scores[str(rank)] = value
    return {
        "event_id": data.get("event_id"),
        "region": data.get("region"),
        "status": data.get("status"),
        "updated_at": int(stamp.timestamp() * 1000),
        "scores": scores,
    }


def prediction_rows(latest, event, upstream):
    current = {row["rank"]: row["score"] for row in latest["rankings"]}
    elapsed = latest["updated_at"] - event["startAt"]
    remaining = event["aggregateAt"] - latest["updated_at"]
    rows = []
    for rank in FEATURED_TIERS:
        score = current.get(rank)
        forecast = upstream.get(str(rank))
        if forecast is not None and score is not None and forecast < score:
            forecast = None
        estimated = False
        if (
            forecast is None
            and score is not None
            and elapsed >= 3600000
            and remaining > 0
        ):
            forecast = score + (score * remaining + elapsed // 2) // elapsed
            estimated = True
        rows.append(
            {"rank": rank, "score": score, "forecast": forecast, "estimated": estimated}
        )
    return rows


class LiveService:
    def __init__(self, owner):
        self.owner = owner
        self.root = owner.root / "live"
        self.root.mkdir(exist_ok=True)
        self.memory, self.locks, self.failures = {}, {}, {}

    async def load(
        self, url, ttl, max_age, cleaner, stream_cards=False, cache_url=None
    ):
        if not url.startswith("https://"):
            raise DataUnavailable("实时查询数据地址必须使用 HTTPS。")
        key = hashlib.sha256((cache_url or url).encode()).hexdigest()
        async with self.locks.setdefault(key, asyncio.Lock()):
            path = self.root / (key + ".json")
            if key not in self.memory and path.exists():
                try:
                    saved = await asyncio.to_thread(
                        lambda: json.loads(path.read_bytes())
                    )
                    self.memory[key] = (saved["fetched_at"], saved["data"])
                except (OSError, ValueError, KeyError, TypeError):
                    pass
            now = time.time()
            cached = self.memory.get(key)
            if cached and 0 <= now - cached[0] < ttl:
                return cached[1], cached[0], False
            try:
                if self.failures.get(key, 0) > now:
                    raise ValueError("Recent request failed")
                if stream_cards:
                    data = await self.stream_card_metadata(url)
                else:
                    response = await self.owner.client.get(url, timeout=8)
                    response.raise_for_status()
                    data = await asyncio.to_thread(lambda: cleaner(response.json()))
                self.memory[key] = (now, data)
                await asyncio.to_thread(
                    atomic_write,
                    path,
                    json.dumps(
                        {"fetched_at": now, "data": data}, ensure_ascii=False
                    ).encode(),
                )
                return data, now, False
            except (ValueError, TypeError, KeyError, OSError) as exc:
                return self.fallback(key, cached, now, max_age, exc)
            except httpx.HTTPError as exc:
                return self.fallback(key, cached, now, max_age, exc)

    async def stream_card_metadata(self, url):
        # Decode one record at a time instead of retaining all card growth data.
        keep = {
            "id",
            "characterId",
            "prefix",
            "attr",
            "cardRarityType",
            "cardSupplyId",
            "assetbundleName",
            "releaseAt",
            "initialSpecialTrainingStatus",
        }
        decoder = json.JSONDecoder()
        rows, buffer, started, ended, expect_value = [], "", False, False, True
        size = 0
        async with self.owner.client.stream("GET", url, timeout=25) as response:
            response.raise_for_status()
            async for chunk in response.aiter_text(chunk_size=65536):
                size += len(chunk)
                if size > 120_000_000:
                    raise ValueError("Card table too large")
                buffer += chunk
                while True:
                    buffer = buffer.lstrip()
                    if not buffer:
                        break
                    if not started:
                        if buffer[0] != "[":
                            raise ValueError("Invalid card table")
                        started, buffer = True, buffer[1:]
                        continue
                    if ended:
                        raise ValueError("Unexpected trailing card data")
                    if not expect_value:
                        if buffer[0] == ",":
                            buffer, expect_value = buffer[1:], True
                            continue
                        if buffer[0] != "]":
                            raise ValueError("Invalid card separator")
                    if buffer[0] == "]":
                        if expect_value and rows:
                            raise ValueError("Trailing card separator")
                        buffer, ended = buffer[1:], True
                        continue
                    try:
                        value, offset = decoder.raw_decode(buffer)
                    except json.JSONDecodeError:
                        break
                    if (
                        not isinstance(value, dict)
                        or not {"id", "assetbundleName", "attr"} <= value.keys()
                    ):
                        raise ValueError("Invalid card record")
                    rows.append({k: v for k, v in value.items() if k in keep})
                    buffer, expect_value = buffer[offset:], False
                    if len(rows) > 10000:
                        raise ValueError("Too many card records")
        if not ended or buffer.strip() or not rows:
            raise ValueError("Incomplete card table")
        return rows

    async def card_records(self, current):
        ids = set(current["cards"])
        if not ids:
            return []
        catalog = getattr(self.owner, "catalog", None)
        if current["region"] == "jp" and catalog and ids <= catalog.cards.keys():
            records = [catalog.cards[cid] for cid in current["cards"]]
        else:
            base = current.get("master_base") or self.master(current["region"])
            records, _, stale = await self.load(
                f"{base}/cards.json",
                21600,
                86400,
                lambda data: data,
                stream_cards=True,
            )
            current["extras_stale"] = current.get("extras_stale", False) or stale
            records = [r for r in records if r.get("id") in ids]
        now = int(time.time() * 1000)
        return sorted(
            (r for r in records if r.get("releaseAt", 0) <= now), key=lambda r: r["id"]
        )

    async def card_thumbnails(self, current):
        cards = current.get("card_details", [])
        urls = []
        base = (
            self.owner.asset_base
            if current["region"] == "jp"
            else self.owner.config.get("cn_asset_base", CN_ASSET).rstrip("/")
        )
        for card in cards:
            bundle = card.get("assetbundleName", "")
            if not bundle or not all(
                c.isascii() and (c.isalnum() or c in "_-") for c in bundle
            ):
                urls.append(None)
                continue
            state = (
                "after_training"
                if card.get("initialSpecialTrainingStatus") == "done"
                else "normal"
            )
            urls.append(f"{base}/thumbnail/chara/{bundle}_{state}.webp")
        images = iter(await self.owner.images([url for url in urls if url], budget=15))
        return {
            card["id"]: next(images) if url else None for card, url in zip(cards, urls)
        }

    def fallback(self, key, cached, now, max_age, exc):
        self.failures[key] = now + 15
        if cached and 0 <= now - cached[0] <= max_age:
            return cached[1], cached[0], True
        raise DataUnavailable("实时活动数据源暂不可用，请稍后重试。") from exc

    def master(self, region):
        return (
            self.owner.master_base
            if region == "jp"
            else self.owner.config.get("cn_master_base", CN_MASTER).rstrip("/")
        )

    async def table(self, region, name, required=False, *, master_base=None):
        def clean(data):
            if (
                not isinstance(data, list)
                or not data
                or not all(isinstance(r, dict) for r in data)
            ):
                raise ValueError("Invalid master table")
            if name == "events" and any(
                not {"id", "startAt", "aggregateAt", "name"} <= r.keys() for r in data
            ):
                raise ValueError("Invalid events")
            return compact_table(name, data)

        try:
            return await self.load(
                f"{master_base or self.master(region)}/{name}.json",
                300 if required else 21600,
                86400,
                clean,
            )
        except DataUnavailable:
            if required:
                raise
            return [], 0, True

    async def current(self, region):
        bases = [self.master(region)]
        if region == "jp" and JP_LIVE_MASTER not in bases:
            bases.append(JP_LIVE_MASTER)
        schedules = []
        for base in bases:
            try:
                events, fetched, stale = await self.table(
                    region, "events", True, master_base=base
                )
            except DataUnavailable:
                continue
            now = int(time.time() * 1000)
            event = active_event(events, now)
            if event:
                return {
                    "region": region,
                    "event": event,
                    "master_base": base,
                    "fetched_at": fetched,
                    "stale": stale,
                }
            if not stale:
                schedules.append((events, fetched))

        if len(schedules) < len(bases):
            raise DataUnavailable("活动时间表更新失败，无法确认当前活动，请稍后重试。")
        following = min(
            (e for events, _ in schedules for e in events if e.get("startAt", 0) > now),
            key=lambda e: e["startAt"],
            default=None,
        )
        return {
            "region": region,
            "event": None,
            "next": following,
            "fetched_at": max(fetched for _, fetched in schedules),
            "stale": False,
        }

    async def enrich(self, current):
        region, event = current["region"], current["event"]
        results = await asyncio.gather(
            *(
                self.table(region, name, master_base=current.get("master_base"))
                for name in ("eventDeckBonuses", "gameCharacterUnits", "eventCards")
            )
        )
        bonuses, units, cards = (r[0] for r in results)
        units = {r["id"]: r for r in units if "id" in r}
        deck = [
            r
            for r in bonuses
            if r.get("eventId") == event["id"] and r.get("bonusRate", 0) > 0
        ]
        ids = {
            units[r["gameCharacterUnitId"]]["gameCharacterId"]
            for r in deck
            if r.get("gameCharacterUnitId") in units
        }
        current.update(
            attrs=sorted({r["cardAttr"] for r in deck if r.get("cardAttr") in ATTRS}),
            participants=[
                NAMES.get(cid, str(cid)).split("|")[0] for cid in sorted(ids)
            ],
            cards=sorted(
                {
                    r["cardId"]
                    for r in cards
                    if r.get("eventId") == event["id"]
                    and isinstance(r.get("cardId"), int)
                }
            ),
            extras_stale=any(r[2] for r in results),
        )
        try:
            current["card_details"] = await self.card_records(current)
        except DataUnavailable:
            current["card_details"] = []
            current["extras_stale"] = True
        current["card_images"] = await self.card_thumbnails(current)
        return current

    async def ranking(self, current, speed=False):
        region, event = current["region"], current["event"]
        base = self.owner.config.get(
            "ranking_jp_base" if region == "jp" else "ranking_cn_base",
            JP_RANK if region == "jp" else CN_RANK,
        ).rstrip("/")
        # AstrBot persists configuration defaults, so upgrades must also migrate
        # the retired CN-only host instead of only changing the schema default.
        if region == "cn" and base == LEGACY_CN_RANK:
            base = CN_RANK
        bases = [base]
        if region == "jp" and base == JP_RANK:
            bases.append(CN_RANK)
        elif region == "cn" and base == CN_RANK:
            bases.append(JP_RANK)
        last_error = None
        for source in bases:
            try:
                data, fetched, stale = await self.load(
                    f"{source}/{region}/latest", 60, 900, normalize_ranking
                )
                now = int(time.time() * 1000)
                validate_ranking(data, region, event, now)
                if speed:
                    rates, _, rates_stale = await self.load(
                        f"{source}/{region}/churn", 60, 900, normalize_speed
                    )
                    validate_speed(rates, current | {"ranking": data}, now)
                    series = None
                    series_stale = False
                    tiers = ",".join(str(r) for r in FEATURED_TIERS if r > 100)
                    series_url = f"{source}/{region}/tier-series?tiers={tiers}"
                    try:
                        candidate, _, series_stale = await self.load(
                            f"{series_url}&since={now - 7800000}",
                            60,
                            900,
                            normalize_series,
                            cache_url=series_url,
                        )
                        if (
                            candidate.get("region") == region
                            and candidate.get("event_id") == event["id"]
                            and type(candidate.get("updated_at")) is int
                            and abs(candidate["updated_at"] - data["updated_at"])
                            <= 300000
                        ):
                            series = candidate
                        else:
                            series_stale = True
                    except DataUnavailable:
                        series_stale = True
                    rates = rates | {"rankings": speed_rows(data, rates, series)}
                    current.update(
                        speed=rates
                        | {"updated_at": min(rates["updated_at"], data["updated_at"])},
                        speed_stale=rates_stale
                        or series_stale
                        or now - rates["updated_at"] > 300000,
                    )
                current.update(
                    ranking=data,
                    ranking_fetched=fetched,
                    ranking_stale=stale or now - data["updated_at"] > 300000,
                    ranking_clock_skew=data["updated_at"] > now + 60000,
                    ranking_source=urlparse(source).hostname,
                )
                return current
            except DataUnavailable as exc:
                last_error = exc
        raise last_error

    async def prediction(self, current):
        await self.ranking(current)
        latest, event, region = current["ranking"], current["event"], current["region"]
        upstream = None
        url = f"{PREDICTION_BASE}/{event['id']}/latest?region={region}"
        try:
            snapshot, _, stale = await self.load(url, 120, 900, normalize_prediction)
            now = int(time.time() * 1000)
            stamp = snapshot["updated_at"]
            if (
                snapshot["event_id"] == event["id"]
                and snapshot["region"] in (None, region)
                and snapshot["status"] == "active"
                and event["startAt"] <= stamp < event["aggregateAt"]
                and now - 900000 <= stamp <= now + 300000
            ):
                upstream = snapshot
                current["prediction_stale"] = stale or now - stamp > 300000
        except DataUnavailable:
            pass
        if not event["startAt"] <= latest["updated_at"] < event["aggregateAt"]:
            raise DataUnavailable("当前活动榜线采样时间异常，暂时无法预测。")
        rows = prediction_rows(latest, event, upstream["scores"] if upstream else {})
        if not any(row["forecast"] is not None for row in rows):
            raise DataUnavailable("当前活动预测样本不足，请稍后重试。")
        current["prediction"] = {"updated_at": latest["updated_at"], "rankings": rows}
        if upstream and any(
            row["forecast"] is not None and not row["estimated"] for row in rows
        ):
            current["prediction_source_at"] = upstream["updated_at"]
        return current

    async def banner(self, current):
        bundle = current["event"].get("assetbundleName", "")
        if not bundle or not all(
            c.isascii() and (c.isalnum() or c in "_-") for c in bundle
        ):
            return None
        base = (
            self.owner.asset_base
            if current["region"] == "jp"
            else self.owner.config.get("cn_asset_base", CN_ASSET).rstrip("/")
        )
        try:
            return await asyncio.wait_for(
                self.owner.image(f"{base}/home/banner/{bundle}/{bundle}.webp"),
                timeout=8,
            )
        except TimeoutError:
            return None
