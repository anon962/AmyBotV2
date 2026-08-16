import httpx


class MarketScraper:
    @classmethod
    async def update(cls):
        url = "https://market.fapspreader.com/api/items"
        data_p = (await httpx.AsyncClient().get(url + "?is_isekai=0")).json()
        data_i = (await httpx.AsyncClient().get(url + "?is_isekai=1")).json()
        return dict(
            p=data_p,
            i=data_i,
        )
