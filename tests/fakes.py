"""A fake Amazon Photos for the tests. Nothing here touches the internet."""
import json
import re

import httpx

OWNER = "AOWNER1"


def node(i, taken="2024-06-01T12:00:00.000Z", w=4000, h=3000, people=(), tags=(), owner=OWNER, inline=True, unnamed=()):
    """One node as Amazon's search returns it. The real thing carries no people or
    tags on the node (inline=False); they only show through the search filters,
    which FakeAmazon answers from `_groups`. inline=True also writes them onto the
    node, for the tests of the defensive inline reading. A named person is a
    cluster id (here cl_<name>) with the name alongside, as Amazon has it; an
    `unnamed` face group is a bare cluster id."""
    n = {
        "id": f"node{i:04d}", "ownerId": owner, "name": f"PXL_{i:04d}.jpg", "kind": "FILE",
        "contentProperties": {
            "contentDate": taken, "contentType": "image/jpeg", "extension": "jpg", "size": 1234,
            "image": {"dateTime": taken, "width": w, "height": h},
        },
        "_groups": {"things": list(tags), "people": {f"cl_{p}": p for p in people}, "clusterId": list(unnamed)},
    }
    if inline:
        n["people"] = [{"name": p} for p in people]
        n["keywords"] = list(tags)
    return n


JPEG = b"\xff\xd8\xff\xe0" + b"0" * 1000 + b"\xff\xd9"


class FakeAmazon:
    """Stands in for amazon.Amazon: the same search/walk/thumbnail/groups surface."""

    def __init__(self, nodes=(), thumb_bytes=JPEG):
        self.nodes = list(nodes)
        self.thumb_bytes = thumb_bytes
        self.thumb_calls = []
        self.search_calls = 0

    def matching(self, filters):
        """The nodes a filter string picks: every field:(value) pair must hold, type aside."""
        wanted = [(k, v) for k, v in re.findall(r"(\w+):\(([^)]*)\)", filters or "") if k != "type"]
        return [n for n in self.nodes if all(v in n.get("_groups", {}).get(k, []) for k, v in wanted)]

    def search(self, filters="type:(PHOTOS)", offset=0, limit=200, context="all", **extra):
        self.search_calls += 1
        hits = self.matching(filters)
        if context == "customer":
            hits = [n for n in hits if n.get("ownerId") == OWNER]
        return {"count": len(hits), "data": hits[offset:offset + limit], "aggregations": {}}

    def walk(self, filters="type:(PHOTOS)", context="all", progress=None):
        offset = 0
        while True:
            page = self.search(filters, offset=offset, limit=200, context=context)
            data = page["data"]
            for n in data:
                yield n
            offset += len(data)
            if progress:
                progress(offset, page["count"])
            if not data or offset >= page["count"]:
                break

    def thumbnail(self, node_id, owner_id, box=(1920, 1080)):
        self.thumb_calls.append((node_id, owner_id, box))
        return self.thumb_bytes

    def groups(self):
        """What Amazon has grouped, counted from the nodes, in Amazon's shape:
        {things: [{match, count}], people: [{match: id, count, searchData: {clusterName}}], clusterId: [...]}."""
        out, names = {}, {}
        for n in self.nodes:
            for field, values in n.get("_groups", {}).items():
                for v in values:
                    out.setdefault(field, {})
                    out[field][v] = out[field].get(v, 0) + 1
                    if isinstance(values, dict):
                        names[v] = values[v]
        return {field: [{"match": m, "count": c, "searchData": {"clusterName": names[m]} if m in names else {}}
                        for m, c in sorted(counts.items(), key=lambda kv: -kv[1])]
                for field, counts in out.items()}

    def save_cookies(self):
        pass


def fake_transport(nodes, status=200, set_cookie=None, throttle=0, retry_after=None):
    """An httpx transport that answers like Amazon's search and thumbnail endpoints.
    throttle=n answers the first n requests with 429 (and Retry-After if given)."""
    calls = {"n": 0}

    def handle(request):
        calls["n"] += 1
        if status != 200:
            return httpx.Response(status, json={"message": "Get error during session authentication."})
        if calls["n"] <= throttle:
            return httpx.Response(429, json={"message": "Too Many Requests"},
                                  headers={"retry-after": str(retry_after)} if retry_after else {})
        headers = {}
        if set_cookie:
            headers["set-cookie"] = set_cookie
        if "/drive/v1/search" in str(request.url):
            offset = int(request.url.params.get("offset", 0))
            limit = int(request.url.params.get("limit", 200))
            body = {"count": len(nodes), "data": nodes[offset:offset + limit], "aggregations": {"people": [{"match": "Evie", "count": 3}]}}
            return httpx.Response(200, json=body, headers=headers)
        if "/v1/thumbnail/" in str(request.url):
            return httpx.Response(200, content=JPEG, headers=headers | {"content-type": "image/jpeg"})
        return httpx.Response(404, json={"message": "no such thing"})
    return httpx.MockTransport(handle)
