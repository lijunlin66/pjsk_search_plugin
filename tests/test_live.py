import asyncio
import io
import json
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from astrbot_plugin_pjsk.rendering.live_ui import live_image
from astrbot_plugin_pjsk.rendering.render import Renderer
from astrbot_plugin_pjsk.services.live import (
    CN_RANK,
    FEATURED_TIERS,
    JP_RANK,
    LEGACY_CN_RANK,
    LiveService,
    active_event,
    normalize_ranking,
    normalize_series,
    normalize_speed,
    speed_rows,
    validate_ranking,
    validate_speed,
)
from astrbot_plugin_pjsk.services.service import DataUnavailable


def event(now):
    return {
        "id": 10,
        "name": "测试活动",
        "startAt": now - 1000,
        "aggregateAt": now + 86400000,
        "eventType": "marathon",
        "assetbundleName": "fixture",
    }


def ranking(now):
    e = event(now)
    return {
        "region": "cn",
        "event_id": 10,
        "start_at": e["startAt"],
        "end_at": e["aggregateAt"],
        "updated_at": now,
        "rankings": [
            {
                "rank": 1000,
                "score": 123456,
                "name": "not-stored",
                "userId": "not-stored",
            }
        ],
    }


class LivePureTests(unittest.TestCase):
    def test_speed_tiers_missing_zero_and_history_conversion(self):
        now = 10000000
        latest = normalize_ranking(ranking(now))
        latest["rankings"] += [{"rank": 500, "score": 200000}]
        rates = normalize_speed(
            ranking(now)
            | {
                "rankings": [
                    {"rank": 1, "score": 100, "growth_1h": 0, "name": "private"},
                    {"rank": 10, "score": 200, "growth_1h": -1},
                    {"rank": 50, "score": 300, "growth_1h": True},
                ]
            }
        )
        series = normalize_series(
            {"tiers": {"500": [{"t": now - 3900000, "s": 70000}]}}
        )
        rows = speed_rows(latest, rates, series)
        self.assertEqual([r["rank"] for r in rows], list(FEATURED_TIERS))
        self.assertEqual(rows[0]["growth_1h"], 0)
        self.assertNotIn("name", rows[0])
        self.assertIsNone(rows[1]["growth_1h"])
        self.assertIsNone(rows[2]["growth_1h"])
        self.assertEqual(rows[4]["growth_1h"], 120000)
        self.assertTrue(rows[4]["estimated"])
        self.assertIsNone(rows[-1]["score"])
        series["tiers"]["500"][0]["s"] = 300000
        self.assertIsNone(speed_rows(latest, rates, series)[4]["growth_1h"])

    def test_speed_rejects_wrong_event_board_and_stale_samples(self):
        now = 10000000
        e = event(now) | {"startAt": now - 7200000}
        latest = normalize_ranking(ranking(now))
        rates = normalize_speed(
            ranking(now) | {"rankings": [{"rank": 1, "score": 100, "growth_1h": 10}]}
        )
        current = {"region": "cn", "event": e, "ranking": latest}
        validate_speed(rates, current, now)
        for change in [
            {"region": "jp"},
            {"event_id": 11},
            {"board_type": "worldlink"},
            {"updated_at": now - 900001},
            {"updated_at": now + 300001},
            {"updated_at": now - 300001},
        ]:
            with self.subTest(change=change), self.assertRaises(DataUnavailable):
                validate_speed(rates | change, current, now)

    def test_speed_image_handles_all_ten_rows_with_missing_samples(self):
        now = int(time.time() * 1000)
        value = {"region": "cn", "event": event(now), "fetched_at": now / 1000}
        latest = normalize_ranking(ranking(now))
        value["speed"] = latest | {
            "rankings": speed_rows(latest, normalize_speed(ranking(now)))
        }
        with Image.open(io.BytesIO(live_image(Renderer(), value, speed=True))) as im:
            im.load()
            self.assertEqual(im.width, 1200)
            self.assertLess(im.height, 1800)

    def test_current_bounds_and_gap(self):
        e = event(10000)
        self.assertIsNone(active_event([e], e["startAt"] - 1))
        self.assertEqual(active_event([e], e["startAt"]), e)
        self.assertIsNone(active_event([e], e["aggregateAt"]))
        with self.assertRaises(DataUnavailable):
            active_event([e, dict(e, id=11)], 10000)

    def test_score_normalization_drops_player_profiles(self):
        data = normalize_ranking(ranking(10000))
        self.assertEqual(data["rankings"], [{"rank": 1000, "score": 123456}])

    def test_wrong_region_event_and_dates_are_rejected(self):
        now = 10000000
        e, data = event(now), normalize_ranking(ranking(now))
        validate_ranking(data, "cn", e, now)
        for change in [
            {"region": "jp"},
            {"event_id": 11},
            {"end_at": 0},
            {"updated_at": now - 900001},
            {"updated_at": now + 300001},
        ]:
            with self.subTest(change=change), self.assertRaises(DataUnavailable):
                validate_ranking(data | change, "cn", e, now)

    def test_current_and_border_images(self):
        now = int(time.time() * 1000)
        value = {
            "region": "cn",
            "event": event(now),
            "fetched_at": now / 1000,
            "participants": ["花里实乃里"],
            "cards": [1, 2],
            "attrs": ["cute"],
            "ranking": normalize_ranking(ranking(now)),
        }
        for borders in [False, True]:
            with Image.open(
                io.BytesIO(live_image(Renderer(), value, borders=borders))
            ) as im:
                im.load()
                self.assertEqual(im.width, 1200)
                self.assertGreater(im.height, 600)


class LiveCacheTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.hits = 0
        self.fail = False

        async def handler(request):
            self.hits += 1
            await asyncio.sleep(0.005)
            return httpx.Response(
                503 if self.fail else 200, json={"value": request.url.path}
            )

        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.owner = SimpleNamespace(
            root=Path(self.temp.name), config={}, client=self.client
        )
        self.live = LiveService(self.owner)

    async def asyncTearDown(self):
        await self.client.aclose()
        self.temp.cleanup()

    async def test_prediction_uses_current_event_and_fills_missing_tiers(self):
        now = int(time.time() * 1000)
        e = event(now) | {"startAt": now - 7200000, "aggregateAt": now + 7200000}
        latest = ranking(now) | {
            "start_at": e["startAt"],
            "end_at": e["aggregateAt"],
            "rankings": [{"rank": 1, "score": 1000}, {"rank": 50, "score": 100}],
        }
        upstream = {
            "event_id": 10,
            "status": "active",
            "updated_at": datetime.fromtimestamp(now / 1000).astimezone().isoformat(),
            "items": [{"rank": 50, "prediction": 350}, {"rank": 1, "prediction": 999}],
        }

        async def handler(request):
            if request.url.params:
                self.assertEqual(request.url.params["region"], latest["region"])
            return httpx.Response(200, json=upstream if request.url.params else latest)

        await self.client.aclose()
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.owner.client = self.client
        current = {"region": "cn", "event": e}
        result = await self.live.prediction(current.copy())
        rows = result["prediction"]["rankings"]
        self.assertEqual([r["rank"] for r in rows], list(FEATURED_TIERS))
        self.assertEqual((rows[0]["forecast"], rows[0]["estimated"]), (2000, True))
        self.assertEqual((rows[2]["forecast"], rows[2]["estimated"]), (350, False))
        self.assertIsNone(rows[-1]["forecast"])
        upstream["event_id"] = 9
        for path in self.live.root.glob("*.json"):
            path.unlink()
        self.live = LiveService(self.owner)
        result = await self.live.prediction(current.copy())
        self.assertEqual(result["prediction"]["rankings"][2]["forecast"], 200)

        latest["region"] = "jp"
        upstream.update(event_id=10, region="jp")
        upstream["items"][0]["prediction"] = 450
        result = await self.live.prediction(current | {"region": "jp"})
        self.assertEqual(result["prediction"]["rankings"][2]["forecast"], 450)

    async def test_concurrent_requests_share_cache_and_regions_stay_separate(self):
        jp, cn = "https://example.com/jp/latest", "https://example.com/cn/latest"
        await asyncio.gather(
            *(self.live.load(jp, 60, 900, lambda d: d) for _ in range(3))
        )
        other = await self.live.load(cn, 60, 900, lambda d: d)
        self.assertEqual(self.hits, 2)
        self.assertEqual(other[0]["value"], "/cn/latest")

    async def test_jp_current_falls_back_when_primary_has_only_ended_events(self):
        now = int(time.time() * 1000)
        ended = event(now) | {
            "id": 224,
            "startAt": now - 7200000,
            "aggregateAt": now - 3600000,
        }
        ongoing = event(now) | {"id": 225}
        tables = {
            "events.json": [ended, ongoing],
            "eventDeckBonuses.json": [
                {"eventId": 225, "cardAttr": "cute", "bonusRate": 50}
            ],
            "gameCharacterUnits.json": [{"id": 1, "gameCharacterId": 1}],
            "eventCards.json": [{"eventId": 225, "cardId": 7}],
            "cards.json": [{"id": 7, "assetbundleName": "card7", "attr": "cute"}],
        }

        async def handler(request):
            name = request.url.path.rsplit("/", 1)[-1]
            if request.url.host == "primary.example":
                self.assertEqual(name, "events.json")
                return httpx.Response(200, json=[ended])
            self.assertEqual(request.url.host, "metadata.exmeaning.com")
            return httpx.Response(200, json=tables[name])

        async def images(urls, budget):
            return [None for _ in urls]

        await self.client.aclose()
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.owner.client = self.client
        self.owner.master_base = "https://primary.example"
        self.owner.asset_base = "https://assets.example"
        self.owner.images = images

        current = await self.live.current("jp")
        self.assertEqual(current["event"]["id"], 225)
        await self.live.enrich(current)
        self.assertEqual(current["attrs"], ["cute"])
        self.assertEqual([card["id"] for card in current["card_details"]], [7])

    async def test_disk_cache_and_expired_fallback(self):
        url = "https://example.com/jp/latest"
        await self.live.load(url, 60, 900, lambda d: d)
        self.live = LiveService(self.owner)
        self.fail = True
        cached = await self.live.load(url, 60, 900, lambda d: d)
        self.assertFalse(cached[2])
        fallback = await self.live.load(url, 0, 900, lambda d: d)
        self.assertTrue(fallback[2])
        self.assertEqual(self.hits, 2)
        for p in self.live.root.glob("*.json"):
            data = json.loads(p.read_bytes())
            data["fetched_at"] = time.time() - 1000
            p.write_text(json.dumps(data))
        self.live = LiveService(self.owner)
        with self.assertRaises(DataUnavailable):
            await self.live.load(url, 0, 900, lambda d: d)

    async def test_jp_default_line_falls_back_on_wrong_event(self):
        now = int(time.time() * 1000)

        async def handler(request):
            data = ranking(now) | {"region": "jp"}
            if request.url.host == "rks-n.pjsk.moe":
                data["event_id"] = 99
            return httpx.Response(200, json=data)

        await self.client.aclose()
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.owner.client = self.client
        result = await self.live.ranking({"region": "jp", "event": event(now)})
        self.assertEqual(result["ranking"]["event_id"], 10)
        self.assertEqual(result["ranking_source"], "rks-n.exmeaning.com")

    async def test_cn_default_and_persisted_legacy_address_use_shared_line(self):
        now = int(time.time() * 1000)
        seen = []

        async def handler(request):
            seen.append(str(request.url))
            return httpx.Response(200, json=ranking(now))

        await self.client.aclose()
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.owner.client = self.client
        for configured in (None, LEGACY_CN_RANK, LEGACY_CN_RANK + "/"):
            with self.subTest(configured=configured):
                self.owner.config = (
                    {} if configured is None else {"ranking_cn_base": configured}
                )
                seen.clear()
                self.live.memory.clear()
                result = await self.live.ranking({"region": "cn", "event": event(now)})
                self.assertEqual(result["ranking"]["event_id"], 10)
                self.assertEqual(result["ranking_source"], "rks-n.exmeaning.com")
                # Clear the disk cache so every configuration exercises routing.
                for path in self.live.root.glob("*.json"):
                    path.unlink()
                self.assertEqual(seen, [f"{CN_RANK}/cn/latest"])

    async def test_cn_default_falls_back_on_transport_and_validation_errors(self):
        now = int(time.time() * 1000)
        seen = []
        failure = "http"

        async def handler(request):
            seen.append(str(request.url))
            data = ranking(now)
            if request.url.host == "rks-n.exmeaning.com":
                if failure == "http":
                    return httpx.Response(522)
                if failure == "timeout":
                    raise httpx.ReadTimeout("timed out", request=request)
                data |= {
                    "region": {"region": "jp"},
                    "event": {"event_id": 99},
                    "stale": {"updated_at": now - 900001},
                }[failure]
            return httpx.Response(200, json=data)

        await self.client.aclose()
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.owner.client = self.client
        for failure in ("http", "timeout", "region", "event", "stale"):
            with self.subTest(failure=failure):
                seen.clear()
                self.live = LiveService(self.owner)
                result = await self.live.ranking({"region": "cn", "event": event(now)})
                self.assertEqual(result["ranking_source"], "rks-n.pjsk.moe")
                self.assertEqual(result["ranking"]["region"], "cn")
                self.assertEqual(seen, [f"{CN_RANK}/cn/latest", f"{JP_RANK}/cn/latest"])
                for path in self.live.root.glob("*.json"):
                    path.unlink()

    async def test_cn_custom_address_does_not_fall_back_to_public_lines(self):
        seen = []

        async def handler(request):
            seen.append(str(request.url))
            return httpx.Response(503)

        await self.client.aclose()
        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        self.owner.client = self.client
        self.owner.config = {"ranking_cn_base": "https://custom.example/v2/"}
        now = int(time.time() * 1000)
        with self.assertRaises(DataUnavailable):
            await self.live.ranking({"region": "cn", "event": event(now)})
        self.assertEqual(seen, ["https://custom.example/v2/cn/latest"])

    async def test_streamed_card_metadata_handles_split_unicode_and_drops_growth(self):
        payload = json.dumps(
            [
                {
                    "id": 5,
                    "assetbundleName": "card5",
                    "attr": "cute",
                    "prefix": "测试卡面",
                    "cardParameters": [100] * 500,
                }
            ],
            ensure_ascii=False,
        ).encode()

        class Chunks(httpx.AsyncByteStream):
            async def __aiter__(self):
                for offset in range(0, len(payload), 7):
                    yield payload[offset : offset + 7]

        await self.client.aclose()
        self.client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    200,
                    stream=Chunks(),
                    headers={"Content-Type": "application/json; charset=utf-8"},
                )
            )
        )
        self.owner.client = self.client
        rows = await self.live.stream_card_metadata("https://example.com/cards.json")
        self.assertEqual(rows[0]["prefix"], "测试卡面")
        self.assertNotIn("cardParameters", rows[0])

    async def test_incomplete_card_stream_is_rejected(self):
        await self.client.aclose()
        self.client = httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(
                    200, content=b'[{"id":5,"assetbundleName":"card5","attr":"cute"}'
                )
            )
        )
        self.owner.client = self.client
        with self.assertRaises(ValueError):
            await self.live.stream_card_metadata("https://example.com/cards.json")


if __name__ == "__main__":
    unittest.main()
