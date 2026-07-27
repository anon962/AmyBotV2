import httpx


class MarketScraper:
    @classmethod
    async def update(cls) -> None:
        url = "https://market.fapspreader.com/api/items?is_isekai=false"
        resp = await httpx.AsyncClient().get(url)
        data = resp.json()
        return data
